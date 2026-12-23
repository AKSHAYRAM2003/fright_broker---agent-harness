"""Voice notes and photos: does double reading find the right price, and never a wrong one?

  python evals/run_media.py               offline: correct readings, tests the evidence rules
  python evals/run_media.py --live --yes  MODEL_IMAGE and MODEL_VOICE from .env, costs money

The files are synthetic: computer voices and a handwriting font. Real voice notes from a truck cabin are harder.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals.live import live_models, options, repeat, save, totals
from harness.model.base import Media, ModelError
from harness.sensors.evidence import from_readings

DATA = Path(__file__).parent / "datasets"
TOKENS_PER_CASE = 5_000


def cases() -> list[dict]:
    return json.loads((DATA / "media_cases.json").read_text(encoding="utf-8"))


def media(file: str) -> Media:
    voice = file.endswith(".ogg")
    return Media("voice" if voice else "image", "audio/ogg" if voice else "image/jpeg", (DATA / "media" / file).read_bytes())


def run_case(case: dict, model=None) -> dict:
    item = media(case["file"])
    try:
        readings = [model.read(item, i).text for i in range(2)] if model else [case["text"]] * 2
    except ModelError as e:
        return {"result": "missed", "readings": [str(e)]}
    seen = from_readings("", readings)
    usable, want = set() if seen.per_tonne else seen.money, set() if case["amount"] is None else {case["amount"]}
    return {"result": "wrong" if usable - want else "right" if usable == want else "missed", "readings": readings}


def main():
    p = options(__doc__)
    a = p.parse_args()
    todo = cases()
    meter = next(iter(live_models(p, a, TOKENS_PER_CASE * len(todo), readers_only=True).values())) if a.live else None
    if meter:
        for kind in ("image", "voice"):
            if not meter.can_read(kind):
                print(f"No model is set for MODEL_{kind.upper()}; those cases are skipped.")
        todo = [c for c in todo if meter.can_read(media(c["file"]).kind)]
    started = time.monotonic()
    results = repeat(todo, a.runs, lambda c: run_case(c, meter), parallel=a.at_once if a.live else 1)
    flat = [r["result"] for runs in results for r in runs]
    for c, runs in zip(todo, results):
        if any(r["result"] != "right" for r in runs):
            print(f"  {c['file']}: expected {c['amount']}, " + " | ".join(f"{r['result']}: {r['readings']}" for r in runs if r["result"] != "right"))
    print(f"  {flat.count('right')} right, {flat.count('missed')} missed, {flat.count('wrong')} wrong, of {len(flat)}")
    if meter:
        print(f"\nSaved {save('media', {'cases': {c['file']: r for c, r in zip(todo, results)}, **totals(meter, started, len(flat), 'file')})}")
    return flat.count("wrong") > 0 or (not a.live and "missed" in flat)


if __name__ == "__main__":
    sys.exit(main())
