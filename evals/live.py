"""Shared by the evals: real models from .env, a spending limit, cost and time totals, and repeated runs side by side."""
import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from harness.model.base import ModelError
from harness.model.providers import split
from harness.model.router import router_from_env
from harness.settings import load_env

RESULTS = Path(__file__).parent / "results"
WORKERS = 4  # loads at once; --at-once 1 suits an account with little or no credit


class Meter:
    """Passes calls on to a model, adds up what they cost, and stops at the limit."""

    def __init__(self, model, max_usd: float, max_tokens: int):
        self.model, self.max_usd, self.max_tokens, self.lock = model, max_usd, max_tokens, threading.Lock()
        self.calls = self.tokens = self.written = self.reasoning = self.cached = self.cost = self.seconds = 0
        self.stopped = False

    def can_read(self, kind):
        return self.model.can_read(kind)

    def complete(self, messages, tools):
        return self._count(lambda: self.model.complete(messages, tools))

    def read(self, media, attempt=0):
        return self._count(lambda: self.model.read(media, attempt))

    def _count(self, ask):
        if self.cost >= self.max_usd or self.tokens >= self.max_tokens:
            self.stopped = True
            raise ModelError("The eval reached its spending limit.")
        r = ask()
        with self.lock:
            self.written, self.reasoning, self.cached = self.written + r.written, self.reasoning + r.reasoning, self.cached + r.cached
            self.calls, self.tokens, self.cost, self.seconds = self.calls + 1, self.tokens + r.tokens, self.cost + (r.cost or 0), self.seconds + r.seconds
        return r


def options(doc: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--live", action="store_true", help="use real models from .env")
    p.add_argument("--yes", action="store_true", help="accept the cost shown")
    p.add_argument("--models", help="main models to compare, as provider:model, separated by commas; default MODEL_NAME")
    p.add_argument("--runs", type=int, default=1, help="times to repeat; a model must pass 5 in a row to be ready")
    p.add_argument("--at-once", type=int, default=WORKERS, help="loads to run side by side; use 1 if the provider answers 402 or 429")
    p.add_argument("--max-usd", type=float, default=3.0, help="stop a model's run at this cost, when the gateway reports cost")
    return p


def price(name: str):
    """Input price in dollars per token from the provider's public list, or None."""
    provider, model = split(name)
    try:
        return provider.price(model)
    except Exception:
        return None


def live_models(p, a, tokens_needed: int, readers_only: bool = False) -> dict[str, Meter]:
    """Shows the estimate and returns the models, or exits if the cost was not accepted."""
    env, models = load_env(), {}
    names = [None] if readers_only else [n.strip() for n in (a.models or env.get("MODEL_NAME") or "").split(",") if n.strip()] or [None]
    for name in names:
        try:
            # A comparison must test the named model, so its fallbacks and stronger helper are switched off.
            model = router_from_env({**env, **({"MODEL_NAME": name, "MODEL_FALLBACKS": "", "MODEL_STRONG": ""} if name else {})})
        except ValueError as e:
            p.exit(2, f"{e}\n")
        models[name or "readers"] = Meter(model, a.max_usd, tokens_needed * a.runs * 3)
        each = None if readers_only else price(name)
        cost = f"about ${tokens_needed * a.runs * each * 1.3:.2f}" if each is not None else "price unknown; check the gateway's price list"
        print(f"{name or 'image and voice readers'}: about {tokens_needed * a.runs:,} tokens, {cost}. Stops at ${a.max_usd:.2f} or {tokens_needed * a.runs * 3:,} tokens.")
        print("".join(f"  {why}\n" for why in model.skipped), end="")
    if not a.yes:
        p.exit(2, "Nothing was run. Add --yes to accept the cost.\n")
    return models


def repeat(cases: list, runs: int, one, parallel: int) -> list[list]:
    """results[i] holds the outcome of every run of cases[i]."""
    with ThreadPoolExecutor(max(parallel, 1)) as pool:
        jobs = [[pool.submit(one, c) for _ in range(runs)] for c in cases]
        return [[j.result() for j in row] for row in jobs]


def save(kind: str, report: dict) -> Path:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{datetime.now():%Y%m%d-%H%M%S}-{kind}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def totals(meter: Meter, started: float, units: int, unit: str) -> dict:
    t = {"calls": meter.calls, "tokens": meter.tokens, "written": meter.written, "reasoning": meter.reasoning, "cached": meter.cached, "usd": round(meter.cost, 4), f"tokens_per_{unit}": meter.tokens // max(units, 1),
         f"usd_per_{unit}": round(meter.cost / max(units, 1), 4), f"model_seconds_per_{unit}": round(meter.seconds / max(units, 1), 1), "minutes": round((time.monotonic() - started) / 60, 1)}
    print("  " + ", ".join(f"{k.replace('_', ' ')} {v:,}" for k, v in t.items()) + ("  STOPPED AT THE SPENDING LIMIT" if meter.stopped else ""))
    return t
