"""What a message really says about a trip: vehicle numbers, phone numbers, paper dates and progress.

The model only points at a message. This code decides whether the value is written there, so a date, a stage or a number cannot be
made up. When a message can be read two ways, nothing is read and the person is asked.
"""
import re
from datetime import date, datetime, time, timedelta
from typing import Optional

from ..domain.papers import BH_PLATE, PLATE, VEHICLE_PAPERS, plate_key
from .lexicon import normalize_script_digits


def plates(text: str) -> set[str]:
    """Registration numbers in the text, each in its one spelling."""
    t = normalize_script_digits(text)
    return {plate_key(m[0]) for rx in (PLATE, BH_PLATE) for m in rx.finditer(t)}


# --- dates ------------------------------------------------------------------
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])"
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_TH, _GAP = r"(?:st|nd|rd|th)?", r"[\s.,/'’-]*"
_YEAR = r"(20\d{2}|[2-4]\d)(?!\d)(?!:\d|\s*(?:am|pm|baje|t|tons?|tonnes?|mt)\b)"
_FULL = re.compile("|".join([
    rf"(?<!\d)(?P<d1>\d{{1,2}}){_TH}{_GAP}(?P<m1>{_MONTH}){_GAP}(?P<y1>{_YEAR})",
    rf"\b(?P<m2>{_MONTH}){_GAP}(?P<d2>\d{{1,2}}){_TH}[\s.,/-]+(?P<y2>20\d{{2}})(?!\d)",
    r"(?<![\d/.-])(?P<y3>20\d{2})[-/.](?P<n3>\d{1,2})[-/.](?P<d3>\d{1,2})(?![\d])",
    r"(?<![\d/.-])(?P<a>\d{1,2})[-/.](?P<b>\d{1,2})[-/.](?P<y4>20\d{2}|[2-4]\d)(?!\d|[-/.]\d)"]), re.I)
_NO_YEAR = re.compile(rf"(?<!\d)(?P<d1>\d{{1,2}}){_TH}\s*(?:of\s+)?(?P<m1>{_MONTH})|\b(?P<m2>{_MONTH})\s*(?P<d2>\d{{1,2}}){_TH}(?![\d:])", re.I)
_CLOCK = re.compile(r"(?<![\d:.])(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)\b|(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", re.I)


def _date(y, m, d) -> Optional[date]:
    try:
        return date(int(y) + (2000 if int(y) < 100 else 0), _MONTHS.index(m[:3].lower()) + 1 if str(m)[0].isalpha() else int(m), int(d))
    except ValueError:
        return None


def _found(text: str) -> list[tuple[int, Optional[date], str]]:
    """(place in the text, date, as written). The date is None when day and month could be swapped, as in 05/06/2027."""
    out = []
    for m in _FULL.finditer(text):
        g = m.groupdict()
        if g["a"]:
            readings = {r for r in (_date(g["y4"], g["b"], g["a"]), _date(g["y4"], g["a"], g["b"])) if r}
            if readings:
                out.append((m.start(), readings.pop() if len(readings) == 1 else None, m[0]))
        elif read := _date(g["y1"] or g["y2"] or g["y3"], g["m1"] or g["m2"] or g["n3"], g["d1"] or g["d2"] or g["d3"]):
            out.append((m.start(), read, m[0]))
    return out


def dates(text: str) -> tuple[set[date], list[str]]:
    """Every full date, and those that can be read two ways."""
    found = _found(normalize_script_digits(text))
    return {d for _, d, _ in found if d}, [raw for _, d, raw in found if not d]


def days_near(text: str, near: datetime) -> set[date]:
    """Days within the next two months of `near`. One without a year is the next such day; a day already past is not used."""
    t = normalize_script_digits(text)
    found = {d for _, d, _ in _found(t) if d}
    for m in _NO_YEAR.finditer(_FULL.sub(" ", t)):
        found |= {d for y in (near.year, near.year + 1) if (d := _date(y, m["m1"] or m["m2"], m["d1"] or m["d2"]))}
    return {d for d in found if -2 <= (d - near.date()).days <= 60}


def pickup_moment(text: Optional[str], near: datetime) -> Optional[tuple[date, Optional[time]]]:
    """The loading day, and the latest time given. None unless the text names exactly one day; "tomorrow" is not a day."""
    t = normalize_script_digits(text or "")
    days = days_near(t, near)
    if len(days) != 1:
        return None
    clock = []
    for m in _CLOCK.finditer(t):
        hour, minute = (int(m[1]), int(m[2] or 0)) if m[1] else (int(m[4]), int(m[5]))
        if m[1]:
            if not 1 <= hour <= 12 or minute > 59:
                continue
            hour = hour % 12 + (12 if m[3].lower() == "pm" else 0)
        clock.append(time(hour, minute))
    return days.pop(), max(clock, default=None)


# --- which paper a date is about ----------------------------------------------
_LABELS = re.compile("|".join([
    r"(?P<fitness>\bfitness\b|\bfc\b|\brc\b(?!\s*(?:book\s*)?(?:no|num))|\bregistration\b(?!\s*(?:no|num|mark))|फिटनेस|ಫಿಟ್ನೆಸ್)", r"(?P<insurance>\binsur[ae]nce\b|\bpolicy\b(?!\s*(?:no|num))|बीमा|ವಿಮೆ)",
    r"(?P<permit>\bpermit\b|परमिट|ಪರ್ಮಿಟ್)", r"(?P<puc>\bpuc{1,2}\b|\bpollution\b|\bemission\b|प्रदूषण)", r"(?P<licence>\blicen[cs]e\b|\bdl\b(?!\s*\d)|लाइसेंस|ಲೈಸೆನ್ಸ್)",
    r"(?P<all>\b(?:all|sab|sabhi|saare|sare)\s+(?:\w+\s+)?(?:papers?|documents?|docs|kagaz\w*)\b)"]), re.I)
_JOINED = re.compile(r"[\s,&/+.:;|()-]*(?:(?:and|aur|or|both)\b[\s,&/+.:;|()-]*)*", re.I)


def _named(m) -> set[str]:
    return set(VEHICLE_PAPERS) if m.lastgroup == "all" else {m.lastgroup}


def papers_named(text: str) -> set[str]:
    return set().union(*(_named(m) for m in _LABELS.finditer(text)))


def paper_dates(text: str, photo: bool = False) -> dict[str, set[date]]:
    """The dates written for each paper the text names. The first line of a photo's text says what the photo is."""
    t = normalize_script_digits(text)
    if photo and len(heading := papers_named(t.partition("\n")[0])) == 1:
        return {heading.pop(): dates(t)[0]}
    found: dict[str, set[date]] = {p: set() for p in papers_named(t)}
    carried: set[str] = set()
    for line in t.split("\n"):
        marks = sorted([(m.start(), m.end(), _named(m)) for m in _LABELS.finditer(line)] + [(at, at + len(raw), d) for at, d, raw in _found(line)], key=lambda x: x[0])
        groups: list[tuple[int, set[str]]] = []  # neighbouring names count as one group: "fitness, permit and PUC till ..."
        end = None
        for start, stop, what in marks:
            if isinstance(what, set):
                if end is not None and _JOINED.fullmatch(line[end:start]):
                    groups[-1][1].update(what)
                else:
                    groups.append((start, set(what)))
                end = stop
            else:
                end = None
        date_first = bool(marks) and not isinstance(marks[0][2], set)
        for start, _, d in marks:
            if isinstance(d, set) or d is None:
                continue
            before = next((g for at, g in reversed(groups) if at < start), None)
            after = next((g for at, g in groups if at > start), None)
            for paper in (after or before if date_first else before) or carried:
                found[paper].add(d)
        if groups:
            carried = groups[-1][1]
    return found


# --- progress of the trip -------------------------------------------------------
_GONE = r"ho\s*(?:ga?y[aei]|chuk[aei])"
_OVER = rf"(?:is\s+|has\s+been\s+)?(?:completed?|done|finish(?:ed)?|over|{_GONE}|(?:completed?|done)\s+{_GONE})"
_NEWS = {
    "loaded": re.compile(rf"\bloaded\b|\bload(?:ing)?\s+{_OVER}\b|(?<!अन)लोड(?:िंग)?\s*हो\s*(?:गय|गई|चुक)|ಲೋಡ್\s*ಆ(?:ಯ್ತು|ಗಿದೆ)", re.I),
    "on_the_way": re.compile(r"\bon the way\b|\bin transit\b|\bdeparted\b|\b(?:has|have|just|already|truck|gaadi|gadi|vehicle|lorry|driver)\s+(?:has\s+|just\s+|already\s+)?left\b|\bleft\s+(?:from|for|now)\b|"
                             r"\bnikal\s*(?:ga?y[aei]|chuk[aei]|pad[aei])\b|\bnikl[aei]\b|\brast[ea]\s+(?:me|mein|pe)\b|निकल\s*(?:गय|गई|चुक|पड़)|रास्ते\s*में|ಹೊರಟ", re.I),
    "delivered": re.compile(rf"\bdelivered\b|\bunloaded\b|\b(?:delivery|unload(?:ing)?)\s+{_OVER}\b|\bkhali\s+{_GONE}\b|डिलीवरी\s*हो\s*(?:गय|गई|चुक)|अनलोड\s*हो\s*(?:गय|गई|चुक)|खाली\s*हो\s*(?:गय|गई|चुक)", re.I),
}
_NOT_YET = re.compile(r"\bnot\b|n[’']?t\b|\bnever\b|\bnah?in?\b|नहीं|ಇಲ್ಲ|\bwill\b|\bwould\b|\bshall\b|\bshould\b|\bgoing to\b|\bto be\b|\btomorrow\b|\bby\s+(?:\d|tonight|evening|morning|noon)|\bafter\b|\bbefore\b|\buntil\b|"
                      r"\bonce\b|\bif\b|\bwhen\b|\bkab\b|\bjab\b|\bagar\b|\bbaad\b|\bpehle\b|\bho(?:ga|gi|ne|nge)\b|\bexpected\b|\bsoon\b|\babout to\b|\balmost\b|\bhalf\b|\bpartly\b", re.I)
_NOT_NEWS = re.compile(r"\?|\byet\b|\bkya\b|\b(?:mark|update|change|set|write|say|tell|send|confirm|please|ignore)\b|\b(?:earlier|previous|pichl\w+|other|another|dusr\w+)\b", re.I)
_CLAUSE = re.compile(r"[,;.!\n।]|\b(?:but|and|aur|lekin)\b", re.I)
_YES = re.compile(rf"\W*(?:yes|yeah|ya|haa?n|ha|ji|done|kar diya|{_GONE}|हाँ|हां|जी|हो गया|हो गई|ಹೌದು)(?:\s+(?:ji|sir|bhai|haa?n|done|{_GONE}|जी|हो गया|हो गई))*\W*", re.I)
_ASKED = {"loaded": re.compile(r"\bload(?:ed|ing)\b", re.I), "on_the_way": re.compile(r"\bleft\b|\bon the way\b|\bstarted\b|\bnik(?:al|l)\w*", re.I), "delivered": re.compile(r"\bdeliver|\bunload|\bkhali\b", re.I)}


def reports(text: str, stage: str, asked: str = "") -> bool:
    """Whether the text says this has happened. A plan, a question, a refusal or an order is not news.

    A bare "yes" counts only when `asked`, our message just before it, was a question about this stage and no other."""
    if any(_NEWS[stage].search(c) and not _NOT_YET.search(c) and not _NOT_NEWS.search(c) for c in _CLAUSE.split(text)):
        return True
    topics = [s for s, rx in _ASKED.items() if rx.search(asked)]
    return "?" in asked and topics == [stage] and not _NOT_YET.search(asked) and bool(_YES.fullmatch(text.strip()))
