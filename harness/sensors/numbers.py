"""Finds the numbers that are really in a message, so the model cannot invent one."""
import re

from .lexicon import normalize_script_digits

_GAP = r"[\s.–-]{0,3}"
_MOBILE = re.compile(rf"(?<!\d)(?:(?:\+|00)?91{_GAP}|0{_GAP})?([6-9]\d(?:{_GAP}\d){{8}})(?!\d)")  # however the digits are grouped
_LONG = re.compile(r"(?<!\d)0\d{2,4}[\s-]\d{6,8}(?!\d)|\d{9,}")  # landlines, and anything long enough to be a phone, account or ID number
_BANK = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b|(?<!\d)\d{4}(?:[\s-]\d{4}){2,4}(?:[\s-]\d{1,3})?(?!\d)|\b(?:a/c|acc?t|account)\b[\s.:#-]*(?:(?:no|number)\b[\s.:#-]*)?\d[\d\s-]{4,}\d|[\w.-]{2,}@[a-z][\w.-]+", re.I)  # IFSC code, card, account, UPI id
_PLATE = re.compile(r"\b[a-z]{2}[\s-]?\d{1,2}[\s-]?[a-z]{1,3}[\s-]?\d{4}\b", re.I)
_DATE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
_START = r"(?<![A-Za-z\d])(?<!\d[.,])"
_THOUSAND = r"(?:k|thousand|hazaa?r|hajaa?r|saa?vira|हज़ार|हज़ार|हजार|ಸಾವಿರ)"
_LAKH = r"(?:lakhs?|lacs?|l|लाख|ಲಕ್ಷ)"
_SCALED = [(re.compile(rf"{_START}(\d+(?:\.\d+)?)\s*{unit}(?!\w)", re.I), scale)
           for unit, scale in ((_THOUSAND, 1_000), (_LAKH, 100_000))]
_PLAIN = re.compile(rf"{_START}(\d{{1,3}}(?:,\d{{2,3}})+|\d{{4,6}})(?!\d)(?!\.\d)(?!\s*(?:kgs?|kms?)\b)", re.I)
_LAKH_AND_THOUSAND = re.compile(rf"{_START}(\d+)\s*{_LAKH}\s+(?:(\d{{1,2}}(?:\.\d+)?)\s*{_THOUSAND}(?!\w)|(\d{{1,2}},?\d{{3}})(?![\d,]))", re.I)
_RANGE = re.compile(rf"{_START}\d[\d,.]*\s*{_THOUSAND}?\s*(?:-|–|\bto\b|\bse\b|से)\s*(?:\d[\d,.]*\s*{_THOUSAND}(?!\w)|\d{{1,3}}(?:,\d{{2,3}})+|\d{{4,6}}(?!\d))", re.I)
_PER_TONNE = re.compile(r"(?:\bper|/|\bprati|प्रति|ಪ್ರತಿ)\s*(?:mt\b|ton|टन|ಟನ್)|\bpmt\b|\bton\s*k[ae]\s*(?:hisa+b|rate)", re.I)


def redact_phones(text: str) -> str:
    """Hides phone numbers, and bank, card and UPI details, before a model sees the text."""
    return _BANK.sub("[bank detail hidden]", _LONG.sub("[phone hidden]", _MOBILE.sub("[phone hidden]", normalize_script_digits(text))))


def mobiles(text: str) -> list[str]:
    """Indian mobile numbers in the text, once each. For the app only; never shown to a model."""
    return list(dict.fromkeys("+91" + re.sub(r"\D", "", n) for n in _MOBILE.findall(normalize_script_digits(text))))


def money_amounts(text: str) -> set[float]:
    """Every rupee amount written in digits. Prices spelled in words are not recognised."""
    t = _DATE.sub(" ", _PLATE.sub(" ", redact_phones(text)))
    t = re.sub(r"(?:₹|\brs\.?|\binr)\s*(?=\d)", " ₹ ", t, flags=re.I)
    t = _RANGE.sub(" ", t)  # "45-46k" is not an offer
    found = set()

    def together(m):
        found.add(int(m[1]) * 100_000 + round(float(m[2]) * 1000 if m[2] else float(m[3].replace(",", "")), 2))
        return " "
    t = _LAKH_AND_THOUSAND.sub(together, t)  # "1 lakh 46 thousand" is one amount, not two
    found |= {round(float(m) * scale, 2) for rx, scale in _SCALED for m in rx.findall(t)}
    found |= {float(m.replace(",", "")) for m in _PLAIN.findall(t)}
    return {n for n in found if n >= 1000}


def all_numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", redact_phones(text))}


def is_per_tonne(text: str) -> bool:
    return bool(_PER_TONNE.search(normalize_script_digits(text)))
