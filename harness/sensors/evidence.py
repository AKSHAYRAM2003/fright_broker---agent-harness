"""What a message proves. Typed text proves the numbers in it; a photo or voice note only those that every reading agrees on."""
import re
from dataclasses import dataclass

from .numbers import all_numbers, is_per_tonne, money_amounts

_NEAR_UNCLEAR = re.compile(r"[\w.,]*\s*\[unclear\]\s*[\w.,]*")


@dataclass(frozen=True)
class Evidence:
    money: set[float]
    numbers: set[float]
    per_tonne: bool
    unclear: frozenset = frozenset()  # amounts seen in some readings but not all


def for_model(e: Evidence) -> dict:
    """The amounts the app itself read, so the model does not ask again for a clear price. Only a hint: `record_quote` checks the message again."""
    return {"amounts": sorted(int(n) if n == int(n) else n for n in e.money)} if e.money and not e.per_tonne else {}


def typed(text: str) -> Evidence:
    return Evidence(money_amounts(text), all_numbers(text), is_per_tonne(text))


def versions(caption: str, readings: list[str]) -> list[str]:
    """What was said, once per reading, without the words beside an [unclear] mark. The typed caption is part of each."""
    return ["\n".join(t for t in (_NEAR_UNCLEAR.sub(" ", r), caption) if t) for r in readings] or [caption]


def from_readings(caption: str, readings: list[str]) -> Evidence:
    own, parts = typed(caption), [typed(_NEAR_UNCLEAR.sub(" ", r)) for r in readings]
    if not parts:
        return own
    money, numbers = set.intersection(*(p.money for p in parts)), set.intersection(*(p.numbers for p in parts))
    return Evidence(own.money | money, own.numbers | numbers, own.per_tonne or any(p.per_tonne for p in parts),
                    frozenset(set.union(*(money_amounts(r) for r in readings)) - money))
