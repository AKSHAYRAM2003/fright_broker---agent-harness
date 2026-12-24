"""From delivered to closed: the receipt, damage, payment reminders and closing.

Everything here is worked out by code from saved data. The agent only asks for the receipt; it cannot verify one, record a payment
or close a load, because there is no tool for it.
"""
import re
from datetime import date, datetime, timedelta
from typing import Optional

from ..domain.papers import plate_key
from ..domain.schemas import LoadStatus
from ..domain.settlement import proof_holds
from ..domain.stages import AFTER, HAS_TRIP, OPEN, TRIP, move
from ..memory import money, proofs, stops, trips
from ..memory.directory import _ALIASES, place_key
from ..policy import approvals
from ..policy.limits import IST
from ..sensors.proof import SUSPICIOUS, claims_paid, damage, differ, private_number, receipt_problems
from ..tools.freight import rupees

ASSIGNED, LOADED, DELIVERED, VERIFIED, CLOSED = TRIP[1], TRIP[2], TRIP[4], LoadStatus.POD_VERIFIED.value, LoadStatus.CLOSED.value


def watch(h) -> None:
    """Looks at every load between assignment and closing. One that breaks stops itself only."""
    watched = {*TRIP[1:], VERIFIED}
    for load in h.store.rows(f"SELECT * FROM loads WHERE status IN ({','.join('?' * len(watched))}) ORDER BY rowid", *sorted(watched)):
        try:
            with h.store.tx():
                look(h, load["id"])
        except Exception as e:
            if not load["held"]:
                h.crashed(load["id"], e)


def look(h, load_id: str) -> None:
    s = h.store
    _listen(s, load_id)
    if s.load(load_id)["status"] == DELIVERED:
        _judge(s, load_id)
    _remind(h, load_id)
    close_if_settled(h, load_id)


# --- what people wrote -------------------------------------------------------------
def _name(s, contact_id: str) -> str:
    c = s.contact(contact_id)
    return c["business_name"] or c["contact_name"] or "The shipper"


def _texts(s, m: dict) -> list[str]:
    media = s.media(m["id"])
    return [m["text"]] if not media else [media["caption"], *media["readings"]]


def _heard(s, load_id: str) -> list[dict]:
    """Messages from both sides since the driver was assigned. Once delivered, also those that ended up on no load or on a new enquiry."""
    load, trip = s.load(load_id), s.trip(load_id)
    since, delivered = proofs.stage_time(s, load_id, ASSIGNED), proofs.stage_time(s, load_id, DELIVERED)
    marks = ",".join("?" * len(OPEN))
    return s.rows(f"SELECT m.* FROM messages m LEFT JOIN loads l ON l.id=m.load_id WHERE m.direction='in' AND m.contact_id IN (?,?) AND "
                  f"((m.load_id=? AND m.created_at>=?) OR (m.created_at>=? AND (m.load_id IS NULL OR l.status IN ({marks})))) ORDER BY m.seq",
                  load["shipper_id"], trip["transporter_id"], load_id, since or trip["created_at"], delivered or "9999", *sorted(OPEN))


def _listen(s, load_id: str) -> None:
    """Damage blocks the receipt until the broker settles it. "Payment done" proves nothing, so the broker is only asked to check."""
    delivered = s.load(load_id)["status"] in AFTER
    known = {d["message_id"] for d in s.rows("SELECT message_id FROM damage_notes WHERE load_id=?", load_id)}
    for m in _heard(s, load_id):
        texts = _texts(s, m)
        if delivered and m["id"] not in known and any(map(damage, texts)):
            s.insert("damage_notes", message_id=m["id"], load_id=load_id, created_at=s.now())
            s.event(load_id, "damage_mentioned", message_id=m["id"])
            s.alert(load_id, "damage", f"{_name(s, m['contact_id'])} mentions damage, shortage or a rejection ({m['id']}). The delivery receipt cannot be verified until you decide.")
        if m["load_id"] == load_id and any(map(claims_paid, texts)):
            _once(s, load_id, "payment_claim", f"{_name(s, m['contact_id'])} wrote about a payment ({m['id']}). Check your bank, then mark it as paid yourself. A message is not proof.")


def _once(s, load_id: str, kind: str, reason: str):
    if not s.row("SELECT 1 FROM alerts WHERE load_id=? AND kind=? AND reason=seal(?)", load_id, kind, reason):
        s.alert(load_id, kind, reason)


# --- the receipt ----------------------------------------------------------------------
def _places(place: Optional[str]) -> set[str]:
    key = place_key(place or "")
    return {w for w in (*re.findall(r"[^\W\d_]+", (place or "").lower()), *_ALIASES.get(key, ())) if len(w) > 3}


def _day(iso: Optional[str]) -> Optional[date]:
    return iso and datetime.fromisoformat(iso).astimezone(IST).date()


def _photos(s, load_id: str) -> list[dict]:
    """Photos from the carrier not judged yet. One sent before delivery counts only if it looks like a signed receipt."""
    delivered, out = proofs.stage_time(s, load_id, DELIVERED), []
    said_so = {e["data"].get("message_id") for e in s.rows("SELECT data FROM events WHERE load_id=? AND kind='trip_reported'", load_id) if e["data"]["stage"] == "delivered"}
    for m in s.rows("SELECT m.*, d.status AS media, d.readings FROM messages m JOIN media d ON d.message_id=m.id WHERE m.load_id=? AND m.contact_id=? AND d.kind='image' AND d.status!='waiting' "
                    "AND m.created_at>=? AND m.id NOT IN (SELECT message_id FROM proofs) ORDER BY m.seq", load_id, s.trip(load_id)["transporter_id"], proofs.stage_time(s, load_id, ASSIGNED) or ""):
        if m["created_at"] >= delivered or m["id"] in said_so or any(marked and "not_receipt" not in found for found, marked in _read(s, load_id, m)):
            out.append(m)
    return out


def _read(s, load_id: str, m: dict) -> list[tuple[dict, bool]]:
    load, vehicle = s.load(load_id), trips.values(s, load_id).get("vehicle_number", "")
    return [receipt_problems(r, plate_key(vehicle) or "", _places(load["origin"]), _places(load["destination"]), _day(s.trip(load_id)["created_at"]),
                             _day(proofs.stage_time(s, load_id, ASSIGNED)), _day(m["created_at"])) for r in (m["readings"] if m["media"] == "read" else [])]


def _judge(s, load_id: str) -> None:
    """Verifies a receipt only if nothing at all speaks against it. Everything else waits for the broker."""
    if s.row("SELECT 1 FROM media d JOIN messages m ON m.id=d.message_id WHERE m.load_id=? AND d.status='waiting'", load_id):
        return  # a voice note or a second photo may still say something else
    for m in _photos(s, load_id):
        read = _read(s, load_id, m)
        problems = {k: v for found, _ in read for k, v in found.items()} if read else {"unclear": "It could not be read."}
        if read and differ(m["readings"]):
            problems["differ"] = "The two readings of the photo do not agree."
        s.insert("proofs", message_id=m["id"], load_id=load_id, status="review", problems=problems, marks_seen=sum(marked for _, marked in read), times_read=len(read), created_at=s.now())
        s.event(load_id, "receipt_read", message_id=m["id"], problems=list(problems.values()))
    waiting = proofs.in_review(s, load_id)
    if not waiting:
        return
    clean = next((p for p in reversed(waiting) if not p["problems"]), None)
    unheard = s.row("SELECT m.id FROM messages m JOIN media d ON d.message_id=m.id WHERE m.load_id=? AND d.kind='voice' AND d.status='unreadable' AND m.created_at>=?",
                    load_id, proofs.stage_time(s, load_id, DELIVERED))
    damaged = proofs.open_damage(s, load_id)
    if clean and not unheard and not any(SUSPICIOUS & p["problems"].keys() for p in waiting) and proof_holds(clean["marks_seen"], clean["times_read"], len(damaged)):
        for p in waiting:
            s.update("proofs", "message_id", p["message_id"], status="verified" if p is clean else "replaced", decided_at=s.now())
        s.event(load_id, "receipt_verified", message_id=clean["message_id"])
        return _verified(s, load_id)
    newest = waiting[-1]
    why = list(dict.fromkeys(t for p in waiting for t in p["problems"].values())) + (["Damage or shortage was mentioned."] if damaged and clean else []) + (
        [f"A voice note ({unheard['id']}) could not be read. Listen to it."] if unheard else [])
    reason = f"Look at the delivery receipt ({newest['message_id']}) and accept it or ask for a new one. {' '.join(why)}"
    again = s.row("SELECT reason FROM alerts WHERE load_id=? AND kind='receipt' ORDER BY seq DESC", load_id)
    if not again or again["reason"] != reason:
        _resolve(s, load_id, "receipt")
        s.alert(load_id, "receipt", reason)


def _verified(s, load_id: str) -> None:
    move(s, load_id, LoadStatus.POD_VERIFIED)
    _resolve(s, load_id, "receipt", "trip_silent")
    s.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND kind IN ('trip_due','receipt_needed') AND status='pending'", (load_id,))


def _resolve(s, load_id: str, *kinds: str) -> None:
    s.db.execute(f"UPDATE alerts SET status='resolved' WHERE load_id=? AND status='open' AND kind IN ({','.join('?' * len(kinds))})", (load_id, *kinds))


# --- the broker decides ---------------------------------------------------------------------
def _by(s) -> str:
    return (s.actor or {}).get("name", "the broker")


def _reason(text: str, what: str) -> str:
    text = " ".join(text.split())
    if len(text) < 3:
        raise ValueError(f"Write {what}.")
    if private_number(text):
        raise ValueError("Do not write account, card, UPI or phone numbers here.")
    return text


def accept(h, load_id: str, message_id: Optional[str], note: str, damage_seen: list[str]) -> None:
    """The broker looked at the photo, and at every message about damage. Anything they had not seen stops this."""
    s = h.store
    with s.tx():
        look(h, load_id)
        load, waiting, damaged = s.load(load_id), proofs.in_review(s, load_id), [d["message_id"] for d in proofs.open_damage(s, load_id)]
        note = _reason(note, "why it is all right")
        if load["status"] == DELIVERED and message_id not in {p["message_id"] for p in waiting}:
            raise ValueError("There is no receipt like that waiting for you.")
        if load["status"] not in AFTER or (load["status"] == VERIFIED and not damaged):
            raise ValueError("There is nothing to decide on this load.")
        if set(damaged) - set(damage_seen) or (load["status"] == DELIVERED and message_id != waiting[-1]["message_id"]):
            raise ValueError("Something new has arrived. Look at it first.")
        s.db.execute("UPDATE damage_notes SET note=seal(?), decided_by=?, decided_at=? WHERE load_id=? AND decided_at IS NULL", (note, _by(s), s.now(), load_id))
        if load["status"] == DELIVERED:
            for p in waiting:
                s.update("proofs", "message_id", p["message_id"], status="accepted" if p["message_id"] == message_id else "replaced", note=note, decided_by=_by(s), decided_at=s.now())
        s.event(load_id, "receipt_accepted", message_id=message_id, damage=damaged, note=note)
        _resolve(s, load_id, "damage", "receipt")
        if load["status"] == DELIVERED:
            _verified(s, load_id)
        look(h, load_id)


def ask_again(h, load_id: str, message_id: str, note: str = "") -> None:
    """The agent asks the transporter for a new photo. Damage that was mentioned stays open."""
    s = h.store
    with s.tx():
        look(h, load_id)
        waiting = proofs.in_review(s, load_id)
        if s.load(load_id)["status"] != DELIVERED or not waiting or waiting[-1]["message_id"] != message_id:
            raise ValueError("There is no receipt like that waiting for you. Look again.")
        note = _reason(note, "a note") if note.strip() else ""
        for p in waiting:
            s.update("proofs", "message_id", p["message_id"], status="refused", note=note or None, decided_by=_by(s), decided_at=s.now())
        s.event(load_id, "receipt_refused", message_id=message_id, note=note)
        _resolve(s, load_id, "receipt")
        why = [t for k, t in waiting[-1]["problems"].items() if k in ("not_receipt", "unclear", "no_mark", "no_vehicle", "no_place", "differ")]
        ask_for_receipt(s, load_id, " ".join([*why, note]).strip())


def ask_for_receipt(s, load_id: str, why: str = "") -> None:
    s.wake(load_id, "receipt_needed", {"reason": "Ask the transporter for a clear photo of the signed and stamped delivery receipt (POD).", **({"why_the_last_one_was_refused": why} if why else {})})


def pay(h, load_id: str, **given) -> None:
    s = h.store
    with s.tx():
        money.record(s, load_id, h.limits, **given)
        _after_payment(h, load_id)


def unpay(h, load_id: str, payment_id: str, why: str) -> None:
    s = h.store
    with s.tx():
        money.remove(s, load_id, payment_id, why)
        load = s.load(load_id)
        by_hand = s.row("SELECT data FROM events WHERE load_id=? AND kind='load_closed' ORDER BY seq DESC", load_id)
        if load["status"] == CLOSED and not by_hand["data"]["by_hand"] and any(l["left"] for l in money.lines(s, load, h.limits)):
            move(s, load_id, LoadStatus.POD_VERIFIED)
            s.event(load_id, "load_reopened")
        _after_payment(h, load_id)


def _after_payment(h, load_id: str) -> None:
    approvals.expire_stale(h.store, h.registry, load_id)
    if h.store.load(load_id)["status"] in {*TRIP[1:], VERIFIED}:
        look(h, load_id)


# --- closing ------------------------------------------------------------------------------------
def close_if_settled(h, load_id: str) -> None:
    if money.settled(h.store, h.store.load(load_id), h.limits):
        _close(h, load_id, by_hand=False)


def close(h, load_id: str, why: str) -> None:
    """By hand, with a reason, whatever is still open. What was unpaid at that moment goes in the audit log."""
    s = h.store
    with s.tx():
        if s.load(load_id)["status"] not in AFTER:
            raise ValueError("Only a delivered load can be closed.")
        _close(h, load_id, by_hand=True, note=_reason(why, "why you are closing it"), unpaid={l["line"]: l["left"] for l in money.lines(s, s.load(load_id), h.limits) if l["left"]})


def _close(h, load_id: str, **how) -> None:
    s = h.store
    move(s, load_id, LoadStatus.CLOSED)
    approvals.close_all(s, load_id, "the load was closed")
    s.stop_waiting(load_id)
    s.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND status='pending'", (load_id,))
    s.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND status='open'", (load_id,))
    s.update("loads", "id", load_id, held=None)
    s.event(load_id, "load_closed", **how)


# --- reminders ------------------------------------------------------------------------------------
def _nudge(s, load_id: str, kind: str, reason: Optional[str], again: int) -> None:
    """Keeps one alert open while something is due. One the broker closed comes back after `again` hours; one that no longer holds goes away."""
    if s.row("SELECT 1 FROM alerts WHERE load_id=? AND kind=? AND status='open' AND reason IS seal(?)", load_id, kind, reason):
        return
    _resolve(s, load_id, kind)
    if not reason:
        return
    closed = s.row("SELECT MAX(created_at) AS at FROM events WHERE load_id=? AND kind='alert_closed' AND json_extract(unseal(data),'$.alert')=? AND json_extract(unseal(data),'$.reason')=?", load_id, kind, reason)["at"]
    if not closed or s.clock() - datetime.fromisoformat(closed) >= timedelta(hours=again):
        s.alert(load_id, kind, reason)


def _remind(h, load_id: str) -> None:
    s, limits, load = h.store, h.limits, h.store.load(load_id)
    for kind in ("receipt", "damage"):  # a decision the broker put off
        waiting = (proofs.in_review if kind == "receipt" else proofs.open_damage)(s, load_id)
        last = waiting and s.row("SELECT * FROM alerts WHERE load_id=? AND kind=? ORDER BY seq DESC", load_id, kind)
        if last and last["status"] != "open":
            _nudge(s, load_id, kind, last["reason"], limits.remind_again_hours)
    if limits.at_night(s.clock()):
        return  # money can wait until the morning
    carrier, shipper = _name(s, s.trip(load_id)["transporter_id"]), _name(s, load["shipper_id"])
    damaged = " Damage or shortage was mentioned, so look at that first." if proofs.open_damage(s, load_id) else ""
    for l in money.lines(s, load, limits):
        text = {"advance": f"The truck is loaded, so the advance to {carrier} is due: {rupees(l['left'])}. The app does not pay it. Mark it as paid once you have.",
                "balance": f"The delivery receipt is verified, so the balance to {carrier} is due: {rupees(l['left'])}. The app does not pay it. Mark it as paid once you have.{damaged}",
                "shipper": f"Payment from {shipper} is due: {rupees(l['left'])}. Mark it as paid once it is in your bank."}[l["line"]]
        _nudge(s, load_id, f"{l['line']}_due", text if l["status"] == "due" else None, limits.payment_again_hours)
    if load["status"] in AFTER and not stops.paused(s) and not s.row("SELECT 1 FROM approvals WHERE load_id=? AND tool='remind_shipper' AND status='pending'", load_id):
        h.registry.put_forward(s, load_id, "remind_shipper")  # refused by the tool itself unless it is time


# --- what the dashboard shows --------------------------------------------------------------------------
def view(h, load: dict) -> Optional[dict]:
    s = h.store
    if not s.trip(load["id"]) or load["status"] not in HAS_TRIP:
        return None
    about = lambda i: s.row("SELECT m.id, m.text, m.created_at AS at, unseal(COALESCE(c.business_name, c.contact_name, 'Shipper')) AS name, d.kind AS media, length(d.content)>0 AS has_file "
                            "FROM messages m JOIN contacts c ON c.id=m.contact_id LEFT JOIN media d ON d.message_id=m.id WHERE m.id=?", i)
    closed = load["status"] == CLOSED and s.row("SELECT data, created_at FROM events WHERE load_id=? AND kind='load_closed' ORDER BY seq DESC", load["id"])
    return {"proofs": [{**p, "problems": list(p["problems"].values()), "message": about(p["message_id"]), "read": (s.media(p["message_id"]) or {}).get("readings", [])}
                       for p in proofs.all_proofs(s, load["id"])],
            "damage": [{**d, "message": about(d["message_id"])} for d in s.rows("SELECT * FROM damage_notes WHERE load_id=? ORDER BY rowid", load["id"])],
            "money": money.lines(s, load, h.limits), "can_close": load["status"] in AFTER,
            "tds": money.owed(s.trip(load["id"])["amount"], 0, 0)["tds"],
            "closed": closed and {"at": closed["created_at"], "by": closed["data"].get("by"), "by_hand": closed["data"]["by_hand"], "note": closed["data"].get("note"), "unpaid": closed["data"].get("unpaid", {})}}
