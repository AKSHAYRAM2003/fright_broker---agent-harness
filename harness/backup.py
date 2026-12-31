"""Copies of all data, and a way back. Safe to run while the app is running; only `restore` needs it stopped.

  python -m harness.backup create                 copy everything now
  python -m harness.backup list                   the backups there are
  python -m harness.backup check [name]           read one, or all, back and look for damage
  python -m harness.backup restore <name>         go back to a backup; today's data is saved as a backup first

Add --data data/practice for practice data, or --data data for the WhatsApp test. Backups go to a `backups` folder inside it; --to puts
them somewhere else. The running app makes one a day by itself, and a second copy where BACKUP_TO in .env says: see autobackup.py.
"""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .memory.lock import AlreadyRunning, only_one
from .policy.limits import IST
from .settings import ROOT

KEEP = 14
MANIFEST, UNFINISHED, PARTIAL = "manifest.json", "restore.unfinished", ".partial-"


class BackupError(Exception):
    pass


@dataclass
class Restored:
    saved: Optional[Path]  # the data as it was before, or None if there was none
    deleted_since: list[str] = field(default_factory=list)  # people whose data came back and has to be deleted again


def _databases(data: Path) -> list[str]:
    """Accounts first: a business that joins during the backup is then at worst a file without an account, never an account without its loads."""
    found = sorted(data.glob("*.db"), key=lambda p: (p.name != "accounts.db", p.name)) + sorted((data / "brokers").glob("*.db"))
    return [str(p.relative_to(data)) for p in found]


def _private(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def _raw_copy(src: Path, dst: Path):
    with open(src, "rb") as a, open(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as b:
        shutil.copyfileobj(a, b)
        b.flush()
        os.fsync(b.fileno())


def _sha(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _problem(path: Path) -> Optional[str]:
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)) as db:
            found = db.execute("PRAGMA integrity_check").fetchone()[0]
            return None if found == "ok" else found
    except sqlite3.DatabaseError as e:
        return str(e)


def _copy(src: Path, dst: Path) -> Optional[str]:
    """SQLite's own online copy, so it is one moment in time even while others write. A damaged file is copied as it is, and reported."""
    try:
        with closing(sqlite3.connect(f"{src.resolve().as_uri()}?mode=rw", uri=True, timeout=30)) as a, closing(sqlite3.connect(dst)) as b:
            a.backup(b)
            b.execute("PRAGMA journal_mode = DELETE")  # one file, with nothing beside it
        why = _problem(dst)
    except sqlite3.DatabaseError as e:
        why = str(e)
    if why:
        for end in ("", "-wal", "-shm"):
            if Path(f"{src}{end}").exists():
                _raw_copy(Path(f"{src}{end}"), Path(f"{dst}{end}"))
    return why


def _manifest(made: Path) -> dict:
    return json.loads((made / MANIFEST).read_text())


def listed(folder: Path) -> list[Path]:
    """Finished backups, oldest first."""
    return sorted(p.parent for p in folder.glob(f"[!.]*/{MANIFEST}"))


def made_at(made: Path) -> datetime:
    return datetime.fromisoformat(_manifest(made)["made_at"])


def encrypted(made: Path) -> bool:
    """Whether every broker's file in it is."""
    def one(path: Path) -> bool:
        try:
            with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)) as db:
                return bool(db.execute("SELECT 1 FROM vault").fetchone())
        except sqlite3.DatabaseError:  # made before there was encryption
            return False
    return all(one(made / name) for name in _manifest(made)["files"] if name != "accounts.db")


def damaged(made: Path) -> list[str]:
    return [name for name, f in _manifest(made)["files"].items() if f["damaged"]]


def create(data: Path, to: Optional[Path] = None, keep: int = KEEP) -> Path:
    """Copies, checks, and then removes the oldest. `keep` 0 removes nothing."""
    data, folder = Path(data), Path(to or Path(data) / "backups")
    if not _databases(data):
        raise BackupError(f"There is no data in {data}.")
    with only_one(_private(folder) / "create"):
        for left in folder.glob(f"{PARTIAL}*"):  # a backup that was interrupted
            shutil.rmtree(left)
        now = datetime.now(timezone.utc)
        name = now.strftime("%Y%m%d-%H%M%S-%f")
        part, files = _private(folder / f"{PARTIAL}{name}"), {}
        for db in _databases(data):
            _private((part / db).parent)
            why = _copy(data / db, part / db)
            files[db] = {"sha256": _sha(part / db), "bytes": (part / db).stat().st_size, "damaged": why}
        (part / MANIFEST).write_text(json.dumps({"made_at": now.isoformat(timespec="seconds"), "files": files}, indent=1))
        for p in part.rglob("*"):
            if p.is_file():
                p.chmod(0o600)
        made = part.rename(folder / name)  # it exists only once it is complete
        if keep:
            prune(folder, keep)
        return made


def prune(folder: Path, keep: int):
    """Removes the oldest. Counted apart, so damaged copies never push out the last good one."""
    for some in ([b for b in listed(folder) if not damaged(b)], [b for b in listed(folder) if damaged(b)]):
        for old in some[:-keep]:
            shutil.rmtree(old)


def check(made: Path) -> list[str]:
    """What is wrong with a backup. Reads every file in full."""
    problems, files = [], _manifest(made)["files"]
    for name in sorted({*files, *_databases(made)}):
        path = made / name
        if name not in files or not path.exists():
            problems.append(f"{name} is {'unexpected' if path.exists() else 'missing'}")
        elif files[name]["damaged"]:
            problems.append(f"{name} was already damaged when it was copied: {files[name]['damaged']}")
        elif _sha(path) != files[name]["sha256"]:
            problems.append(f"{name} has changed since it was made")
        elif why := _problem(path):
            problems.append(f"{name} is damaged: {why}")
    return problems


def refuse_unfinished(data: Path):
    """Asked when a program starts: half old and half new data must not be used."""
    mark = Path(data) / UNFINISHED
    if mark.exists():
        what = mark.read_text()
        again = "sh deploy/restore-copies.sh, from the project folder" if what == "copies" else f"python -m harness.backup restore {what} --data {data}"
        raise BackupError(f"A restore of {data} was interrupted. Run it again: {again}")


def restore(data: Path, name: str, to: Optional[Path] = None) -> Restored:
    data, folder = Path(data), Path(to or Path(data) / "backups")
    made = next((b for b in listed(folder) if b.name == name), None)
    if not made:
        raise BackupError(f"There is no backup called {name!r}. See: python -m harness.backup list")
    if problems := check(made):
        raise BackupError(f"This backup cannot be used: {'; '.join(problems)}. Nothing was changed.")
    with only_one(data / "service"):
        return _with_all_locked(data, made, folder, sorted({*_databases(data), *_databases(made)}))


def _with_all_locked(data: Path, made: Path, folder: Path, names: list[str], at: int = 0) -> Restored:
    if at < len(names):
        with only_one(data / names[at]):
            return _with_all_locked(data, made, folder, names, at + 1)
    saved = create(data, folder, keep=0) if _databases(data) else None
    new = _databases(made)
    for db in new:
        _raw_copy(made / db, _staged(data / db))
    if "accounts.db" in new:
        _sign_everyone_out(_staged(data / "accounts.db"))
    (data / UNFINISHED).write_text(made.name)
    _swap(data, new, [n for n in _databases(data) if n not in new])
    (data / UNFINISHED).unlink()
    return Restored(saved, _deleted_since(saved, made) if saved else [])


def _staged(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.with_name(path.name + ".restoring")


def _swap(data: Path, new: list[str], gone: list[str]):
    for name in [*new, *gone]:
        for end in ("-wal", "-shm", "-journal"):  # they belong to the old file and would spoil the new one
            Path(f"{data / name}{end}").unlink(missing_ok=True)
        if name in new:
            os.replace(_staged(data / name), data / name)
        else:
            (data / name).unlink()


def _sign_everyone_out(accounts: Path):
    """An old session, invite code or password link must not come back to life."""
    with closing(sqlite3.connect(accounts)) as db, db:
        for table in ("sessions", "invites", "links"):
            if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                db.execute(f"DELETE FROM {table}")


def _deleted_since(saved: Path, made: Path) -> list[str]:
    def people(path: Path) -> set[str]:
        try:
            with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)) as db:
                return {r[0] for r in db.execute("SELECT contact_id FROM deletions WHERE done_at IS NOT NULL")}
        except sqlite3.DatabaseError:  # not there, damaged, or older than this feature
            return set()
    return [f"{who} in {db}" for db in _databases(made) for who in sorted(people(saved / db) - people(made / db))]


def main(argv: Optional[list[str]] = None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["create", "list", "restore", "check"])
    p.add_argument("name", nargs="?")
    p.add_argument("--data", type=Path, default=ROOT / "data" / "app")
    p.add_argument("--to", type=Path, help="the folder with the backups")
    p.add_argument("--keep", type=int, default=KEEP, help=f"how many to keep; default {KEEP}")
    a = p.parse_args(argv)
    if a.keep < 1:
        p.error("--keep must be at least 1")
    folder = a.to or a.data / "backups"
    try:
        if a.action == "create":
            made = create(a.data, a.to, a.keep)
            print(f"Saved and checked {made}")
            if bad := damaged(made):
                p.exit(1, f"DAMAGED in the app itself, not only in the copy: {', '.join(bad)}. Earlier backups were kept.\n")
        elif a.action == "restore":
            if not a.name:
                p.error("say which backup: see `list`")
            done = restore(a.data, a.name, a.to)
            print(f"Restored {a.name}. Everyone has to sign in again, and unused invite codes no longer work.")
            if done.saved:
                print(f"The data from before is saved as {done.saved.name}.")
            if done.deleted_since:
                print(f"DELETE AGAIN: these people asked to be deleted after this backup was made, and are back: {'; '.join(done.deleted_since)}.")
        else:
            found = [b for b in listed(folder) if a.name in (None, b.name)]
            if a.name and not found:
                raise BackupError(f"There is no backup called {a.name!r}.")
            bad = False
            for b in found:
                m = _manifest(b)
                problems = check(b) if a.action == "check" else [f"{n} is damaged" for n in damaged(b)]
                bad |= bool(problems)
                print(f"{b.name}  {datetime.fromisoformat(m['made_at']).astimezone(IST):%d %b %Y, %I:%M %p IST}  {len(m['files'])} databases, "
                      f"{sum(f['bytes'] for f in m['files'].values()) / 1e6:.1f} MB  {'; '.join(problems) or ('good' if a.action == 'check' else '')}".rstrip())
            if not found:
                print(f"No backups in {folder}.")
            if bad and a.action == "check":
                p.exit(1)
    except (BackupError, AlreadyRunning, OSError) as e:
        p.exit(2, f"{e}\n")


if __name__ == "__main__":
    main()
