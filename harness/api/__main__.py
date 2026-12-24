"""Runs the agent in the background and serves the dashboard's API, on this computer only. WhatsApp is simulated.

  python -m harness.api --practice    a simple rule-following stand-in agent: no key, no cost
  python -m harness.api               the real AI from .env; uses paid tokens
"""
import argparse
import logging
from datetime import time

import uvicorn

from ..model.practice import PracticeModel
from ..model.router import router_from_env
from ..policy.limits import Limits
from ..settings import ROOT, load_env
from ..tools import mcp
from .app import create_app
from .worker import AlreadyRunning


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--practice", action="store_true")
    p.add_argument("--port", type=int, default=8010)
    p.add_argument("--data", help="where accounts and loads are kept; practice and real data stay apart by default")
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if a.practice:
        model, tools, problems = PracticeModel, (), ()
        limits = Limits(quiet_from=time.max, quiet_until=time.min, price_wait_minutes=1, agent_step_minutes=1)  # so it can be tried at night too
        print("PRACTICE AGENT: simple fixed rules, not AI. Nothing is sent and nothing costs money.", flush=True)
    else:
        env = load_env()
        try:
            first = router_from_env(env)
        except ValueError as e:
            p.exit(2, f"{e}\nOr try the app without AI: python -m harness.api --practice\n")
        model, limits, (tools, problems) = lambda: router_from_env(env), Limits(), mcp.from_file()
        print("\n".join([f"REAL AI {first.chat[0].name}. Loads use paid tokens. WhatsApp is simulated.", *first.skipped]), flush=True)
    app = create_app(a.data or ROOT / "data" / ("practice" if a.practice else "app"), model, limits=limits, practice=a.practice, tools=tools, tool_problems=problems)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
