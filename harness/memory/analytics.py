"""Figures from the broker's own saved loads. Plain sums and medians, never made by a model, each with the number of loads behind it."""
from datetime import date, datetime, time, timedelta, timezone
from statistics import median
from typing import Optional

from ..domain.schemas import LoadStatus
from ..domain.stages import AFTER, TRIP
from ..policy.limits import IST, Limits
from . import money, proofs
from .directory import place_key

ENOUGH = 3  # loads behind an average, a lane or a transporter, before it is shown


def _bounds(since: Optional[date], until: Optional[date]) -> tuple[str, str]:
    start = lambda d: datetime.combine(d, time.min, IST).astimezone(timezone.utc).isoformat(timespec="seconds")
    return start(since) if since else "", start(until + timedelta(days=1)) if until else "9999"


def _typical(minutes: list[float]) -> dict:
    return {"loads": len(minutes), "minutes": round(median(minutes)) if len(minutes) >= ENOUGH else None}


def _group(rows: list[dict], key, name) -> dict:
    """Best by total margin. Groups with too few loads are only counted."""
    groups: dict = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r)
    shown = [{"name": name(g[-1]), "loads": len(g), "revenue": sum(r["revenue"] for r in g), "margin": sum(r["revenue"] - r["cost"] for r in g)} for g in groups.values() if len(g) >= ENOUGH]
    return {"best": sorted(shown, key=lambda g: -g["margin"])[:5], "too_few": sum(len(g) < ENOUGH for g in groups.values())}


def figures(store, limits: Limits, since: Optional[date] = None, until: Optional[date] = None) -> dict:
    """The dates choose loads by the day the enquiry came. What is owed is always as it stands now, on every load that is not closed."""
    if since and until and since > until:
        raise ValueError("The first day must be before the last day.")
    loads = store.rows("SELECT * FROM loads WHERE created_at>=? AND created_at<? ORDER BY rowid", *_bounds(since, until))
    minutes = lambda a, b: (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 60
    stages, first_price, to_booking, booked = {}, [], [], []
    for l in loads:
        stages[l["status"]] = stages.get(l["status"], 0) + 1
        priced = store.row("SELECT MIN(m.created_at) AS at FROM quotes q JOIN messages m ON m.id=q.message_id WHERE q.load_id=?", l["id"])["at"]
        if priced:
            first_price.append(minutes(l["created_at"], priced))
        trip = store.trip(l["id"])
        if trip and l["status"] != LoadStatus.CANCELLED.value:
            to_booking.append(minutes(l["created_at"], trip["created_at"]))
            booked.append({**l, "transporter_id": trip["transporter_id"], "revenue": trip["customer_rate"], "cost": trip["amount"] + (trip["terms"].get("charges") or 0)})
    revenue, cost = sum(b["revenue"] for b in booked), sum(b["cost"] for b in booked)

    def carrier(r):
        c = store.contact(r["transporter_id"])
        return c["business_name"] or c["contact_name"]
    order = [s.value for s in LoadStatus]
    return {
        "enough": ENOUGH, "loads": len(loads), "stages": [{"status": s, "loads": stages[s]} for s in order if s in stages],
        "booked": len(booked), "closed": stages.get(LoadStatus.CLOSED.value, 0), "cancelled": stages.get(LoadStatus.CANCELLED.value, 0),
        "revenue": revenue, "cost": cost, "margin": revenue - cost, "margin_pct": round((revenue - cost) / revenue * 100, 1) if len(booked) >= ENOUGH and revenue else None,
        "first_price": _typical(first_price), "to_booking": _typical(to_booking),
        "lanes": _group(booked, lambda r: (place_key(r["origin"]), place_key(r["destination"])), lambda r: f"{r['origin']} to {r['destination']}"),
        "transporters": _group(booked, lambda r: r["transporter_id"], carrier), "now": _now(store, limits)}


def _now(store, limits: Limits) -> dict:
    owed = {side: {"due": 0.0, "later": 0.0, "loads": 0} for side in ("shippers", "transporters")}
    missing = deciding = 0
    for l in store.rows(f"SELECT * FROM loads WHERE status IN ({','.join('?' * len({*TRIP, *AFTER}))})", *{*TRIP, *AFTER}):
        if l["status"] == TRIP[-1]:
            waiting = bool(proofs.in_review(store, l["id"]))
            deciding, missing = deciding + waiting, missing + (not waiting)
        found = money.lines(store, l, limits)
        for side, mine in (("shippers", [x for x in found if x["line"] == "shipper"]), ("transporters", [x for x in found if x["line"] != "shipper"])):
            for x in mine:
                owed[side]["due" if x["status"] == "due" else "later"] += x["left"]
            owed[side]["loads"] += any(x["left"] for x in mine)
    return {**owed, "receipt_missing": missing, "receipt_to_decide": deciding}
