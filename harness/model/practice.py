"""A stand-in agent with a few fixed rules, so the whole app can be tried without a key or any cost. It is not AI.

It understands simple English enquiries and prices only. It works through the same tools, checks and approvals as a real model.
"""
import json
import re

from ..sensors.numbers import money_amounts
from .base import Reply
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


def _plan(update: dict):
    state = update["state"]
    for e in update["events"]:
        if e["kind"] == "message":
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
        return False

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
