"""Runs the agent in the background and serves the dashboard's API. WhatsApp is simulated for every
broker who has not connected a number in Settings.

  python -m harness.api --practice    a simple rule-following stand-in agent: no key, no cost
  python -m harness.api --live        the real AI from .env; uses paid tokens
"""
import argparse
import logging
from datetime import time
from pathlib import Path

import uvicorn

from .. import mail
from ..autobackup import AutoBackup
from ..errors import ErrorLog
from ..memory import vault
from ..model.practice import PracticeModel
from ..model.router import router_from_env
from ..policy.limits import Limits
from ..settings import ROOT, load_env
from ..tools import mcp
from .app import create_app
from .whatsapp import MetaApp
from .worker import AlreadyRunning


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--practice", action="store_true")
    mode.add_argument("--live", action="store_true", help="the real AI; the same as leaving both out")
    p.add_argument("--port", type=int, default=8010)
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 only inside a container, where a proxy with https is in front")
    p.add_argument("--data", help="where accounts and loads are kept; practice and real data stay apart by default")
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if a.practice:
        env, model, tools, problems = {}, PracticeModel, (), ()
        limits = Limits(quiet_from=time.max, quiet_until=time.min, price_wait_minutes=1, agent_step_minutes=1)  # so it can be tried at night too
        print("PRACTICE AGENT: simple fixed rules, not AI. Nothing is sent and nothing costs money.", flush=True)
    else:
        env = load_env()
        try:
            real = bool(MetaApp.from_env(env))
            first = router_from_env(env, real)
        except ValueError as e:
            p.exit(2, f"{e}\nOr try the app without AI: python -m harness.api --practice\n")
        model, limits, (tools, problems) = lambda: router_from_env(env, real), Limits(), mcp.from_file()
        print("\n".join([f"REAL AI {first.chat[0].name}. Loads use paid tokens. " + ("Brokers can connect their WhatsApp number in Settings." if MetaApp.from_env(env) else "WhatsApp is simulated."), *first.skipped]), flush=True)
    data = Path(a.data or ROOT / "data" / ("practice" if a.practice else "app"))
    try:
        lock = vault.from_env(env)
    except vault.VaultError as e:
        p.exit(2, f"{e}\n")
    backups = None if a.practice else AutoBackup(data, env.get("BACKUP_TO"), encrypted=bool(lock))
    if not a.practice:
        print("People's data is encrypted." if lock else "People's data is NOT encrypted. Make a key once: python -m harness.memory.vault new", flush=True)
    app = create_app(data, model, vault=lock, backups=backups, errors=ErrorLog(data / "errors.log"), limits=limits, practice=a.practice, tools=tools, tool_problems=problems, whatsapp=MetaApp.from_env(env),
                     mail=mail.from_env(env), site=env.get("SITE_URL", "").rstrip("/"), demo_to=env.get("DEMO_TO", ""))
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
