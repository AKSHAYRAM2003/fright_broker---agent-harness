"""The broker's private transporter list and lane matching."""
import re

from ..domain.schemas import Transporter
from .store import normalize_phone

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


def _checked(name: str, lanes: list[str], contact: str) -> dict:
    name, lanes = name.strip(), [lane.strip() for lane in lanes if lane.strip()]
    if not name:
        raise ValueError("Give the transporter a name.")
    if not lanes or any(len([p for p in lane.split("-") if p.strip()]) != 2 for lane in lanes):
        raise ValueError("Write routes as FROM-TO, for example BLR-BHW.")
    return {"business_name": name, "contact_name": contact.strip() or name, "lanes": lanes}


def add_transporter(store, phone: str, name: str, lanes: list[str], contact: str = "") -> str:
    """The broker adds someone they trust. A number that already wrote as a shipper cannot be changed here."""
    phone, values = normalize_phone(phone), _checked(name, lanes, contact)
    if not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
        raise ValueError("Give a full phone number.")
    with store.tx():
        if store.row("SELECT 1 FROM contacts WHERE phone=seal(?)", phone):
            raise ValueError("That number is already in the directory.")
        id_ = store.next_id("TR_")
        store.insert("contacts", id=id_, kind="transporter", phone=phone, verified=1, **values)
        store.event(None, "transporter_added", transporter_id=id_)
    return id_


def edit_transporter(store, id_: str, name: str, lanes: list[str], contact: str, active: bool) -> bool:
    """The phone number stays: it decides who a message is from. A paused transporter is not asked for rates."""
    values = _checked(name, lanes, contact)
    with store.tx():
        if not store.row("SELECT 1 FROM contacts WHERE id=? AND kind='transporter' AND deleted_at IS NULL", id_):
            return False
        store.update("contacts", "id", id_, verified=int(active), **values)
        store.event(None, "transporter_changed", transporter_id=id_, active=active)
    return True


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


def place_key(place: str) -> str:
    """The same key for different spellings of a known place: Peenya, Whitefield and Bangalore are all 'blr'."""
    name = (place or "").lower()
    for key, names in _ALIASES.items():
        if any(len(n) > 3 and n in name for n in names):
            return key
    return name.split(",")[0].strip()
