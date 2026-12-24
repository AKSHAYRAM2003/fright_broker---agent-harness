"""Keeps booked trips moving. The app itself notices silence and lateness, so nothing depends on the agent remembering.

What is due is worked out from saved messages and stages every time, never stored, so a crash or an upgrade cannot lose it.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from ..domain.papers import NEEDED, PAPERS, plate_key
from ..domain.schemas import LoadStatus
from ..domain.stages import AFTER, HAS_TRIP, IN_PROGRESS, OPEN, TRIP, move
from ..memory import proofs, stops, trips
from ..policy import approvals
from ..policy.limits import IST
from ..sensors.documents import plates
from ..sensors.lexicon import detect_vehicle_category, extract_weight_tonnes
from ..sensors.numbers import mobiles
from ..sensors.proof import about_payment, after_delivery
from ..tools.trip import STAGES, advance, checked_name
from .delivery import ask_for_receipt

BOOKED, ASSIGNED, LOADED, TRAVELLING, DELIVERED = TRIP
WATCHED = {*IN_PROGRESS, DELIVERED}
ENQUIRY = ("need", "require", "chahiye", "bhejna", "bhejni", "चाहिए", "भेजना", "ಬೇಕು")
_RESETS = """kind IN ('stage_changed','broker_message','load_resumed','approval_rejected','receipt_refused') OR (kind='trip_details_saved' AND json_extract(unseal(data),'$.message_id') IS NULL)
  OR (kind='alert_closed' AND json_extract(unseal(data),'$.alert') IN ('trip_silent','trip_late'))"""


_AFTER = "(" + ",".join(f"'{s}'" for s in sorted(AFTER)) + ")"


# --- which trip a message is about -----------------------------------------------
def of_transporter(store, contact_id: str, mine: list[str], text: str, reply_to: Optional[str], media=None) -> Optional[str]:
    """`mine` are the open enquiries and running trips of this transporter. Nothing is guessed: unclear means the broker is asked."""
    done = [r["load_id"] for r in store.rows(f"SELECT t.load_id, l.status FROM trips t JOIN loads l ON l.id=t.load_id WHERE t.transporter_id=? AND l.status IN {_AFTER}", contact_id)]
    if (answered := _answered(store, contact_id, reply_to)) and (answered in mine or _delivered(store, answered, contact_id)):
        return answered
    photo = media and media.kind == "image"
    if photo or after_delivery(text):  # it may be about a load that has arrived
        mine = [*mine, *(i for i in done if not photo or store.load(i)["status"] == DELIVERED)] or done
    if len(mine) > 1 and (seen := plates(text)):
        about = [i for i in mine if plate_key(trips.values(store, i).get("vehicle_number", "")) in seen]
        mine = about if len(about) == 1 else mine
    mine = mine or done
    return mine[0] if len(mine) == 1 else None


def of_shipper(store, contact_id: str, text: str, media, reply_to: Optional[str]) -> tuple[bool, Optional[str]]:
    """(whether this is about a trip and not a new enquiry, which trip). A shipper with no open enquiry may be asking about a truck that is on its way."""
    mine = store.rows("SELECT id, status FROM loads WHERE shipper_id=? ORDER BY rowid", contact_id)
    running = [l["id"] for l in mine if l["status"] in IN_PROGRESS]
    if (answered := _answered(store, contact_id, reply_to)) and (answered in running or _delivered(store, answered)):
        return True, answered
    low, enquiring = text.lower(), any(l["status"] in OPEN for l in mine)
    if media or any(w in low for w in ENQUIRY) or extract_weight_tonnes(text) or detect_vehicle_category(text):
        return False, None
    done = [l["id"] for l in mine if l["status"] in AFTER]
    if done and (after_delivery(text) or not enquiring and about_payment(text)):
        about = [*running, *done]
        return True, about[0] if len(about) == 1 and not enquiring else None
    if not running or enquiring:
        return False, None
    return True, running[0] if len(running) == 1 else None


def _answered(store, contact_id: str, reply_to: Optional[str]) -> Optional[str]:
    found = reply_to and store.row("SELECT load_id FROM messages WHERE external_id=seal(?) AND contact_id=? AND direction='out'", reply_to, contact_id)
    return found["load_id"] if found else None


def _delivered(store, load_id: str, transporter_id: Optional[str] = None) -> bool:
    return store.load(load_id)["status"] in AFTER and transporter_id in (None, store.trip(load_id)["transporter_id"])


# --- silence and lateness -----------------------------------------------------------
@dataclass
class Check:
    waiting_for: str
    ask_at: Optional[datetime]  # None while the broker has a card to decide
    late_at: Optional[datetime] = None  # from then on the broker is told it is late, whatever they answered
    late: str = ""
    by_agent: bool = False  # nothing is missing; the agent itself has the next step


def next_check(store, limits, load: dict) -> Check:
    """What this trip is waiting for, and when the app asks about it."""
    at = lambda iso: datetime.fromisoformat(iso).astimezone(IST)
    trip, status = store.trip(load["id"]), load["status"]
    reset = store.row(f"SELECT MAX(created_at) AS at FROM events WHERE load_id=? AND ({_RESETS})", load["id"])["at"] or trip["created_at"]
    word = store.last_inbound(load["id"], trip["transporter_id"])
    quiet = at(max(reset, word["created_at"]) if word else reset)
    loading, wait = trips.pickup(store, load), timedelta(minutes=limits.answer_wait_minutes)
    loading = loading and datetime.combine(loading[0], loading[1] or limits.delivery_by, IST)
    delivery = trips.values(store, load["id"]).get("expected_delivery")
    delivery = delivery and datetime.combine(delivery, limits.delivery_by, IST)
    if status == BOOKED:
        late = (loading, "it is loading time, but no vehicle and driver have been approved")
        card = store.row("SELECT * FROM approvals WHERE load_id=? AND tool='assign_driver' ORDER BY rowid DESC", load["id"])
        if card and card["status"] == "pending":
            return Check("your decision on the vehicle and driver", None, *late)
        needed, known = [NEEDED[f] for f in trips.still_needed(store, load)], trips.facts(store, load["id"])
        refused = card and card["status"] == "rejected" and all(f in known and known[f]["value"] == v["value"] for f, v in card["facts"]["details"].items())
        what = ", ".join([*needed, *(["valid papers, or another vehicle or driver"] if trips.paper_problems(store, load) else [])]) or (
            "another vehicle or driver, because the last one was rejected" if refused else "")
        ask = quiet + timedelta(minutes=limits.vehicle_details_minutes)
        if word and word["created_at"] > trip["created_at"]:  # they answered, perhaps "tomorrow"
            ask = max(ask, loading - timedelta(hours=limits.details_before_pickup_hours)) if loading else quiet + timedelta(hours=limits.trip_update_hours)
        if not what:  # nobody has to answer, so there is nothing to wait for
            ask = quiet + timedelta(minutes=limits.agent_step_minutes)
        return Check(what or "the agent to put the vehicle and driver forward", ask, *late, by_agent=not what)
    if status == ASSIGNED:
        grace = timedelta(minutes=limits.loading_grace_minutes)
        return Check("news that the truck is loaded", max(quiet, loading) + grace if loading else quiet + timedelta(hours=limits.trip_update_hours),
                     loading and loading + grace + wait, f"loading was due {loading and _say(loading)} and has not been reported")
    if status == DELIVERED:
        if proofs.in_review(store, load["id"]) or store.unread_media(load["id"], trip["transporter_id"]):
            return Check("your decision on the delivery receipt", None)
        answered = word and word["created_at"] > proofs.stage_time(store, load["id"], DELIVERED)
        return Check("a photo of the signed and stamped delivery receipt (POD)", quiet + (timedelta(hours=limits.trip_update_hours) if answered else timedelta(minutes=limits.proof_wait_minutes)))
    ask = quiet + timedelta(hours=limits.trip_update_hours)
    if delivery and quiet < delivery:
        ask = min(ask, delivery)
    return Check("news that the truck has left" if status == LOADED else "a trip update or news of delivery", ask,
                 delivery and delivery + wait, f"delivery was expected {delivery and _say(delivery)} and has not been reported")


def watch(h) -> None:
    """Looks at every running trip. One that breaks stops itself only."""
    for load in h.store.rows(f"SELECT * FROM loads WHERE status IN ({','.join('?' * len(WATCHED))}) ORDER BY rowid", *sorted(WATCHED)):
        try:
            with h.store.tx():
                _look(h, load)
        except Exception as e:
            if not load["held"]:
                h.crashed(load["id"], e)


def _look(h, load: dict) -> None:
    s, now, load_id = h.store, h.clock().astimezone(IST), load["id"]
    check, wait = next_check(s, h.limits, load), timedelta(minutes=h.limits.answer_wait_minutes)
    carrier = s.contact(s.trip(load_id)["transporter_id"])
    name = carrier["business_name"]
    if check.late_at and now >= check.late_at:
        _once(s, load_id, "trip_late", f"This trip is late: {check.late}.")
    if load["status"] not in (BOOKED, DELIVERED) and (expired := [x for x in trips.paper_problems(s, load) if " expired on " in x]):
        _once(s, load_id, "papers", f"Papers ran out during the trip. {' '.join(expired)}")
    if not check.ask_at or now < check.ask_at:
        s.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind='trip_silent' AND status='open'", (load_id,))
        s.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND kind='trip_due' AND status='pending'", (load_id,))
        return
    if stops.paused(s) or stops.limit_reached(s, h.limits):
        return  # nothing can be asked now, so silence means nothing
    since = check.ask_at.astimezone(timezone.utc).isoformat(timespec="seconds")
    asked = s.row("SELECT due_at, status FROM wakeups WHERE load_id=? AND kind='trip_due' AND status!='cancelled' AND due_at>=? ORDER BY seq", load_id, since)
    if not asked and not load["held"]:
        if not h.limits.at_night(h.clock()):  # at night it waits for the morning
            s.wake(load_id, "trip_due", {"waiting_for": check.waiting_for, "reason": "Every detail is saved. Call assign_driver now." if check.by_agent else
                                         f"Nothing new from {carrier['id']} in time. Ask them politely for this."})
        return
    if asked and asked["status"] == "pending" and not load["held"]:
        return  # the agent has not had its turn yet
    resumed = s.row("SELECT MAX(ended_at) AS at FROM pauses")["at"]  # a question held by a pause went out only then
    start = max([datetime.fromisoformat(asked["due_at"]) if asked else check.ask_at, *([datetime.fromisoformat(resumed)] if resumed else [])])
    if now >= start + wait and not s.row(
            "SELECT 1 FROM alerts WHERE load_id=? AND kind='trip_silent' AND created_at>=?", load_id, since):
        s.alert(load_id, "trip_silent", "The agent has every detail but has not asked you to approve the vehicle and driver. Tell it what to do." if check.by_agent else f"No answer from {name}. Still waiting for: {check.waiting_for}. A phone call may help.")


def _once(store, load_id: str, kind: str, reason: str):
    if not store.row("SELECT 1 FROM alerts WHERE load_id=? AND kind=? AND reason=seal(?)", load_id, kind, reason):
        store.alert(load_id, kind, reason)


def _say(at: datetime) -> str:
    return f"{at.day} {at:%b, %I:%M %p}"


# --- what the broker does by hand --------------------------------------------------------
def _trip_load(h, load_id: str) -> dict:
    load = h.store.load(load_id)
    if load["status"] not in IN_PROGRESS:
        raise ValueError("This load has no trip in progress.")
    return load


def save_details(h, load_id: str, given: dict) -> None:
    """The broker adds or corrects details under their own name. An expired date is saved as it is, and still blocks the assignment."""
    s = h.store
    with s.tx():
        load, new = _trip_load(h, load_id), {k: v.strip() for k, v in given.items() if v and v.strip()}
        if not new:
            raise ValueError("Fill in at least one detail.")
        if load["status"] not in (BOOKED, ASSIGNED) and new.keys() - {"driver_phone", "expected_delivery"}:
            raise ValueError("The goods are already on this truck, so only the driver's phone and the expected delivery can change.")
        if "vehicle_number" in new:
            if not (key := plate_key(new["vehicle_number"])):
                raise ValueError("Give the full vehicle number, for example KA01AB1234 or 22BH1234A.")
            new["vehicle_number"] = key
        if "driver_name" in new:
            new["driver_name"] = checked_name(new["driver_name"])
        if "driver_phone" in new:
            if len(found := mobiles(new["driver_phone"])) != 1:
                raise ValueError("Give one 10-digit mobile number for the driver.")
            new["driver_phone"] = found[0]
        for field in new.keys() & {*PAPERS, "expected_delivery"}:
            new[field] = date.fromisoformat(new[field]).isoformat()
        trips.save(s, load_id, new)
        if load["status"] == ASSIGNED and new.keys() != {"expected_delivery"}:
            move(s, load_id, LoadStatus.BOOKED)  # what was approved has changed, so it needs a new card and the shipper needs new details
        approvals.expire_stale(s, h.registry, load_id)
        if s.load(load_id)["status"] == BOOKED:
            s.wake(load_id, "trip_details_changed", {"by": "the broker", "fields": sorted(new)})


def set_stage(h, load_id: str, stage: str) -> None:
    """The broker heard by phone how far the trip is."""
    with h.store.tx():
        load = _trip_load(h, load_id)
        if load["status"] == BOOKED:
            raise ValueError("Assign a vehicle and driver first.")
        if stage not in STAGES or TRIP.index(STAGES[stage].value) <= TRIP.index(load["status"]):
            raise ValueError("The trip is already past that.")
        advance(h.store, load_id, stage)
        if stage == "delivered":
            ask_for_receipt(h.store, load_id)


# --- what the dashboard shows ----------------------------------------------------------------
def view(h, load: dict) -> Optional[dict]:
    """Everything known about the trip, for the broker only: it includes the driver's phone."""
    s = h.store
    trip = s.trip(load["id"])
    if not trip or load["status"] not in HAS_TRIP:
        return None
    known, reached, running = trips.facts(s, load["id"]), {}, load["status"] in IN_PROGRESS
    for e in s.rows("SELECT data, created_at FROM events WHERE load_id=? AND kind='stage_changed' ORDER BY seq", load["id"]):
        if e["data"]["to"] in TRIP:
            reached = {k: v for k, v in reached.items() if TRIP.index(k) < TRIP.index(e["data"]["to"])} | {e["data"]["to"]: e["created_at"]}
    check = load["status"] in WATCHED and next_check(s, h.limits, load)
    numbers = dict.fromkeys(n for m in s.rows("SELECT * FROM messages WHERE load_id=? AND contact_id=? AND direction='in' AND created_at>=? ORDER BY seq", load["id"], trip["transporter_id"], trip["created_at"])
                            for text, _ in trips.said(s, m) for n in mobiles(text)) if "driver_phone" not in known else {}
    today = h.clock().astimezone(IST).date().isoformat()
    return {"stages": [{"name": n, "at": reached.get(n)} for n in TRIP],
            "details": [{"field": f, "label": label, "value": known[f]["value"] if f in known else None, "message_id": known[f]["message_id"] if f in known else None,
                         "by": known[f]["entered_by"] if f in known else None, "ai": bool(f in known and known[f]["message_id"] and s.media(known[f]["message_id"])),
                         "date": f in PAPERS or f == "expected_delivery", "expired": f in PAPERS and f in known and known[f]["value"] < today}
                        for f, label in {**NEEDED, "expected_delivery": "Expected delivery"}.items()],
            "problems": trips.paper_problems(s, load) if running else [], "phones": list(numbers),
            "waiting_for": check.waiting_for if check else None, "ask_at": check.ask_at.isoformat(timespec="seconds") if check and check.ask_at and not load["held"] else None}
