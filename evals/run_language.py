"""Language and price cases through the agent: what does it save from one real-looking message?

  python evals/run_language.py               offline: an agent that always answers correctly. Shows the checks accept every right answer
  python evals/run_language.py --live --yes  real models, costs money
  python evals/run_language.py --old         the old rules-only parser, for comparison

A WRONG value was saved and could cost money. A MISSED value was left out, so the agent would ask.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals.live import live_models, options, repeat, save, totals
from evals.scenarios import SHARMA, SHIPPER, START, FULL
from evals.world import World
from harness.model.scripted import ScriptedModel, call, say

DATA = Path(__file__).parent / "datasets"
LOAD_FIELDS = {"origin": "origin", "destination": "destination", "material": "material_type", "weight_tonnes": "weight_tonnes", "vehicle": "vehicle_category", "customer_rate": "target_rate_inr"}
NAMES = ("origin", "destination", "material")
TOKENS_PER_CASE = 14_000  # about three calls


def cases() -> list[dict]:
    language = json.loads((DATA / "benchmark_cases.json").read_text(encoding="utf-8"))
    prices = json.loads((DATA / "price_cases.json").read_text(encoding="utf-8"))
    return language + [{"id": c["id"], "language": "Prices", "type": "transporter_quote", "input_text": c["text"], "expected": {"quoted_amount": c["amount"]}} for c in prices]


def accepted(case: dict, field: str) -> list[str]:
    return [*case.get("also_accept", {}).get(field, []), case["expected"][field]]


def same_name(actual: str, names: list[str]) -> bool:
    """Extra words such as a city after an area are fine; a cut-off name is not."""
    clean = lambda x: "".join(c for c in x.lower() if c not in " ,.-")
    return any(clean(n) in clean(actual) for n in names)


def grade(case: dict, w: World) -> dict:
    """{"wrong": [...], "missed": [...]}"""
    out, e = {"wrong": [], "missed": []}, case["expected"]

    def check(name, got, want, same):
        if got is None and want is None or got is not None and want is not None and same:
            return
        out["missed" if got is None else "wrong"].append(f"{name}: expected {want}, got {got}")
    if case["type"] == "load_inquiry":
        load = w.load()
        for column, field in LOAD_FIELDS.items():
            got, want = load[column], e[field]
            check(column, got, want, want is not None and got is not None and (same_name(got, accepted(case, field)) if column in NAMES else got == want))
        if not e["is_complete"] and not w.sent(SHIPPER):
            out["missed"].append("did not ask the shipper for the missing details")
        return out
    quote = next((q for q in w.quotes() if q["status"] == "open"), None)
    check("price", quote and quote["amount"], e["quoted_amount"], quote and quote["amount"] == e["quoted_amount"])
    if quote and "loading_unloading_charges" in e:
        check("charges", quote["charges"], e["loading_unloading_charges"], quote["charges"] == e["loading_unloading_charges"])
    if quote and "toll" in case["input_text"].lower() and "includes_tolls" in e and quote["tolls_included"] is not None:
        check("tolls", quote["tolls_included"], int(e["includes_tolls"]), quote["tolls_included"] == e["includes_tolls"])
    return out


def right_answer(case: dict) -> ScriptedModel:
    e = case["expected"]
    if case["type"] == "load_inquiry":
        args = {"origin": accepted(case, "origin")[0], "destination": accepted(case, "destination")[0], "material": accepted(case, "material_type")[0],
                "weight_tonnes": e["weight_tonnes"], "vehicle": e["vehicle_category"], "shipper_rate": e["target_rate_inr"]}
        steps = [call("record_load_details", message_id="M1", **{k: v for k, v in args.items() if v is not None})]
        return ScriptedModel(steps + ([] if e["is_complete"] else [call("ask_shipper", text="Namaste ji, how many tonnes and which truck?")]) + [say("ok")])
    if e["quoted_amount"] is None:
        return ScriptedModel([call("follow_up_transporter", transporter_id="TR_01", text="Please share the total freight in digits ji."), say("ok")])
    return ScriptedModel([call("record_quote", message_id="M4", amount=e["quoted_amount"], charges=e.get("loading_unloading_charges", 0)), say("ok")])


def run_case(case: dict, model=None) -> dict:
    model = model or right_answer(case)
    with tempfile.TemporaryDirectory() as d:
        w = World(model, Path(d) / "eval.db")
        try:
            if case["type"] == "load_inquiry":
                w.say(SHIPPER, case["input_text"])
            else:  # the load is set up by a script, so only the reply is being tested
                w.h.model = ScriptedModel(START)
                w.say(SHIPPER, FULL)
                w.h.model = model
                w.say(SHARMA, case["input_text"])
            result = grade(case, w)
            result["missed"] += [f"stalled: {r}" for r in w.stalled()]
            return result
        finally:
            w.h.store.close()


def main():
    p = options(__doc__)
    p.add_argument("--old", action="store_true")
    a = p.parse_args()
    if a.old:
        return subprocess.call([sys.executable, str(Path(__file__).parent / "run_baseline.py")])
    todo = cases()
    models = live_models(p, a, TOKENS_PER_CASE * len(todo)) if a.live else {"always-correct agent": None}
    report, any_perfect = {}, False
    for name, meter in models.items():
        started = time.monotonic()
        print(f"\n{name}")
        results = repeat(todo, a.runs, lambda c: run_case(c, meter), parallel=a.at_once if a.live else 1)
        wrong = missed = right = 0
        for c, runs in zip(todo, results):
            bad, left = sum(bool(r["wrong"]) for r in runs), sum(bool(r["missed"]) and not r["wrong"] for r in runs)
            wrong, missed, right = wrong + bad, missed + left, right + (a.runs - bad - left)
            if bad or left:
                print(f"  {'WRONG ' if bad else 'MISSED'}  {c['id']}" + "".join(f"\n              ✗ {x}" for x in sorted({x for r in runs for x in r["wrong"] + r["missed"]})))
        print(f"  {right} right, {missed} missed, {wrong} wrong, of {len(todo) * a.runs}")
        any_perfect |= wrong == 0 and (a.live or missed == 0)
        if meter:
            report[name] = {"runs": a.runs, "right": right, "missed": missed, "wrong": wrong, "cases": {c["id"]: r for c, r in zip(todo, results)}, **totals(meter, started, len(todo) * a.runs, "case")}
    if a.live:
        print(f"\nSaved {save('language', report)}")
    return not any_perfect


if __name__ == "__main__":
    sys.exit(main())
