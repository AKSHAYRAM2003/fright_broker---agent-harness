"""Tools for a booked trip: vehicle, driver and papers, the assignment, and progress. No driver goes out on expired papers, whoever asks."""
import json
import re
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from pydantic import Field

from ..domain.papers import NEEDED, PAPERS, VEHICLE_PAPERS, day, plate_key
from ..domain.schemas import LoadStatus
from ..domain.stages import IN_PROGRESS, TRIP, move
from ..memory import trips
from ..policy.approvals import ApprovalError
from ..policy.limits import IST
from ..sensors.documents import dates, days_near, paper_dates, plates, reports
from ..sensors.leaks import outbound_problems
from ..sensors.numbers import mobiles
from .freight import NoArgs, basis, heard_by_ai, inbound, need_stage, route, send_messages
from .registry import Args, Context, Proposal, Tool, ToolError

STAGES = {"loaded": LoadStatus.LOADING_COMPLETED, "on_the_way": LoadStatus.IN_TRANSIT, "delivered": LoadStatus.DELIVERED}
SAY = {"loaded": "loaded", "on_the_way": "on the way", "delivered": "delivered"}
NAME = re.compile(r"[^\W\d_](?:[^\d_,;:!?/\\@#<>{}\[\]()]{0,38})[^\s\d_]", re.S)
SOON_DAYS = 7
_RENEW = re.compile(r"\bexpired\b|\bexpire\s+ho\s*ga?y|\blapsed\b|\bkhatam\b|\brenew", re.I)
_LATER = re.compile(r"\bwill\b|\bapplied\b|\bapply\b|\bprocess\b|\bpending\b|\bho\s*(?:jayeg|jaeg|jaayeg|g)[ai]\b|\bkar(?:wa|a)?(?:enge|unga|yenge)\b|\bsoon\b", re.I)


# --- shared with the dashboard ------------------------------------------------
def checked_name(name: str) -> str:
    """A person's name only: it is sent to the shipper, so it cannot carry anything else."""
    name = " ".join(name.split())
    if not NAME.fullmatch(name) or outbound_problems(name):
        raise ValueError("Give only the driver's name, without numbers.")
    return name


def advance(store, load_id: str, stage: str, **how):
    """Moves the trip forward to a stage, one allowed step at a time."""
    now, to = TRIP.index(store.load(load_id)["status"]), TRIP.index(STAGES[stage].value)
    store.event(load_id, "trip_reported", stage=stage, **how)
    store.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind IN ('trip_silent','trip_late') AND status='open'", (load_id,))  # the news has come
    for step in TRIP[now + 1:to + 1]:
        move(store, load_id, LoadStatus(step))


# --- checks on one message -------------------------------------------------------
def from_carrier(ctx: Context, message_id: str) -> tuple[dict, dict]:
    m, trip = inbound(ctx, message_id, "transporter"), ctx.store.trip(ctx.load_id)
    if m["contact_id"] != trip["transporter_id"]:
        raise ToolError(f"{message_id} is not from {trip['transporter_id']}, who carries this load.")
    if (ctx.store.media(message_id) or {}).get("status") == "waiting":
        raise ToolError(f"{message_id} has not been read yet. Wait for it.")
    return m, trip


def other_vehicle(ctx: Context, texts: list[str]) -> set[str]:
    """Registration numbers in the message, when none of them is the trip's vehicle."""
    known, seen = trips.values(ctx.store, ctx.load_id).get("vehicle_number"), set().union(*map(plates, texts))
    return seen if known and seen and plate_key(known) not in seen else set()


def last_question(ctx: Context, m: dict) -> str:
    """Our newest message to them before this one, to understand a short answer."""
    asked = ctx.store.row("SELECT text FROM messages WHERE load_id=? AND contact_id=? AND direction='out' AND status NOT IN ('queued','waiting','cancelled','failed') AND seq<? "
                          "AND released_by IS NOT ? ORDER BY seq DESC", ctx.load_id, m["contact_id"], m["seq"], m["id"])  # one they had not seen is not what they answered
    return asked["text"] if asked else ""


def check_plate(ctx, m, texts, value: str) -> str:
    if not plate_key(value):
        raise ToolError("That is not an Indian registration number such as KA01AB1234 or 22BH1234A. Ask for the full number.")
    if not all(plate_key(value) in plates(t) for t in texts):
        raise ToolError(f"{value} is not clearly written in {m['id']}. Ask them to type it.")
    return plate_key(value)


def check_name(ctx, m, texts, value: str) -> str:
    try:
        value = checked_name(value)
    except ValueError as e:
        raise ToolError(str(e))
    if not all(re.search(rf"(?<!\w){re.escape(value)}(?!\w)", " ".join(t.split()), re.I) for t in texts):
        raise ToolError(f"That name is not written like this in {m['id']}. Copy it exactly as they wrote it.")
    return value


def find_phone(ctx, m, texts) -> str:
    """The app reads the number itself; the model never sees it. With more than one, only a person can say which is the driver's."""
    found = [n for n in mobiles(texts[0]) if all(n in mobiles(t) for t in texts)]
    others = {c["phone"] for c in ctx.store.rows("SELECT phone FROM contacts")}
    new = [n for n in found if n not in others]
    if not found:
        raise ToolError(f"There is no clear mobile number in {m['id']}. Ask them to type the driver's number.")
    if not new:
        raise ToolError(f"The only number in {m['id']} belongs to someone already in the contact list, such as the transporter. Ask for the driver's own number.")
    if len(new) > 1:
        raise ToolError(f"{m['id']} has more than one phone number, so none was saved. Ask them to send only the driver's number. The broker can also choose it.")
    return new[0]


def check_paper(ctx, m, texts, photo: bool, paper: str, value: date) -> str:
    label = PAPERS[paper]
    for t in texts:
        if _RENEW.search(t) and _LATER.search(t):
            raise ToolError(f"{m['id']} says a paper still has to be renewed. A plan is not a valid paper. Ask for it once it is renewed.")
        found, unclear = dates(t)
        if value not in found:
            why = f"“{unclear[0]}” can be read as two different dates. Ask them to write the month as a word." if unclear else "Never work out a date; ask for the full date with day, month and year."
            raise ToolError(f"{day(value)} is not clearly written in {m['id']}. {why}")
        written = paper_dates(t, photo)
        if written and value not in written.get(paper, ()):
            raise ToolError(f"{m['id']} does not give {day(value)} as the date for {label}. Ask them for it.")
        if not written and set(paper_dates(last_question(ctx, m))) != {paper}:
            raise ToolError(f"{m['id']} does not say which paper {day(value)} is for. Ask them about {label} only.")
    if paper in VEHICLE_PAPERS and any(len(plates(t)) > 1 for t in texts):
        raise ToolError(f"{m['id']} names more than one vehicle. Ask for the papers of the one that is coming.")
    if paper in VEHICLE_PAPERS and (seen := other_vehicle(ctx, texts)):
        raise ToolError(f"{m['id']} is about vehicle {', '.join(seen)}, not the one on this trip. Save the new vehicle number first if the truck changed.")
    return value.isoformat()


def check_delivery(ctx, m, texts, value: date) -> str:
    near = datetime.fromisoformat(m["created_at"]).astimezone(IST)
    if value < near.date() or not all(value in days_near(t, near) for t in texts):
        raise ToolError(f"{day(value)} is not written as a coming day in {m['id']}. Ask for the expected delivery date.")
    return value.isoformat()


# --- tools ------------------------------------------------------------------------
class TripDetails(Args):
    message_id: str = Field(description="The booked transporter's message these come from")
    vehicle_number: Optional[str] = Field(None, max_length=20)
    driver_name: Optional[str] = Field(None, max_length=40, description="Exactly as they wrote it")
    driver_phone: bool = Field(False, description="True if the message gives the driver's phone. The app takes the number; you never see it")
    fitness: Optional[date] = Field(None, description="Expiry date of the RC or fitness")
    insurance: Optional[date] = Field(None, description="Expiry date")
    permit: Optional[date] = Field(None, description="Expiry date")
    puc: Optional[date] = Field(None, description="Expiry date")
    licence: Optional[date] = Field(None, description="Expiry date of the driving licence")
    expected_delivery: Optional[date] = Field(None, description="Only if they name the day")


def record_trip_details(ctx: Context, a: TripDetails):
    need_stage(ctx, IN_PROGRESS, "save trip details")
    m, trip = from_carrier(ctx, a.message_id)
    given = {k: v for k, v in a.model_dump(exclude={"message_id"}, exclude_none=True).items() if v is not False}
    if not given:
        raise ToolError("Give at least one detail.")
    if ctx.load["status"] != LoadStatus.BOOKED.value and given.keys() - {"expected_delivery"}:
        ctx.store.alert(ctx.load_id, "trip", f"{ctx.store.contact(trip['transporter_id'])['business_name']} sent new vehicle, driver or paper details ({m['id']}) after the driver was assigned. Change them on the load if they are right.")
        raise ToolError("A driver is already assigned, so only the broker can change these. The broker has been told.")
    versions = trips.said(ctx.store, m)
    texts, photo = [t for t, _ in versions], versions[0][1]
    old, saved, refused = trips.facts(ctx.store, ctx.load_id), {}, {}
    for field, value in given.items():  # the vehicle comes first, because its papers are checked against it
        try:
            if field in old and m["seq"] < old[field]["seq"] + bool(old[field]["entered_by"]):  # a hand entry also beats the newest message of its time
                raise ToolError("Something newer is already saved." if old[field]["message_id"] else f"{old[field]['entered_by']} entered this after that message.")
            saved[field] = (check_plate(ctx, m, texts, value) if field == "vehicle_number" else check_name(ctx, m, texts, value) if field == "driver_name" else
                            find_phone(ctx, m, texts) if field == "driver_phone" else check_delivery(ctx, m, texts, value) if field == "expected_delivery" else
                            check_paper(ctx, m, texts, photo, field, value))
            if field == "vehicle_number":
                trips.save(ctx.store, ctx.load_id, {field: saved[field]}, m)
        except ToolError as e:
            refused[field] = str(e)
    if not saved:
        raise ToolError(" ".join(f"{k}: {v}" for k, v in refused.items()))
    if rest := {k: v for k, v in saved.items() if k != "vehicle_number"}:
        trips.save(ctx.store, ctx.load_id, rest, m)
    problems = trips.paper_problems(ctx.store, ctx.load)
    if problems and ctx.load["status"] != LoadStatus.BOOKED.value:
        ctx.store.alert(ctx.load_id, "papers", "The expected delivery moved. " + " ".join(problems))
    return {"saved": list(saved), **({"not_saved": refused} if refused else {}), **({"problems": problems} if problems else {}),
            **({"still_needed": trips.still_needed(ctx.store, ctx.load)} if ctx.load["status"] == LoadStatus.BOOKED.value else {})}


def newer_word(ctx: Context, trip: dict, known: dict):
    """A later message that gives another vehicle or another date must be dealt with before anyone is assigned."""
    for m in ctx.store.rows("SELECT * FROM messages WHERE load_id=? AND contact_id=? AND direction='in' AND seq>? ORDER BY seq", ctx.load_id, trip["transporter_id"], min(f["seq"] for f in known.values())):
        for text, photo in trips.said(ctx.store, m):
            seen, written = plates(text), paper_dates(text, photo)
            if m["seq"] > known["vehicle_number"]["seq"] and seen and plate_key(known["vehicle_number"]["value"]) not in seen:
                raise ToolError(f"{m['id']} gives another vehicle number. Save it, or ask which one is coming.")
            for paper, found in written.items():
                if m["seq"] > known[paper]["seq"] and found and date.fromisoformat(known[paper]["value"]) not in found:
                    raise ToolError(f"{m['id']} gives another date for {PAPERS[paper]}. Save it, or ask which one is right.")


def propose_assignment(ctx: Context, a: NoArgs) -> Proposal:
    need_stage(ctx, {LoadStatus.BOOKED.value}, "assign a driver")
    store, load, trip = ctx.store, ctx.load, ctx.store.trip(ctx.load_id)
    newest = basis(ctx, trip["transporter_id"], load["shipper_id"])
    if needed := trips.still_needed(store, load):
        raise ToolError(f"Still needed: {', '.join(NEEDED[f] for f in needed)}. Ask the transporter.")
    if problems := trips.paper_problems(store, load):
        raise ToolError("This vehicle or driver cannot be assigned, and nobody can approve it. " + " ".join(problems) + " Ask for renewed papers, or another vehicle or driver.")
    known, values = trips.facts(store, ctx.load_id), trips.values(store, ctx.load_id)
    for paper in VEHICLE_PAPERS:
        source = known[paper]["message_id"] and store.message(known[paper]["message_id"])
        if source and (seen := other_vehicle(ctx, [t for t, _ in trips.said(store, source)])):
            raise ToolError(f"{PAPERS[paper]} came from {source['id']}, which is about {', '.join(sorted(seen))}. Ask for the paper of {values['vehicle_number']}.")
    newer_word(ctx, trip, known)
    t, today = store.contact(trip["transporter_id"]), store.clock().astimezone(IST).date()
    needed_until = max(today, trips.last_day(store, load) or today)
    read_by_ai = [NEEDED[f] for f in NEEDED if known[f]["message_id"] and heard_by_ai(ctx, known[f]["message_id"])]
    warnings = [f"Read by AI from a photo or voice note: {', '.join(read_by_ai)}. Look at the original before approving."] if read_by_ai else []
    for who in dict.fromkeys(known[f]["entered_by"] for f in NEEDED if known[f]["entered_by"]):
        warnings.append(f"Entered by {who}: {', '.join(NEEDED[f] for f in NEEDED if known[f]['entered_by'] == who)}.")
    for paper in PAPERS:
        source = known[paper]["message_id"] and store.message(known[paper]["message_id"])
        if source and any(len(paper_dates(text, photo).get(paper, ())) > 1 for text, photo in trips.said(store, source)):
            warnings.append(f"{source['id']} gives more than one date for {PAPERS[paper]}. Check that {day(values[paper])} is the expiry date.")
        if source and _RENEW.search(source["text"]):
            warnings.append(f"{source['id']} mentions an expired or renewed paper. Read it before approving.")
        if "expected_delivery" not in values and (values[paper] - needed_until).days < SOON_DAYS:
            warnings.append(f"{PAPERS[paper]} expires on {day(values[paper])}, and the delivery day is not known.")
    if len({values[p] for p in VEHICLE_PAPERS}) == 1:
        warnings.append("All vehicle papers have the same expiry date. That is unusual.")
    warnings.append("Dates are as the transporter gave them. They were not checked with the government's records.")
    pick = lambda f: {"value": known[f]["value"], "message_id": known[f]["message_id"], "by": known[f]["entered_by"]}
    text = (f"Namaste, vehicle details for your load {route(load)}: vehicle {values['vehicle_number']}, driver {values['driver_name']}, phone {values['driver_phone']}. "
            f"Loading: {load['pickup'] or 'to be confirmed'}.")
    return Proposal({
        "transporter_id": t["id"], "transporter": t["business_name"], **{f: values[f] for f in ("vehicle_number", "driver_name", "driver_phone")},
        "details": {f: pick(f) for f in known if f in NEEDED}, "papers": {p: values[p].isoformat() for p in PAPERS},
        "expected_delivery": known.get("expected_delivery", {}).get("value"), "load": {k: load[k] for k in ("origin", "destination", "weight_tonnes", "vehicle", "pickup")},
        "sources": sorted({r["message_id"] for r in known.values() if r["message_id"]}, key=lambda i: store.message(i)["seq"]),
        "messages": [{"to": load["shipper_id"], "text": text}], "newest_messages": newest}, list(dict.fromkeys(warnings)))


def do_assignment(ctx: Context, card: dict):
    """The papers are checked once more here, inside the same transaction as the assignment."""
    try:
        now = json.loads(json.dumps(propose_assignment(ctx, NoArgs()).facts))
    except ToolError as e:
        raise ApprovalError(str(e))
    if now != card["facts"]:
        raise ApprovalError("The details changed after this card was made. Nothing was assigned.")
    move(ctx.store, ctx.load_id, LoadStatus.DRIVER_ASSIGNED)
    send_messages(ctx, card)


class TripStage(Args):
    message_id: str = Field(description="The booked transporter's message that says so")
    stage: Literal["loaded", "on_the_way", "delivered"]


def record_trip_stage(ctx: Context, a: TripStage):
    need_stage(ctx, set(TRIP), "record progress")
    m, trip = from_carrier(ctx, a.message_id)
    texts, name = [t for t, _ in trips.said(ctx.store, m)], ctx.store.contact(trip["transporter_id"])["business_name"]
    now, to = TRIP.index(ctx.load["status"]), TRIP.index(STAGES[a.stage].value)
    if not all(reports(t, a.stage, last_question(ctx, m)) for t in texts):
        raise ToolError(f"{m['id']} does not clearly say it is already {SAY[a.stage]}. Ask one question: is it {SAY[a.stage]}?")
    if now == 0:
        ctx.store.alert(ctx.load_id, "trip", f"{name} says the load is {SAY[a.stage]} ({m['id']}), but no driver has been assigned.")
        raise ToolError("No driver has been assigned yet, so progress cannot be recorded. The broker has been told.")
    assigned = ctx.store.row("SELECT MAX(created_at) AS at FROM events WHERE load_id=? AND kind='stage_changed' AND json_extract(unseal(data),'$.to')=?", ctx.load_id, LoadStatus.DRIVER_ASSIGNED.value)["at"]
    if m["created_at"] < assigned:
        raise ToolError(f"{m['id']} was sent before the driver was assigned. Ask again.")
    if to <= now:
        raise ToolError(f"The trip is already {ctx.load['status']}. It never goes back.")
    if now == 1 and to > 2:
        raise ToolError("Loading has not been reported. “On the way” may mean on the way to the pickup. Ask whether the truck is loaded, or tell the broker.")
    if seen := other_vehicle(ctx, texts):
        ctx.store.alert(ctx.load_id, "trip", f"{name} wrote about vehicle {', '.join(sorted(seen))} ({m['id']}), which is not the one assigned.")
        raise ToolError("That message is about another vehicle. The broker has been told.")
    advance(ctx.store, ctx.load_id, a.stage, message_id=m["id"])
    return {"stage": a.stage, **({"next": "Unless they sent it already, ask them now for a clear photo of the signed and stamped delivery receipt (POD)."} if a.stage == "delivered" else {})}


TRIP_TOOLS = [
    Tool("record_trip_details", "After booking: save vehicle, driver, paper expiry dates or delivery day the transporter wrote. Leave out what is not there.", TripDetails, record_trip_details, stages=IN_PROGRESS),
    Tool("assign_driver", "Ask the broker to approve the saved vehicle and driver. Needs every detail and unexpired papers.", NoArgs, propose_assignment, do_assignment, stages={LoadStatus.BOOKED.value}),
    Tool("record_trip_stage", "Save that the trip is loaded, on the way or delivered, when the transporter says it has happened.", TripStage, record_trip_stage, stages=IN_PROGRESS),
]
