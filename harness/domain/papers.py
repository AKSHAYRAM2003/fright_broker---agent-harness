"""Which vehicle and driver details a trip needs, and when papers are good enough to carry it. No override exists for an expired paper."""
import re
from datetime import date
from typing import Mapping, Optional

from .compliance import VEHICLE_CAPACITY_LIMITS_TONNES
from .schemas import VehicleCategory

VEHICLE_PAPERS = {"fitness": "Fitness (RC)", "insurance": "Insurance", "permit": "Permit", "puc": "PUC"}
PAPERS = {**VEHICLE_PAPERS, "licence": "Driving licence"}
NEEDED = {"vehicle_number": "Vehicle number", "driver_name": "Driver's name", "driver_phone": "Driver's phone", **PAPERS}

STATES = ("AN AP AR AS BR CG CH DD DL DN GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ NL OD OR PB PY RJ SK TG TN TR TS UA UK UP WB").split()
PLATE = re.compile(rf"\b({'|'.join(STATES)})[\s.-]*(\d{{1,2}})[\s.-]*([A-Z](?:[\s.-]?[A-Z]){{0,2}})[\s.-]*(\d{{4}})\b", re.I)
BH_PLATE = re.compile(r"\b(\d{2})[\s.-]*(BH)[\s.-]*(\d{4})[\s.-]*([A-HJ-NP-Z]{1,2})\b", re.I)


def plate_key(text: str) -> Optional[str]:
    """One spelling for one vehicle: ka-1-ab-1234 and KA01AB1234 are the same. None if it is not a registration number."""
    if m := PLATE.fullmatch(text.strip()):
        return re.sub(r"[\s.-]", "", f"{m[1]}{int(m[2]):02d}{m[3]}{m[4]}").upper()
    if m := BH_PLATE.fullmatch(text.strip()):
        return "".join(m.groups()).upper()
    return None


def valid_plate(text: str) -> bool:
    return plate_key(text) is not None


def day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def problems(values: Mapping, today: date, until: Optional[date] = None, weight: Optional[float] = None, vehicle: Optional[str] = None) -> list[str]:
    """Why this vehicle and driver may not take the trip. `until` is the last day known to be needed. Missing details are not listed here."""
    found, last = [], max(today, until or today)
    for name, label in PAPERS.items():
        expiry = values.get(name)
        if expiry and expiry < today:
            found.append(f"{label} expired on {day(expiry)}.")
        elif expiry and expiry < last:
            found.append(f"{label} expires on {day(expiry)}, before the trip ends ({day(last)}).")
    limit = VEHICLE_CAPACITY_LIMITS_TONNES.get(VehicleCategory(vehicle)) if vehicle else None
    if weight and limit and weight > limit:
        found.append(f"{weight:g} tonnes is too heavy for this truck type (limit {limit:g}).")
    return found
