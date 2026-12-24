"""What is owed on each booked load and what the broker says was paid. A record only: nothing here can move money.

Payments are entered by a person. One that was wrong is marked as removed and stays in the file, so every change can be seen.
"""
import math
from datetime import date, datetime, time, timedelta
from typing import Optional

from ..domain.schemas import LoadStatus
from ..domain.settlement import LINES, owed
from ..domain.stages import HAS_TRIP, TRIP
from ..policy.limits import IST, Limits
from ..sensors.proof import private_number
from .proofs import open_damage, stage_time

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY, load_id TEXT NOT NULL REFERENCES loads(id), line TEXT NOT NULL CHECK(line IN ('advance','balance','shipper')),
  amount REAL NOT NULL CHECK(amount > 0), paid_on TEXT NOT NULL, note TEXT, above_owed INTEGER NOT NULL DEFAULT 0, entered_by TEXT NOT NULL, created_at TEXT NOT NULL,
  removed_by TEXT, removed_at TEXT, removed_why TEXT);
CREATE INDEX IF NOT EXISTS payments_by_load ON payments(load_id);
"""
LOADED, DELIVERED, VERIFIED = TRIP[2], TRIP[4], LoadStatus.POD_VERIFIED.value


def due_times(store, load: dict, limits: Limits) -> dict[str, Optional[datetime]]:
    """Advance: once loaded. Balance: once the receipt is verified. Shipper: a number of days after delivery."""
    at = lambda status: (iso := stage_time(store, load["id"], status)) and datetime.fromisoformat(iso).astimezone(IST)
    delivered = at(DELIVERED)
    return {"advance": at(LOADED), "balance": at(VERIFIED), "shipper": delivered and datetime.combine(delivered.date() + timedelta(days=limits.shipper_payment_days), time.min, IST)}


RULE = {"advance": "Due once the truck is loaded", "balance": "Due once the delivery receipt is verified", "shipper": "Due {days} days after delivery"}


def lines(store, load: dict, limits: Limits) -> list[dict]:
    trip = store.trip(load["id"])
    if not trip or load["status"] not in HAS_TRIP:
        return []
    amounts, due, now = owed(trip["amount"], trip["terms"].get("charges") or 0, trip["customer_rate"]), due_times(store, load, limits), store.clock()
    entries = store.rows("SELECT * FROM payments WHERE load_id=? ORDER BY rowid", load["id"])
    out = []
    for line, label in LINES.items():
        mine = [{**e, "above_owed": bool(e["above_owed"])} for e in entries if e["line"] == line]
        paid = round(sum(e["amount"] for e in mine if not e["removed_at"]), 2)
        left = round(max(amounts[line] - paid, 0), 2)
        out.append({"line": line, "label": label, "rule": RULE[line].format(days=limits.shipper_payment_days), "owed": amounts[line], "paid": paid, "left": left,
                    "due_at": due[line] and due[line].isoformat(timespec="seconds"), "entries": mine,
                    "status": "paid" if not left else "due" if due[line] and due[line] <= now else "not_due"})
    return out


def settled(store, load: dict, limits: Limits) -> bool:
    """Verified, no open damage, and every amount recorded as paid."""
    return load["status"] == VERIFIED and not open_damage(store, load["id"]) and not any(l["left"] for l in lines(store, load, limits))


def _short(text: str, what: str, needed: bool = False) -> Optional[str]:
    text = " ".join(text.split())
    if needed and len(text) < 3:
        raise ValueError(f"Write {what}.")
    if private_number(text):
        raise ValueError("Do not enter account, card, UPI or phone numbers here. The last four digits of a reference are enough.")
    return text or None


def record(store, load_id: str, limits: Limits, line: str, amount: float, paid_on: str, note: str = "", paid_before: Optional[float] = None, above_owed: bool = False) -> str:
    """`paid_before` is what the person saw as already paid. If it has changed, someone else (or a second click) was faster."""
    load = store.load(load_id)
    found = next((l for l in lines(store, load, limits) if l["line"] == line), None)
    if not found:
        raise ValueError("This load has no such payment.")
    if not math.isfinite(amount) or amount < 0.01 or round(amount, 2) != amount:
        raise ValueError("Give the amount in rupees.")
    if paid_before is not None and round(paid_before, 2) != found["paid"]:
        raise ValueError("Another payment was recorded just now. Look at the new total first.")
    if amount > found["left"] and not above_owed:
        raise ValueError(f"That is more than the ₹{found['left']:,.2f} still owed. Confirm it if it is right.")
    try:
        day = date.fromisoformat(paid_on)
    except ValueError:
        raise ValueError("Give the day it was paid.")
    today, booked = store.clock().astimezone(IST).date(), datetime.fromisoformat(store.trip(load_id)["created_at"]).astimezone(IST).date()
    if not booked <= day <= today:
        raise ValueError("The day must be between the booking and today.")
    note, above = _short(note, "a note"), amount > found["left"]
    payment_id = store.next_id("PAY")
    store.insert("payments", id=payment_id, load_id=load_id, line=line, amount=amount, paid_on=day.isoformat(), note=note, above_owed=int(above),
                 entered_by=(store.actor or {}).get("name", "the broker"), created_at=store.now())
    store.event(load_id, "payment_recorded", payment_id=payment_id, line=line, amount=amount, paid_on=day.isoformat(), above_owed=above, note=note)
    return payment_id


def remove(store, load_id: str, payment_id: str, why: str):
    entry = store.row("SELECT * FROM payments WHERE id=? AND load_id=? AND removed_at IS NULL", payment_id, load_id)
    if not entry:
        raise ValueError("That payment is not there any more.")
    why = _short(why, "why this payment is wrong", needed=True)
    store.update("payments", "id", payment_id, removed_by=(store.actor or {}).get("name", "the broker"), removed_at=store.now(), removed_why=why)
    store.event(load_id, "payment_removed", payment_id=payment_id, line=entry["line"], amount=entry["amount"], note=why)
