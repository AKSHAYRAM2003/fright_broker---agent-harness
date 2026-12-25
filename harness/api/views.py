"""What the dashboard is shown, built from one broker's saved state."""
from ..domain.schemas import VehicleCategory
from ..domain.sourcing import VEHICLE_DISPLAY_NAMES
from ..domain.papers import NEEDED
from ..domain.settlement import LINES
from ..domain.stages import AFTER, IN_PROGRESS, OPEN
from ..memory import proofs, stops
from ..runtime import delivery, trips
from ..runtime.harness import Harness
from ..tools.freight import missing, rupees

MESSAGE = """SELECT m.seq, m.id, m.load_id, m.contact_id, c.kind AS who, unseal(COALESCE(c.business_name, c.contact_name, 'Shipper')) AS name, m.direction, m.text, m.kind, m.status,
  m.send_after, m.created_at AS at, d.kind AS media, d.status AS media_status FROM messages m JOIN contacts c ON c.id=m.contact_id LEFT JOIN media d ON d.message_id=m.id """


def _name(store, contact_id: str) -> str:
    c = store.contact(contact_id)
    return c["business_name"] or c["contact_name"] or "Shipper"


def summary(store, load: dict) -> dict:
    open_quotes = store.quotes(load["id"], "open")
    best = min(open_quotes, key=lambda q: q["amount"] + q["charges"], default=None)
    trip = store.trip(load["id"])
    return {**{k: load[k] for k in ("id", "status", "origin", "destination", "weight_tonnes", "vehicle", "material", "pickup", "customer_rate", "rate_basis", "held", "created_at")},
            "vehicle_name": load["vehicle"] and VEHICLE_DISPLAY_NAMES[VehicleCategory(load["vehicle"])],
            "shipper_id": load["shipper_id"], "shipper": _name(store, load["shipper_id"]), "open": load["status"] in OPEN, "in_trip": load["status"] in IN_PROGRESS, "to_close": load["status"] in AFTER, "receipt_waiting": bool(proofs.in_review(store, load["id"]) or proofs.open_damage(store, load["id"])) and load["status"] in AFTER, "missing": missing(load), "asked": len(store.asked_transporters(load["id"])),
            "quotes_open": len(open_quotes), "best": best and {"name": _name(store, best["transporter_id"]), "amount": best["amount"] + best["charges"]},
            "booked": trip and {"name": _name(store, trip["transporter_id"]), "amount": trip["amount"], "margin": trip["terms"]["margin"]},
            "waiting": bool(store.row("SELECT 1 FROM approvals WHERE load_id=? AND status='pending'", load["id"]))}


def card(store, a: dict) -> dict:
    """The approval with the messages it is based on, so the broker can check the price against the original words."""
    quote = store.row("SELECT * FROM quotes WHERE id=?", a["args"].get("quote_id"))
    ids = [quote and quote["message_id"], ((a["facts"].get("rate_basis") or "").partition(" in ")[2].split() or [None])[0], *a["facts"].get("sources", []), *a["facts"]["newest_messages"].values()]
    return {**a, "needs_override": bool(a["needs_override"]), "sources": [store.row(MESSAGE + "WHERE m.id=?", i) for i in dict.fromkeys(ids) if i],
            "facts": {**a["facts"], "messages": [{**m, "name": _name(store, m["to"])} for m in a["facts"]["messages"]]}}


def desk(h: Harness, agent: dict) -> dict:
    s = h.store
    loads = [summary(s, l) for l in s.rows("SELECT * FROM loads ORDER BY rowid DESC LIMIT 200")]
    trips = [t["terms"]["margin"] for t in s.rows("SELECT t.terms FROM trips t JOIN loads l ON l.id=t.load_id WHERE l.status!='CANCELLED'")]
    return {"loads": loads, "approvals": [card(s, a) for a in h.pending_approvals()], "alerts": h.alerts(), "agent": agent, "paused": stops.paused(s),
            "totals": {"open": sum(l["open"] for l in loads), "booked": len(trips), "margin": sum(trips)}}


def describe(e: dict) -> str:
    """One line of the audit log in plain words. Unknown kinds keep their name, so nothing is hidden."""
    d = e["data"]
    text = {
        "load_created": lambda: "Load opened",
        "message_received": lambda: f"Message {d['message_id']} received",
        "message_queued": lambda: f"Wrote message {d['message_id']}",
        "message_sent": lambda: f"Message {d['message_id']} sent",
        "message_placed": lambda: f"Message {d['message_id']} placed on this load",
        "tool_called": lambda: f"Agent used {d['tool'].replace('_', ' ')}" + ("" if d["ok"] else f". The app refused: {d['error']}"),
        "stage_changed": lambda: f"Stage: {d['to'].replace('_', ' ').lower()}",
        "quote_recorded": lambda: f"Price saved: {rupees(d['amount'])} from message {d['message_id']}",
        "approval_requested": lambda: f"Asked you to approve {d['approval_id']}",
        "approval_executed": lambda: f"{d['approval_id']} approved",
        "approval_rejected": lambda: f"{d['approval_id']} rejected" + (f": {d['note']}" if d.get("note") else ""),
        "approval_expired": lambda: f"{d['approval_id']} expired: {d['note']}",
        "broker_alerted": lambda: f"Told you: {d['reason']}",
        "trip_details_saved": lambda: "Saved " + ", ".join(f"{NEEDED.get(f, 'Expected delivery').lower()} {v}" for f, v in d["values"].items()) + (f" from message {d['message_id']}" if d["message_id"] else ""),
        "driver_deleted": lambda: "Deleted a driver's details",
        "trip_reported": lambda: f"Reported {d['stage'].replace('_', ' ')}" + (f" in message {d['message_id']}" if d.get("message_id") else " by hand"),
        "receipt_read": lambda: f"Read the delivery receipt {d['message_id']}: " + (" ".join(d["problems"]) or "nothing wrong found") if isinstance(d["problems"], list) else f"Read the delivery receipt {d['message_id']}",
        "receipt_verified": lambda: f"Delivery receipt {d['message_id']} verified by the app",
        "receipt_accepted": lambda: (f"Delivery receipt {d['message_id']} accepted" if d.get("message_id") else "Damage settled") + (f": {d['note']}" if d.get("note") else ""),
        "receipt_refused": lambda: "Asked for a new delivery receipt" + (f": {d['note']}" if d.get("note") else ""),
        "damage_mentioned": lambda: f"Damage or shortage mentioned in {d['message_id']}",
        "payment_recorded": lambda: f"{LINES[d['line']]}: {rupees(d['amount'])} marked as paid" + (", more than was owed" if d["above_owed"] else "") + (f". {d['note']}" if d.get("note") else ""),
        "payment_removed": lambda: f"{LINES[d['line']]}: {rupees(d['amount'])} removed" + (f". {d['note']}" if d.get("note") else ""),
        "load_closed": lambda: ("Closed by hand" if d["by_hand"] else "Closed: receipt verified and everything paid") + (f": {d['note']}" if d.get("note") else ""),
        "load_reopened": lambda: "Opened again, because a payment was removed",
        "alert_closed": lambda: "Alert closed",
        "broker_message": lambda: f"Instruction to the agent: {d['text']}",
        "load_resumed": lambda: "Load resumed",
        "load_cancelled": lambda: "Load cancelled" + (f": {d['note']}" if d.get("note") else ""),
        "model_failed": lambda: f"AI did not answer; trying again in {d['retry_in_minutes']} minutes",
    }.get(e["kind"])
    return text() if text else e["kind"].replace("_", " ").capitalize()


def one_load(h: Harness, load_id: str) -> dict:
    s = h.store
    trip = s.trip(load_id)
    return {**summary(s, s.load(load_id)), "progress": trips.view(h, s.load(load_id)), "settlement": delivery.view(h, s.load(load_id)), "usage": h.usage(load_id),
            "messages": s.rows(MESSAGE + "WHERE m.load_id=? ORDER BY m.seq", load_id),
            "quotes": [{**q, "name": _name(s, q["transporter_id"])} for q in s.quotes(load_id)],
            "approvals": [card(s, a) for a in s.rows("SELECT * FROM approvals WHERE load_id=? ORDER BY rowid DESC", load_id)],
            "alerts": [a for a in h.alerts() if a["load_id"] == load_id],
            "trip": trip and {"id": trip["id"], "name": _name(s, trip["transporter_id"]), "amount": trip["amount"], "customer_rate": trip["customer_rate"], "margin": trip["terms"]["margin"],
                              "at": trip["created_at"]},
            "events": [{"seq": e["seq"], "kind": e["kind"], "at": e["created_at"], "by": e["data"].get("by"), "text": describe(e)} for e in s.events(load_id)]}


def feed(store) -> list[dict]:
    """The newest messages. One that fits no load comes with the loads it could belong to."""
    found = store.rows(MESSAGE + "ORDER BY m.seq DESC LIMIT 200")
    for m in found:
        if m["load_id"] is None:
            m["could_be"] = [l["id"] for l in store.rows("SELECT id FROM loads ORDER BY rowid DESC") if store.may_belong(m["contact_id"], l["id"])]
    return found
