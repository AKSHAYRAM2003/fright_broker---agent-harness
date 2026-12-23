"""The broker's private transporter list and lane matching."""
from ..domain.schemas import Transporter

SEED = [
    ("TR_01", "Sharma Road Carriers", "Ramesh Sharma", "+919845012345", ["BLR-BHW", "BLR-PUN", "BLR-MUM", "Bengaluru-Mumbai"], 4.8),
    ("TR_02", "Sri Balaji Roadlines", "Venkatesh Babu", "+919886023456", ["BLR-HYD", "BLR-MAA", "BLR-HUB", "Bengaluru-Hubballi"], 4.6),
    ("TR_03", "Karnataka-Maharashtra Freightways", "Sunil Patil", "+919448034567", ["BLR-BHW", "BLR-PUN", "HUB-BHW", "Peenya-Pune"], 4.5),
    ("TR_04", "South-North Express Transport", "Harish Yadav", "+919916045678", ["BLR-DEL", "BLR-JAI", "BLR-BHW"], 4.2),
]


def seed_transporters(store) -> None:
    """Demo directory. Safe to call again."""
    with store.tx():
        for id_, business, contact, phone, lanes, score in SEED:
            if not store.contact(id_):
                store.insert("contacts", id=id_, kind="transporter", phone=phone, business_name=business, contact_name=contact,
                             lanes=lanes, reliability=score, verified=1)


def as_transporter(row: dict) -> Transporter:
    return Transporter(id=row["id"], tenant_id="", business_name=row["business_name"], contact_name=row["contact_name"],
                       phone_number=row["phone"], preferred_lanes=row["lanes"], reliability_score=row["reliability"], is_verified=bool(row["verified"]))


_ALIASES = {
    "blr": ("blr", "bengaluru", "bangalore", "peenya", "whitefield"), "bengaluru": ("bengaluru", "bangalore", "blr"),
    "bhw": ("bhw", "bhiwandi", "mumbai"), "mum": ("mum", "mumbai"), "pun": ("pun", "pune"), "hyd": ("hyd", "hyderabad"),
    "hub": ("hub", "hubli", "hubballi"), "hubballi": ("hubballi", "hubli"), "del": ("del", "delhi"),
    "maa": ("maa", "chennai"), "jai": ("jai", "jaipur"),
}


def serves_lane(lanes: list[str], origin: str, destination: str) -> bool:
    def match(code: str, place: str) -> bool:
        return any(alias in place.lower() for alias in _ALIASES.get(code, (code,)))
    parts = (lane.lower().split("-") for lane in lanes)
    return any(len(p) == 2 and match(p[0], origin) and match(p[1], destination) for p in parts)
