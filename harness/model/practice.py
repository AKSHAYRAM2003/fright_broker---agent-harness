"""A stand-in agent with a few fixed rules, so the whole app can be tried without a key or any cost. It is not AI.

It understands simple English enquiries and prices only. It works through the same tools, checks and approvals as a real model.
"""
import json
import re

from ..domain.papers import PAPERS
from ..sensors.documents import dates, paper_dates, plates, reports
from ..sensors.numbers import money_amounts
from . import practice_receipt
from .base import Reading, Reply
from .scripted import call

VEHICLES = [("mxl", "CONTAINER_32_MXL"), ("sxl", "CONTAINER_32_SXL"), ("taurus", "HCV_10W_TAURUS"), ("10 wheeler", "HCV_10W_TAURUS"), ("10-wheeler", "HCV_10W_TAURUS"),
            ("multi axle", "HCV_MULTI_AXLE"), ("multi-axle", "HCV_MULTI_AXLE"), ("6 wheeler", "MCV_6W"), ("40ft", "CONTAINER_40_HQ"), ("tata ace", "LCV_SMALL")]
ASK = {"origin": "the pickup place", "destination": "the delivery place", "weight_tonnes": "the weight in tonnes", "vehicle": "which truck you need"}


def details(text: str) -> dict:
    found, low = {}, text.lower()
    if m := re.search(r"([A-Za-z]{3,})\s+to\s+([A-Za-z]{3,})", text):
        found |= {"origin": m[1].title(), "destination": m[2].title()}
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:mt|tons?|tonnes?)\b", low):
        found["weight_tonnes"] = float(m[1])
    if vehicle := next((v for word, v in VEHICLES if word in low), None):
        found["vehicle"] = vehicle
    if len(rates := money_amounts(text)) == 1:
        found["shipper_rate"] = rates.pop()
    return found


def tolls(text: str) -> dict:
    if "toll" not in text.lower():
        return {}
    return {"tolls_included": not re.search(r"toll\w*\s+extra|extra\s+toll|not included|without toll", text.lower())}


def _offer_best():
    best = ((yield call("compare_quotes")).get("cheapest_first") or [None])[0]
    if best and best["margin"] is None:
        yield call("escalate_to_broker", reason="There is a price from a transporter, but the shipper has not given a rate. Ask the shipper for one.")
    elif best:
        yield call("book_transporter", quote_id=best["quote_id"])


def _from_shipper(e, state):
    found, gaps = details(e["message_text"]), state["missing"]
    if found and state["status"] in ("INQUIRY_RECEIVED", "INQUIRY_INCOMPLETE"):
        saved = yield call("record_load_details", message_id=e["message_id"], **found)
        if not saved["ok"]:
            yield call("escalate_to_broker", reason=f"The shipper's message needs you: {saved['error']}")
            return
        gaps = saved["missing"]
    if gaps:
        yield call("ask_shipper", text=f"Namaste ji, please tell us {' and '.join(ASK[g] for g in gaps)}.")
    elif not state["transporters_asked"]:
        near = [t["id"] for t in (yield call("find_transporters"))["transporters"] if t["serves_this_lane"]]
        if not near:
            yield call("escalate_to_broker", reason="No transporter in your list serves this route. Add one, then send me a message on this load.")
            return
        asked = yield call("send_rate_request", transporter_ids=near[:5])
        if not asked["ok"]:
            yield call("escalate_to_broker", reason=f"I could not ask for rates: {asked['error']}")
            return
        yield call("schedule_follow_up", minutes=30, reason="Chase transporters who have not replied")
    elif any(q["status"] == "open" for q in state["quotes"]):
        yield from _offer_best()


def _from_transporter(e, state):
    prices = money_amounts(e["message_text"])
    if len(prices) != 1:
        yield call("follow_up_transporter", transporter_id=e["from"], text="Namaste ji, please share your total rate for this load in full digits.")
        return
    saved = yield call("record_quote", message_id=e["message_id"], amount=prices.pop(), **tolls(e["message_text"]))
    if saved["ok"]:
        yield from _offer_best()
    else:
        yield call("escalate_to_broker", reason=f"A transporter's reply needs you: {saved['error']}")


SHORT = {"vehicle_number": "vehicle number", "driver_name": "driver's name", "driver_phone": "driver's phone", "fitness": "fitness expiry date", "insurance": "insurance expiry date",
         "permit": "permit expiry date", "puc": "PUC expiry date", "licence": "driving licence expiry date"}
TRIP_QUESTIONS = {"DRIVER_ASSIGNED": "Namaste ji, is the truck loaded?", "LOADING_COMPLETED": "Namaste ji, has the truck left?", "IN_TRANSIT": "Namaste ji, any update on the trip? Is it delivered?"}


def trip_details(text: str) -> dict:
    """Reads "KA01AB1234, driver Raju 98860 55555, insurance 15 Mar 2027 ..."."""
    found = {}
    if len(seen := plates(text)) == 1:
        found["vehicle_number"] = seen.pop()
    if m := re.search(r"\bdriver(?:'s)?(?:\s+name)?(?:\s+is)?[\s:]+(?!phone|name|number|mobile|licen)([A-Za-z]{2,}(?:\s+(?!phone|mobile|number|is|and)[A-Za-z]{2,})?)", text, re.I):
        found["driver_name"] = m[1]
    if "[phone hidden]" in text:
        found["driver_phone"] = True
    return found | {paper: max(days).isoformat() for paper, days in paper_dates(text).items() if days}


def _ask_for_details(carrier: str, needed: list, unclear: bool = False):
    text = f"Namaste ji, please send the {', '.join(SHORT[f] for f in needed)}." + (" Please write the month as a word, like 5 June." if unclear else "")
    yield call("follow_up_transporter", transporter_id=carrier, text=text)


def _go_on(trip: dict):
    """The next step while no driver is assigned."""
    if trip["problems"]:
        yield call("follow_up_transporter", transporter_id=trip["transporter_id"], text="Namaste ji, these papers are not valid for the trip. Please send renewed papers, or another vehicle or driver.")
        yield call("escalate_to_broker", reason=" ".join(trip["problems"]))
    elif trip["still_needed"]:
        yield from _ask_for_details(trip["transporter_id"], trip["still_needed"])
    else:
        card = yield call("assign_driver")
        if not card["ok"]:
            yield call("escalate_to_broker", reason=f"The vehicle and driver could not be put forward: {card['error']}")


RECEIPT = "Namaste ji, please send a clear photo of the signed and stamped delivery receipt."


def _on_trip(e: dict, state: dict):
    trip, text = state["trip"], e.get("message_text", "")
    if e["kind"] == "receipt_needed" or e["kind"] == "trip_due" and state["status"] == "DELIVERED":
        again = "The last photo cannot be used. " if e.get("why_the_last_one_was_refused") else ""
        sent = yield call("follow_up_transporter", transporter_id=trip["transporter_id"], text=RECEIPT.replace("please", again + "Please") if again else RECEIPT)
        if not sent["ok"]:
            yield call("escalate_to_broker", reason=f"I could not ask for the delivery receipt: {sent['error']}")
        return
    if e["kind"] == "message" and e.get("source") == "photo, written down by AI" and "receipt" in trip:
        return  # the app has judged it already
    if e["kind"] == "message" and e["sender_type"] == "shipper":
        yield call("escalate_to_broker", reason=f"The shipper wrote about this trip ({e['message_id']}). Please answer them.")
    elif e["kind"] == "message":
        news = [s for s in ("loaded", "on_the_way", "delivered") if reports(text, s)]
        for stage in news:
            saved = yield call("record_trip_stage", message_id=e["message_id"], stage=stage)
            if not saved["ok"]:
                if "The broker has been told" not in saved["error"]:
                    yield call("escalate_to_broker", reason=f"The transporter reported “{stage.replace('_', ' ')}” ({e['message_id']}), but: {saved['error']}")
            elif stage == "delivered" and "source" not in e:
                yield call("follow_up_transporter", transporter_id=trip["transporter_id"], text=RECEIPT)
        found = trip_details(text)
        if state["status"] != "BOOKED":
            if not news:
                yield call("escalate_to_broker", reason=f"The transporter wrote about this trip ({e['message_id']}). I am the practice agent and could not use it.")
            return
        if found:
            saved = yield call("record_trip_details", message_id=e["message_id"], **found)
            if saved["ok"]:
                trip = (yield call("get_load"))["load"]["trip"]
        if dates(text)[1]:
            yield from _ask_for_details(trip["transporter_id"], [f for f in trip["still_needed"] if f in PAPERS] or ["vehicle_number"], unclear=True)
        elif found or not news:
            yield from _go_on(trip)
    elif e["kind"] == "trip_due" and state["status"] in TRIP_QUESTIONS:
        yield call("follow_up_transporter", transporter_id=trip["transporter_id"], text=TRIP_QUESTIONS[state["status"]])
    elif e["kind"] in ("trip_due", "trip_details_changed", "approval_expired") and state["status"] == "BOOKED":
        yield from _go_on(trip)
    elif e["kind"] == "broker_decision" and e["decision"] == "rejected":
        yield call("follow_up_transporter", transporter_id=trip["transporter_id"], text="Namaste ji, please send another vehicle or driver for this load.")
    elif e["kind"] == "broker_message":
        yield call("escalate_to_broker", reason="I am the practice agent and cannot follow instructions. A real AI model can.")


def _plan(update: dict):
    state = update["state"]
    for e in update["events"]:
        if state.get("trip"):
            yield from _on_trip(e, state)
        elif e["kind"] == "message":
            yield from (_from_shipper if e["sender_type"] == "shipper" else _from_transporter)(e, state)
        elif e["kind"] == "timer":
            for t in state["transporters_asked"]:
                if not t["replied"]:
                    yield call("follow_up_transporter", transporter_id=t["id"], text="Namaste ji, any update on the rate for this load?")
        elif e["kind"] == "prices_due":
            yield from _offer_best()
        elif e["kind"] == "broker_decision" and e["decision"] == "rejected":
            if any(q["status"] == "open" for q in state["quotes"]):
                yield from _offer_best()
            else:
                yield call("escalate_to_broker", reason="You rejected the only price. I am waiting for another transporter to reply.")
        elif e["kind"] == "broker_message":
            if not state["missing"] and not state["transporters_asked"]:
                yield from _from_shipper({"message_text": ""}, state)
            else:
                yield call("escalate_to_broker", reason="I am the practice agent and cannot follow instructions. A real AI model can.")


class PracticeModel:
    name = "practice"

    def can_read(self, kind) -> bool:
        return kind == "image"

    def read(self, media, attempt=0) -> Reading:
        """Only the pretend receipts of the practice app."""
        return Reading(practice_receipt.read(media.content) or "UNREADABLE", 0, model=self.name)

    def complete(self, messages, tools) -> Reply:
        """Replays its plan for the latest update, feeding in the results so far, to find the next step."""
        at = max(i for i, m in enumerate(messages) if m["role"] == "user")
        plan, step = _plan(json.loads(messages[at]["content"])), None
        try:
            step = next(plan)
            for m in messages[at + 1:]:
                if m["role"] == "tool":
                    step = plan.send(json.loads(m["content"]))
        except StopIteration:
            return Reply({"role": "assistant", "content": "Waiting."}, 0, model=self.name)
        return Reply({"role": "assistant", "content": None, "tool_calls": [
            {"id": f"practice_{len(messages)}", "type": "function", "function": {"name": step["tool"], "arguments": json.dumps(step["args"])}}]}, 0, model=self.name)
