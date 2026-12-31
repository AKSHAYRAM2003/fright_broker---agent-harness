"""The server restore script, run for real against a stand-in for Docker: a folder for the server and one for the other place."""
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from harness import backup

ROOT = Path(__file__).resolve().parents[2]
FILES = ["accounts.db", "brokers/b1.db", "brokers/b2.db"]

# Stands in for `docker compose`. It never reaches a real Docker: the test's PATH has no other.
DOCKER = """#!{python}
import os, shutil, subprocess, sys
root, args = {root!r}, sys.argv[1:]
server, bucket, fail = root + "/server", root + "/bucket", os.environ.get("FAIL", "")
if "stop" in args:
    sys.exit()
if "copies" in args:
    name = args[-1]
    if os.path.exists(server + "/" + name):
        sys.exit("litestream: will not write over a file")
    if name == fail:
        open(server + "/" + name, "w").write("half a file")
        sys.exit("litestream: connection reset by peer")
    shutil.copy(bucket + "/" + name, server + "/" + name)
    sys.exit()
command = [a.replace("/app/data", server) for a in args[args.index("api") + 1:]]
if fail == "listing" and "SELECT id FROM brokers" in command[-1]:
    sys.exit(1)
sys.exit(subprocess.run([{python!r}, *command[1:]] if command[0] == "python" else command).returncode)
"""


@pytest.fixture
def server(tmp_path):
    for name in FILES:
        path = tmp_path / "bucket" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE brokers(id TEXT)" if name == "accounts.db" else "CREATE TABLE loads(id TEXT)")
            if name == "accounts.db":
                db.executemany("INSERT INTO brokers VALUES(?)", [("b1",), ("b2",)])
                for t in ("sessions", "links", "invites"):
                    db.execute(f"CREATE TABLE {t}(key TEXT)")
    (tmp_path / "server").mkdir()
    (tmp_path / "bin").mkdir()
    docker = tmp_path / "bin" / "docker"
    docker.write_text(DOCKER.format(python=sys.executable, root=str(tmp_path)))
    docker.chmod(0o755)
    return tmp_path


def restore(server, fail=""):
    env = {"PATH": f"{server / 'bin'}:/usr/bin:/bin", "FAIL": fail}
    assert shutil.which("docker", path=env["PATH"]) == str(server / "bin" / "docker")
    return subprocess.run(["sh", "deploy/restore-copies.sh"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)


def there(server):
    return sorted(str(p.relative_to(server / "server")) for p in (server / "server").rglob("*.db"))


def test_a_full_restore(server):
    done = restore(server)
    assert done.returncode == 0, done.stderr
    assert there(server) == FILES
    backup.refuse_unfinished(server / "server")


@pytest.mark.parametrize("fail", ["accounts.db", "brokers/b1.db", "brokers/b2.db", "listing"])
def test_a_restore_that_stops_half_way_blocks_the_app_and_can_be_run_again(server, fail):
    stopped = restore(server, fail)
    assert stopped.returncode != 0 and "Everything is back" not in stopped.stdout
    with pytest.raises(backup.BackupError, match="restore-copies.sh"):
        backup.refuse_unfinished(server / "server")
    again = restore(server)
    assert again.returncode == 0, again.stderr
    assert there(server) == FILES
    backup.refuse_unfinished(server / "server")


@pytest.mark.parametrize("name", ["accounts.db", "brokers/b9.db", "restore.unfinished"])
def test_it_never_writes_over_what_it_did_not_bring(server, name):
    path = server / "server" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("20260101-000000")  # for the marker: a restore of a local backup that was interrupted
    refused = restore(server)
    assert refused.returncode != 0 and "nothing was restored" in refused.stderr
    assert path.read_text() == "20260101-000000"
