"""Checks every message the agent wants to send without approval."""
import re
from typing import Iterable

from .lexicon import normalize_script_digits
from .numbers import all_numbers, money_amounts, redact_phones

_MONEY = re.compile(
    r"₹|\brs\b|\binr\b|rupees?|रुपय|ರೂಪಾಯಿ|thousand|\bhazaa?r|\bhajaa?r|\bsaa?vira|हज़ार|हज़ार|हजार|ಸಾವಿರ|\blakhs?\b|\blacs?\b|लाख|ಲಕ್ಷ|\d\s*k\b|\d{4,}|\d,\d{2,3}",
    re.I)
_PRIVATE = re.compile(r"\b(?:margin|profit|commission|mark-?up)\b|मुनाफ|कमीशन|ಲಾಭ", re.I)
_COMMIT = re.compile(
    r"\bbooked\b|\bbooking (?:is )?(?:confirmed|done)|\b(?:truck|load|deal|rate|order) (?:is )?(?:confirmed|final|finali[sz]ed|done|fixed)\b|\bpakka\b|\bwe (?:confirm|accept|agree)\b",
    re.I)


def outbound_problems(text: str, secret_amounts: Iterable[float] = (), private_names: Iterable[str] = ()) -> list[str]:
    t = normalize_script_digits(text)
    problems = []
    if redact_phones(t) != t:
        problems.append("contains a phone number")
    if _MONEY.search(t) or money_amounts(t):
        problems.append("mentions an amount of money; use an approval tool for prices")
    numbers = all_numbers(t)
    if any(s in numbers or s / 1000 in numbers for s in secret_amounts):
        problems.append("contains a private price from this load")
    if _PRIVATE.search(t):
        problems.append("mentions the broker's margin")
    if _COMMIT.search(t):
        problems.append("sounds like a booking or price commitment")
    if any(n and re.search(rf"\b{re.escape(n)}\b", t, re.I) for n in private_names):
        problems.append("names the other party on this load")
    return problems
