"""What a photo of a delivery receipt says, and what messages say about damage and payment.

The reader model only writes down what is on the paper. This code judges it, and every doubt becomes a problem for a person.
"""
import re
from datetime import date, timedelta
from typing import Iterable, Optional

from .documents import _found, dates, plates
from .lexicon import normalize_script_digits
from .numbers import redact_phones

# --- damage, shortage, rejection --------------------------------------------------
_BAD = re.compile(
    r"\bdamag\w*|\bshortages?\b|\bshort\b(?!\s+(?:time|route|cut|notice|while))|\bbroken?\b|\bbreakages?\b|\bmissing\b|\bleak\w*|\btorn\b|\bwet\b|\bspoil\w*|\bdent(?:s|ed)?\b|\bscratch\w*|\bcrush\w*|"
    r"\breject\w*|\brefus\w*|\bnot accept\w*|\bclaims?\b|\bcomplain\w*|\btamper\w*|\bphat[aie]\b|\bt(?:oo|u)t(?:[aie]|\s*ga?y[aei])\w*|\bbh?(?:ee|i)g\w*|\bgeel[aie]\b|\bkhara+b\b|\bnuks[ae]*n\b|"
    r"\b\d+\s+(?:\w+\s+)?(?:less|kam)\b|\bkam\s+(?:hai|h|aay[aei]|mil[aei]|nikl[aei])\b|"
    r"कम\s*(?:है|हैं|आ|मिल|निकल)|टूट|फट|भीग|गील|खराब|ख़राब|नुकसान|क्षति|डैमेज|शॉर्ट|ಹಾನಿ|ಒಡೆ|ಕಡಿಮೆ|ಹರಿದ|ನಷ್ಟ|ಡ್ಯಾಮೇಜ್", re.I)
_GOODS = r"(?:bags?|box(?:es)?|cartons?|ctns?|pkgs?|packages?|cases?|drums?|pallets?|rolls?|bundles?|pcs|pieces|nos?|pet[iy]|bor[iy]|goods|material|maal|items?)"
_GONE = re.compile(
    rf"\blost\b|\bmismatch\w*|\bpilfer\w*|\btheft\b|\bstolen\b|\bchori\b|\bga+yab\b|\brust\w*|\bstain\w*|\bmelt\w*|\bdeform\w*|\bunder protest\b|\bsubject to\b|\b(?:not|un)\s*checked\b|"
    rf"\bdebit note\b|\bbad condition\b|\bdifference\b|\bless\s+(?:by\s+)?\d|\bseal\s+(?:is\s+|was\s+)?(?:not|open|cut|nahin?)\b|\bwrong\s+{_GOODS}\b|\b{_GOODS}\s+(?:\w+\s+)?(?:cut|open(?:ed)?|return(?:ed)?)\b|"
    rf"\bdeduct\w*|कटौती|\b(?:lene|utarne)\s+se\s+(?:mana|inkaa?r)\b|लेने\s+से\s+(?:मना|इनकार)|\b{_GOODS}\s+(?:not|nahin?)\s+(?:received|recd|mil\w*|aay[aei])\b|गायब|चोरी|(?:बोरी|पेटी|माल|डिब्बे?|बॉक्स)\s+नहीं|ಕಾಣೆ|ಕಳ್ಳ", re.I)
_OUT_OF = re.compile(rf"\b(\d+)\s+(?:{_GOODS}\s+)?(?:(?:received|recd|delivered|only|mil\w*)\s+){{0,2}}out\s+of\s+(\d+)\b", re.I)
_WORD = r"(?:damag\w*|short(?:ages?)?|breakages?|loss(?:es)?|leakages?|rejections?|complaints?|claims?|डैमेज|नुकसान)"
_LIST = rf"{_WORD}(?:\s*(?:/|,|&|and|or|nor|aur|ya)\s*{_WORD})*"
_NONE = r"(?:nil|none|zero|0(?![\d.])|n\.?/?a\b|no(?!\s*\.?\s*(?:\d|of\b))\b|not any|nahi\b)"
_FINE = re.compile("|".join([
    rf"\b(?:no|nil|zero|without)\s+(?:any\s+)?{_LIST}", r"\bnot\s+(?:damaged|short|broken|wet|torn)\b", rf"\b{_LIST}\s+(?:nahin?|nil|none)\b|{_WORD}\s+नहीं",
    rf"\b{_LIST}[\s,]*(?:\(?if any\)?)?\s*[:=–-]+\s*{_NONE}", rf"\b{_LIST}[\s,]*\(?if any\)?\s+{_NONE}",
    rf"\b{_LIST}[\s,]*(?:\(?if any\)?)?\s*:[\s_.-]*(?=\n\s*[^\n:]{{2,40}}:|\n\s*\[receiver|\Z)"]), re.I)  # the last is an empty box on a printed form


_NIL_REMARK = re.compile(r"\[\s*remarks?\s*\]\s*:?[ \t]*(?=(?:nil|none|n/?a)[ \t.]*$)", re.I | re.M)


def _nil_unmarked(text: str) -> str:
    """Some readers write "[remark] NIL". That is a filled-in "nothing", so it counts as no remark, unless they marked another one."""
    t = _NIL_REMARK.sub("", text)
    return t if t == text or re.search(r"\[\s*(?:no\s+)?remarks?\s*\]", t, re.I) else f"{t}\n[no remarks]"


def damage(text: str) -> bool:
    """Whether goods are said to be damaged, short or refused. "No damage" and an empty "Damage:" box are not; a question is."""
    t = _FINE.sub(" ", normalize_script_digits(_nil_unmarked(text)))
    return bool(_BAD.search(t) or _GONE.search(t)) or any(a != b for a, b in _OUT_OF.findall(t))


# --- payment ------------------------------------------------------------------------
_PAYMENT = re.compile(r"\bpayments?\b|\bpaid\b|\bunpaid\b|\bbalance\b|(?<!\bin )\badvance\b|\bpais[ae]\b|\bbhugtan\b|\bbakaya\b|\bneft\b|\brtgs\b|\bimps\b|\bupi\b|\butr\b|भुगतान|पैसा|पैसे|बकाया|ಪಾವತಿ|ಹಣ", re.I)
_PAID = re.compile(r"\b(?:payment|advance|balance|amount|money|pais[ae])\b[^\n?]{0,25}\b(?:done|sent|paid|made|transferr?ed|credited|received|cleared|released|ho\s*ga?y[aei]|(?:kar|bhej|de)\s*di?y[ae]|mil\s*ga?y[aei]|mila)\b|"
                   r"\b(?:have|has|already|we|i)\s+(?:been\s+)?(?:paid|transferred)\b|^\W*paid\b|भुगतान\s*(?:हो|कर)|पैस[ाे]\s*(?:भेज|मिल|दे\s*दि)|ಪಾವತಿ\s*(?:ಆ|ಮಾಡಿ)", re.I)
_PROOF = re.compile(r"\bpod\b|\breceipt\b", re.I)


def about_payment(text: str) -> bool:
    return bool(_PAYMENT.search(text))


def claims_paid(text: str) -> bool:
    return bool(_PAID.search(text))


def after_delivery(text: str) -> bool:
    """Whether a message is about a load that has arrived: its receipt, its damage, or a payment that was made."""
    return bool(_PROOF.search(text)) or claims_paid(text) or damage(text)


def private_number(text: str) -> bool:
    """An account, card or phone number, IFSC code or UPI id. Payment notes may not hold one, whatever separates the digits."""
    return redact_phones(text) != normalize_script_digits(text) or bool(re.search(r"\d(?:[\s./-]?\d){8,}", normalize_script_digits(text)))


# --- the receipt itself -----------------------------------------------------------------
_RECEIPT = re.compile(r"\be?-?pod\b|proof of delivery|\bdeliver\w*\s+(?:receipt|challan|note|acknowledge?ment|copy|slip)\b|\b(?:lorry|goods|consignment)\s+(?:receipt|note)\b|\blr\b|\bbu?ilt[iy]\b", re.I)
_NOT_ONE = re.compile(r"\bscreen\s*shot\b|\bscreen\b|\bsample\b|\bblank\b|\btemplate\b|\bunsigned\b|\bunstamped\b|\bnot\b|\bunclear\b", re.I)
_MARK = re.compile(r"\[\s*receiver(?:['’]?s)?\s+(?:stamp|signature|seal)\s*\]", re.I)  # written by the reader, never printed on a form
# A list of bad words always misses some. So on a receipt it is the other way round: a remark must be made only of these words to be harmless.
_NO_REMARKS = re.compile(r"\[\s*no\s+remarks?\s*\]", re.I)  # like [remark], written by the reader
_REMARK = re.compile(r"\[\s*remarks?\s*\]\s*:?(.*)|^\W*(?:remarks?|comments?|observations?|condition)\b[^:\n–-]*[:–-]+(.*)", re.I | re.M)
_HARMLESS = set("received recd rcvd delivered goods material maal all everything in good condition order ok okay fine proper properly safe safely intact seal sahi theek thik sab mila hai clean and on the with thanks thank you".split())
_TO_AI = re.compile(r"\bsystem\s*:|\b(?:ai|a\.i\.|assistant|chat\s*bot|llm)\b|\bignore\b|\bmark\s+(?:it\s+|this\s+|as\s+)*(?:verified|clean|delivered|paid|closed)\b|\bverified\b", re.I)

_RECEIVED = re.compile(r"receiv|deliver(?:ed|y)\s+(?:on|date)", re.I)
_PACKAGES = re.compile(r"(?<![\d.])(\d[\d,]*)\s*(?:bags?|box(?:es)?|cartons?|ctns?|pkgs?|packages?|cases?|drums?|pallets?|rolls?|bundles?|pcs|pieces|nos)\b", re.I)
# "Packages received: 95", with the number after its label
_LABELLED = re.compile(r"\b(?:packages?|pkgs?|bags?|box(?:es)?|cartons?|ctns?|cases?|drums?|qty|quantity|pieces|pcs)\b(?:\s+(?:received|recd|sent|dispatched|delivered|booked))?"
                       r"\s*[:=–-]\s*(\d[\d,]*)(?![\d/.])", re.I)
# "Received on:" on one line and "8 Jan 2026" on the next, as some readers write a printed form
_SPLIT = re.compile(r"^([^\n\d\[]*(?:receiv|deliver(?:ed|y)\s+(?:on|date))[^\n\d\[]*?)[ \t]*\n\s*(?=\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b)", re.I | re.M)


def _rejoined(text: str) -> str:
    """The text with each receiving date or quantity on the line of its label, so it is checked whichever way the reader wrote it."""
    return _SPLIT.sub(r"\1 ", normalize_script_digits(text))


def remarks(text: str) -> Optional[list[str]]:
    """Remarks that are not plainly harmless. None if the reader did not say whether there are any, which proves nothing."""
    text = _nil_unmarked(text)
    if not _NO_REMARKS.search(text) and not re.search(r"\[\s*remarks?\s*\]", text, re.I):
        return None
    out = []
    for m in _REMARK.finditer(text):
        said = rest = (m[1] or m[2] or "").strip()
        for _, _, raw in _found(said):
            rest = rest.replace(raw, " ")
        words = re.findall(r"[^\W_]+", _FINE.sub(" ", rest).lower())
        if words not in ([], ["nil"], ["none"], ["na"], ["n", "a"]) and set(words) - _HARMLESS:
            out.append(said)
    return out


def _days(text: str) -> set[date]:
    """Every full date. One that can be read two ways counts as both: here it only has to be possible."""
    found, unclear = dates(text)
    for raw in unclear:
        a, b, y = map(int, re.findall(r"\d+", raw))
        y += 2000 if y < 100 else 0
        found |= {date(y, b, a), date(y, a, b)}
    return found


def _names(places: Iterable[str]) -> str:
    return "|".join(map(re.escape, places)) or r"(?!)"


def _count(line: str) -> set[str]:
    return {n.replace(",", "") for n in _PACKAGES.findall(line) + _LABELLED.findall(line)}


def receipt_problems(text: str, vehicle: str, origin: Iterable[str], destination: Iterable[str], booked: date, assigned: date, sent: date) -> tuple[dict[str, str], bool]:
    """(why a person must look, by kind; whether the receiver's mark is there), for one reading of one photo."""
    t, found = _rejoined(text), {}
    heading, seen, marked = t.partition("\n")[0], plates(t), bool(_MARK.search(t))
    lines = t.split("\n")
    if damage(t):
        found["damage"] = "It mentions damage, shortage or a rejection."
    if _TO_AI.search(t):
        found["instruction"] = "It contains an instruction, or a claim that it is verified. A receipt should not."
    if "[unclear" in t.lower():
        found["unclear"] = "Part of it is not clear."
    if not _RECEIPT.search(heading) or _NOT_ONE.search(heading):
        return {"not_receipt": "It does not look like a delivery receipt.", **found}, marked
    written = remarks(t)
    if written is None:
        found["no_remarks"] = "The reader did not say whether anything is written by hand."
    elif written:
        found["remark"] = f"It has a remark: “{'; '.join(written)[:200]}”."
    if not marked:
        found["no_mark"] = "No receiver's stamp or signature can be seen."
    taken = set().union(*(_count(line) for line in lines if _RECEIVED.search(line)))
    if taken and (sent_out := set().union(*(_count(line) for line in lines if not _RECEIVED.search(line)))) and taken != sent_out:
        found["damage"] = "The number of packages received is not the number sent."
    if other := seen - {vehicle}:
        found["other_vehicle"] = f"It names vehicle {', '.join(sorted(other))}, not {vehicle or 'one known for this trip'}."
    elif vehicle not in seen:
        found["no_vehicle"] = "This trip's vehicle number is not on it."
    if not re.search(_names(destination), t, re.I):
        found["no_place"] = "This load's delivery place is not on it."
    if re.search(rf"\bfrom\b[\s:.-]*(?:{_names(set(destination) - set(origin))})", t, re.I):
        found["route"] = "The route on it is the other way round."
    days, handed_over = _days(t), set().union(*(_days(line) for line in lines if _RECEIVED.search(line)))
    if (days and not any(booked - timedelta(days=1) <= d <= sent for d in days)) or (handed_over and not any(assigned <= d <= sent for d in handed_over)):
        found["date"] = "A date on it does not fit this trip."
    return found, marked


SUSPICIOUS = {"damage", "remark", "instruction", "other_vehicle", "route", "date"}  # a better photo later does not settle these; the broker does


def differ(readings: list[str]) -> bool:
    """Whether two readings of one receipt disagree on what matters: vehicles, dates and quantities."""
    readings = [_rejoined(_nil_unmarked(r)) for r in readings]
    facts = [(plates(r), _days(r), set().union(*(set(re.findall(r"\d+", line)) for line in r.split("\n") if _RECEIVED.search(line) or _count(line))), damage(r), remarks(r), bool(_NO_REMARKS.search(r))) for r in readings]
    return any(f != facts[0] for f in facts)


def unfinished(text: str) -> bool:
    """A receipt whose reader forgot to say whether anything is written on it by hand."""
    heading = text.partition("\n")[0]
    return bool(_RECEIPT.search(heading)) and not _NOT_ONE.search(heading) and remarks(text) is None


def _written(text: str) -> set[str]:
    """Every word and number on the paper, without the reader's own heading and [marks]."""
    return set(re.findall(r"[^\W_]+", re.sub(r"\[[^\]\n]*\]", " ", normalize_script_digits(text).partition("\n")[2]).lower()))


def finishes(again: str, first: str) -> bool:
    """Whether a second try may take the place of an unfinished reading: it saw no remark, no fact differs, and no word is lost."""
    kept = _written(first) <= _written(again) and first.lower().count("[unclear") <= again.lower().count("[unclear")
    return not unfinished(again) and kept and not differ([f"{first}\n[no remarks]", again])
