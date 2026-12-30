"""Run the agent on real WhatsApp, for your own test numbers only. You approve in this terminal.

  python -m harness.serve            needs the WHATSAPP_ settings and an AI key in .env; see docs/WHATSAPP.md

It listens on this computer only. A tunnel or reverse proxy has to pass Meta's requests on to it.
"""
import argparse
import hmac
import queue
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .backup import BackupError, refuse_unfinished
from .channels import whatsapp
from .cli import command, show
from .memory.lock import AlreadyRunning, only_one
from .memory.store import Store
from .memory.vault import VaultError, from_env
from .model.router import router_from_env
from .runtime import inbox
from .runtime.harness import Harness
from .settings import ROOT, load_env
from .tools import mcp

PATH, MAX_BODY = "/webhooks/whatsapp", 4 * 1024 * 1024
HELP = """  transporter +919800000000 BLR-BHW,BLR-PUN Name of business     add one before they first write
  approve AP1 [override]     reject AP1 <reason>     tell L1 <instruction>     resume L1
  note <lasting rule>        forget N1     notes     status     quit
  pause                      stop all sending and the AI     resume-all     carry on
  delete-person SH_1         remove someone's data for good, when they ask; also takes a phone number"""


def webhook(port: int, db, secret: str, verify_token: str, vault=None) -> ThreadingHTTPServer:
    """Checks and saves what Meta posts. It answers only after saving, so Meta sends again whatever we could not keep."""
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def reply(self, code: int, body: bytes = b""):
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

        def do_GET(self):
            url = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            ok = url.path == PATH and q.get("hub.mode") == "subscribe" and hmac.compare_digest(q.get("hub.verify_token", "").encode(), verify_token.encode())
            self.reply(200, q.get("hub.challenge", "").encode()) if ok else self.reply(403)

        def do_POST(self):
            if urlsplit(self.path).path != PATH:
                return self.reply(404)
            size = self.headers.get("Content-Length", "")
            if not size.isdigit() or int(size) > MAX_BODY:
                return self.reply(413)
            raw = self.rfile.read(int(size))
            if not whatsapp.signed(raw, self.headers.get("X-Hub-Signature-256"), secret):
                return self.reply(401)
            try:
                store = Store(db, lambda: datetime.now(timezone.utc), vault=vault)
                try:
                    inbox.save(store, raw.decode("utf-8"))
                finally:
                    store.close()
            except (sqlite3.Error, UnicodeDecodeError):
                return self.reply(500)
            self.reply(200)

        def log_message(self, *a):  # request lines can hold the verify token
            pass
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def run(h: Harness, lines: "queue.Queue[str]"):
    """One loop does everything, so nothing in the database is touched by two workers at once."""
    shown = set()
    while True:
        inbox.process(h)
        h.run()
        show(h, shown)
        try:
            line = lines.get(timeout=1)
        except queue.Empty:
            continue
        if line == "quit":
            return
        if line:
            command(h, line, HELP)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8088)
    p.add_argument("--db", default=str(ROOT / "data" / "whatsapp.db"))
    a = p.parse_args()
    env = load_env()
    try:
        channel, model = whatsapp.from_env(env), router_from_env(env, real_people=True)
    except ValueError as e:
        p.exit(2, f"{e}\n")
    try:
        with only_one(a.db):  # a second copy would send too, and a restore must not replace the file now
            refuse_unfinished(Path(a.db).parent)
            start(a, env, channel, model)
    except (AlreadyRunning, BackupError, VaultError) as e:
        p.exit(2, f"{e}\n")


def start(a, env, channel, model):
    tools, problems = mcp.from_file()
    clock = lambda: datetime.now(timezone.utc)
    vault = from_env(env)
    h = Harness(Store(a.db, clock, vault=vault), model, channel, clock, more_tools=tools, tool_problems=problems)
    server = webhook(a.port, a.db, env["WHATSAPP_APP_SECRET"], env["WHATSAPP_VERIFY_TOKEN"], vault)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("\n".join([f"REAL WHATSAPP, {len(channel.allowed)} allowed numbers, model {model.chat[0].name}. Messages are really sent and use paid tokens.",
                     *model.skipped, f"Waiting for Meta at http://127.0.0.1:{a.port}{PATH}", HELP]), flush=True)
    lines: "queue.Queue[str]" = queue.Queue()

    def read_terminal():
        for line in sys.stdin:
            lines.put(line.strip())
    threading.Thread(target=read_terminal, daemon=True).start()
    try:
        run(h, lines)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
