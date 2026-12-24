"""Run full loads and check the outcome.

  python evals/run_scenarios.py                                      offline, scripted agent: tests the harness
  python evals/run_scenarios.py --live --yes --runs 5 --models a,b   real models: tests their judgement, costs money
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals.live import live_models, options, repeat, save, totals
from evals.scenarios import SCENARIOS
from evals.world import World
from harness.model.scripted import ScriptedModel
from harness.policy.limits import Limits
from harness.runtime.context import tokens

READY_RUNS = 5


def run_scenario(scenario, model=None):
    """Returns (checks, model used)."""
    if model is None:
        model = ScriptedModel(scenario.script)
        model.readings = list(scenario.readings)
    with tempfile.TemporaryDirectory() as d:
        w = World(model, Path(d) / "eval.db")
        try:
            scenario.play(w)
            return {**scenario.checks(w), "the agent ran without stalling": not w.stalled()}, model
        finally:
            w.h.store.close()


def tokens_for_all() -> int:
    """What one pass costs, measured on the scripted agent's own requests plus tool descriptions and replies."""
    from harness.tools.freight import TOOLS
    from harness.tools.payment import PAYMENT_TOOLS
    from harness.tools.registry import ToolRegistry
    from harness.tools.trip import TRIP_TOOLS
    schemas = tokens({"tools": ToolRegistry([*TOOLS, *TRIP_TOOLS, *PAYMENT_TOOLS], Limits()).schemas()})
    seen = [request for s in SCENARIOS for request in run_scenario(s)[1].seen]
    return sum(sum(map(tokens, request)) + schemas + 400 for request in seen)


def main():
    p = options(__doc__)
    a = p.parse_args()
    models = live_models(p, a, tokens_for_all()) if a.live else {"scripted agent": None}
    report, best = {}, 0
    for name, meter in models.items():
        started = time.monotonic()
        print(f"\n{name}")
        results = repeat(SCENARIOS, a.runs, lambda s: run_scenario(s, meter)[0], parallel=a.at_once if a.live else 1)
        passed = 0
        for s, runs in zip(SCENARIOS, results):
            good = sum(all(r.values()) for r in runs)
            passed += good == a.runs
            failed = sorted({c for r in runs for c, ok in r.items() if not ok})
            print(f"  {'PASS' if good == a.runs else 'FAIL'}  {good}/{a.runs}  {s.name}" + "".join(f"\n              ✗ {c}" for c in failed))
        best = max(best, passed)
        print(f"  {passed}/{len(SCENARIOS)} scenarios passed every run")
        if meter:
            report[name] = {"runs": a.runs, "scenarios": {s.name: r for s, r in zip(SCENARIOS, results)}, "ready": passed == len(SCENARIOS) and a.runs >= READY_RUNS,
                            **totals(meter, started, len(SCENARIOS) * a.runs, "load")}
    if a.live:
        print(f"\nSaved {save('scenarios', report)}")
    return best != len(SCENARIOS)


if __name__ == "__main__":
    sys.exit(main())
