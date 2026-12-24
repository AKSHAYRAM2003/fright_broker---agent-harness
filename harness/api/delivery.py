"""The dashboard's addresses for the receipt, payments, closing and the figures. The app never pays anyone: it only saves what a person says was paid."""
from datetime import date
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from ..domain.stages import TRIP
from ..memory import analytics, trips
from ..model import practice_receipt
from ..policy.limits import IST
from ..runtime import delivery


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class Accept(Strict):
    message_id: Optional[str] = Field(None, max_length=40)
    note: str = Field(max_length=300)
    damage_seen: list[str] = Field([], max_length=200)


class AskAgain(Strict):
    message_id: str = Field(max_length=40)
    note: str = Field("", max_length=300)


class Payment(Strict):
    line: Literal["advance", "balance", "shipper"]
    amount: float = Field(gt=0, le=100_000_000, allow_inf_nan=False)
    paid_on: str = Field(max_length=10)
    note: str = Field("", max_length=120)
    paid_before: float = Field(description="What was shown as already paid, so two people cannot record the same payment")
    above_owed: bool = False


class Why(Strict):
    note: str = Field(max_length=300)


class PracticeReceipt(Strict):
    kind: Literal["clean", "damaged", "unclear"]


def add_routes(api, desk, person, limits, practice: bool):
    @api.post("/loads/{load_id}/receipt/accept")
    def accept(load_id: str, b: Accept, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            delivery.accept(h, load_id, b.message_id, b.note, b.damage_seen)
        return {"ok": True}

    @api.post("/loads/{load_id}/receipt/again")
    def again(load_id: str, b: AskAgain, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            delivery.ask_again(h, load_id, b.message_id, b.note)
        return {"ok": True}

    @api.post("/loads/{load_id}/payments")
    def pay(load_id: str, b: Payment, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            delivery.pay(h, load_id, **b.model_dump())
        return {"ok": True}

    @api.post("/loads/{load_id}/payments/{payment_id}/remove")
    def unpay(load_id: str, payment_id: str, b: Why, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            delivery.unpay(h, load_id, payment_id, b.note)
        return {"ok": True}

    @api.post("/loads/{load_id}/close")
    def close(load_id: str, b: Why, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            delivery.close(h, load_id, b.note)
        return {"ok": True}

    @api.get("/analytics")
    def figures(since: Optional[date] = None, until: Optional[date] = None, user=Depends(person)):
        with desk(user) as h:
            return analytics.figures(h.store, limits, since, until)

    @api.post("/loads/{load_id}/practice-receipt")
    def practice_photo(load_id: str, b: PracticeReceipt, user=Depends(person)):
        """Pretends the transporter sent a photo of the receipt. Only in practice mode."""
        if not practice:
            raise HTTPException(404, "This is only for practice.")
        with desk(user, load_id, changes=True) as h:
            load, trip = h.store.load(load_id), h.store.trip(load_id)
            if load["status"] != TRIP[-1]:
                raise ValueError("This load is not waiting for a delivery receipt.")
            today = h.clock().astimezone(IST)
            photo = practice_receipt.make(b.kind, load, trips.values(h.store, load_id).get("vehicle_number", ""), f"{today.day} {today:%b %Y}")
            h.receive(h.store.contact(trip["transporter_id"])["phone"], "", media=photo)
        return {"ok": True}
