"""What this broker's own finished work says about a lane and a transporter. Computed from saved records, never written by the model."""
from statistics import median
from typing import Optional

from .directory import place_key


def route_prices(store, load: dict) -> Optional[dict]:
    """Total prices transporters gave on earlier loads with the same route and vehicle."""
    if not (load["origin"] and load["destination"] and load["vehicle"]):
        return None
    route = (place_key(load["origin"]), place_key(load["destination"]))
    rows = store.rows("SELECT q.amount + q.charges AS total, l.origin, l.destination FROM quotes q JOIN loads l ON l.id=q.load_id "
                      "WHERE l.id!=? AND l.vehicle=? AND q.status!='superseded' ORDER BY q.rowid DESC LIMIT 500", load["id"], load["vehicle"])
    totals = [r["total"] for r in rows if (place_key(r["origin"]), place_key(r["destination"])) == route][:20]
    return {"quotes": len(totals), "lowest": min(totals), "usual": median(totals), "highest": max(totals)} if totals else None


def transporter_record(store, transporter_id: str, load_id: str) -> dict:
    """How this transporter behaved on earlier loads."""
    count = lambda sql: store.row(f"SELECT COUNT(DISTINCT load_id) AS n FROM {sql} AND load_id!=?", transporter_id, load_id)["n"]
    return {"asked": count("messages WHERE contact_id=? AND direction='out' AND kind!='opener' AND status NOT IN ('cancelled','failed')"),
            "replied": count("messages WHERE contact_id=? AND direction='in' AND load_id IS NOT NULL"),
            "quoted": count("quotes WHERE transporter_id=?"), "booked": count("quotes WHERE status='booked' AND transporter_id=?")}
