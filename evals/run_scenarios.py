"""Run the full-load scenarios.

  python evals/run_scenarios.py                  offline, scripted agent: tests the harness
  python evals/run_scenarios.py --live --yes     real model from .env: tests the model's judgement, costs money
"""
import argparse
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals.scenarios import SCENARIOS
from harness.channels.simulated import SimulatedWhatsApp
from harness.memory.directory import seed_transporters
from harness.memory.store import Store
from harness.model.gateway import GatewayModel, settings_from_env
from harness.model.scripted import ScriptedModel
from harness.policy.limits import Limits
from harness.runtime.harness import Harness
from harness.settings import load_env

LIVE_TOKENS_PER_LOAD = 100_000


class World:
    def __init__(self, model, path, limits=Limits()):
        self.t = datetime(2026, 1, 5, 5, 30, tzinfo=timezone.utc)  # 11:00 IST
        self.model, self.path, self.limits, self.channel, self.h = model, path, limits, SimulatedWhatsApp(), None
        self.rejected = []
        self.restart()

    def restart(self):
        if self.h:
            self.h.store.close()
        store = Store(self.path, lambda: self.t)
        seed_transporters(store)
        self.h = Harness(store, self.model, self.channel, lambda: self.t, self.limits)

    def say(self, phone, text):
        self.h.receive(phone, text)
        self.h.run()

    def wait(self, **kw):
        self.t += timedelta(**kw)
        self.h.run()

    def sent(self, phone):
        return [m["text"] for m in self.channel.sent if m["phone"] == phone]

    def quotes(self):
        return self.h.store.rows("SELECT * FROM quotes")

    def trip(self):
        return self.h.store.row("SELECT * FROM trips")

    def tokens(self):
        return self.h.store.row("SELECT COALESCE(SUM(tokens_used),0) AS n FROM loads")["n"]


def run_scenario(scenario, model=None, limits=Limits()):
    with tempfile.TemporaryDirectory() as d:
        w = World(model or ScriptedModel(scenario.script), Path(d) / "eval.db", limits)
        try:
            scenario.play(w)
            checks = scenario.checks(w)
            if any(a["kind"] == "held" for a in w.h.alerts()) or any(a["kind"] == "model" for a in w.h.alerts()):
                checks["the agent ran without stalling"] = False
            return checks, w.tokens()
        finally:
            w.h.store.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--live", action="store_true")
    p.add_argument("--yes", action="store_true", help="confirm that you accept the cost of a live run")
    p.add_argument("--model", help="try another model from the same gateway")
    a = p.parse_args()
    model, limits = None, Limits()
    if a.live:
        try:
            s = settings_from_env({**load_env(), **({"MODEL_NAME": a.model} if a.model else {})})
        except ValueError as e:
            p.exit(2, f"{e}\n")
        limits = Limits(tokens_per_load=LIVE_TOKENS_PER_LOAD)
        print(f"Live run: {s['name']}, {len(SCENARIOS)} scenarios, stops near {LIVE_TOKENS_PER_LOAD:,} tokens each "
              f"(about {len(SCENARIOS) * LIVE_TOKENS_PER_LOAD:,} at most, mostly input). Check that model's price first.")
        if not a.yes:
            p.exit(2, "Add --yes to accept the cost.\n")
        model = GatewayModel(**s)
    failed = total = 0
    for sc in SCENARIOS:
        checks, tokens = run_scenario(sc, model, limits)
        ok = all(checks.values())
        failed += not ok
        total += tokens
        print(f"{'PASS' if ok else 'FAIL'}  {sc.name}" + "".join(f"\n        ✗ {c}" for c, passed in checks.items() if not passed))
    print(f"\n{len(SCENARIOS) - failed}/{len(SCENARIOS)} scenarios passed" + (f", {total:,} tokens used" if a.live else " (scripted agent)"))
    return failed


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
