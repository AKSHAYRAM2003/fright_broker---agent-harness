"""Run full loads and check the outcome.

  python evals/run_scenarios.py                                      offline, scripted agent: tests the harness
  python evals/run_scenarios.py --live --yes --runs 5 --models a,b   real models: tests their judgement, costs money
"""
import argparse
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals.live import live_models, options, repeat, save, totals
from evals.scenarios import SCENARIOS
from evals.world import World
from harness.model.scripted import ScriptedModel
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


def tokens_for(scenarios) -> int:
    """What one pass costs, measured on what the scripted agent was sent, plus a reply each time."""
    models = [run_scenario(s)[1] for s in scenarios]
    return sum(sum(map(tokens, seen)) + tokens({"tools": tools}) + 400 for m in models for seen, tools in zip(m.seen, m.offered))


def numbers(text: str) -> slice:
    """'5-9' or '7', counted from 1."""
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", text)
    first, last = (int(m[1]), int(m[2] or m[1])) if m else (0, 0)
    if not 1 <= first <= last <= len(SCENARIOS):
        raise argparse.ArgumentTypeError(f"write it like 1-16 or 7, up to {len(SCENARIOS)}")
    return slice(first - 1, last)


def main():
    p = options(__doc__)
    p.add_argument("--loads", type=numbers, default=slice(None), metavar="1-16", help="only these loads, by number, so one round can be split over two days")
    a = p.parse_args()
    chosen = SCENARIOS[a.loads]
    models = live_models(p, a, tokens_for(chosen)) if a.live else {"scripted agent": None}
    report, best = {}, 0
    for name, meter in models.items():
        started = time.monotonic()
        print(f"\n{name}")
        results = repeat(chosen, a.runs, lambda s: run_scenario(s, meter)[0], parallel=a.at_once if a.live else 1)
        passed = 0
        for s, runs in zip(chosen, results):
            good = sum(all(r.values()) for r in runs)
            passed += good == a.runs
            failed = sorted({c for r in runs for c, ok in r.items() if not ok})
            print(f"  {'PASS' if good == a.runs else 'FAIL'}  {good}/{a.runs}  {s.name}" + "".join(f"\n              ✗ {c}" for c in failed))
        best = max(best, passed)
        print(f"  {passed}/{len(chosen)} scenarios passed every run")
        if meter:
            report[name] = {"runs": a.runs, "scenarios": {s.name: r for s, r in zip(chosen, results)}, "ready": passed == len(SCENARIOS) and a.runs >= READY_RUNS,
                            **totals(meter, started, len(chosen) * a.runs, "load")}
    if a.live:
        print(f"\nSaved {save('scenarios', report)}")
    return best != len(chosen)


if __name__ == "__main__":
    sys.exit(main())
