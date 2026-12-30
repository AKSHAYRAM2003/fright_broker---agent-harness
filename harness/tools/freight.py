"""The freight tools. Business rules live here and in domain/, never only in the prompt."""
from datetime import datetime, timedelta
from typing import Optional

from pydantic import Field

from ..channels import templates
from ..domain.compliance import VEHICLE_CAPACITY_LIMITS_TONNES
from ..domain.financial import FinancialGuardrail
from ..domain.schemas import LoadStatus, Quote, VehicleCategory
from ..domain.sourcing import RFQAgent, VEHICLE_DISPLAY_NAMES
from ..domain.stages import AFTER, BEFORE_SOURCING, IN_PROGRESS, OPEN, SOURCING, move
from ..memory.directory import serves_lane
from ..memory.trips import for_model
from ..policy.limits import IST
from ..memory.history import route_prices, transporter_record
from ..runtime.window import had_not_seen
from ..sensors.leaks import outbound_problems
from ..sensors.numbers import money_amounts, redact_phones
from ..sensors.proof import about_payment
from .registry import Args, Context, Proposal, Tool, ToolError

REQUIRED = ("origin", "destination", "weight_tonnes", "vehicle")
HIGH_MARGIN_PCT = 30
NAMES = {"image": "photo", "voice": "voice note"}
ENOUGH_PAST_QUOTES, FAR_ABOVE, FAR_BELOW = 3, 1.25, 0.6  # when a price is unusual for the route


# --- helpers ----------------------------------------------------------------
def rupees(n: float) -> str:
    """Indian digit grouping: 1,25,000."""
    whole = f"{n:.2f}".removesuffix(".00")
    digits, _, paise = whole.partition(".")
    head, tail = digits[:-3], digits[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"₹{tail}" + (f".{paise}" if paise else "")


def need_stage(ctx: Context, allowed: set[str], what: str):
    if ctx.load["status"] not in allowed:
        raise ToolError(f"Cannot {what} while the load is {ctx.load['status']}.")


def inbound(ctx: Context, message_id: str, kind: str) -> dict:
    m = ctx.store.message(message_id)
    if not m or m["load_id"] != ctx.load_id or m["direction"] != "in":
        raise ToolError(f"{message_id} is not a message received on this load.")
    if ctx.store.contact(m["contact_id"])["kind"] != kind:
        raise ToolError(f"{message_id} was not sent by a {kind}.")
    return m


def grounded_rate(ctx: Context, message: dict, amount: float):
    seen = ctx.store.evidence(message)
    if seen.per_tonne:
        raise ToolError("That message gives a per-tonne rate. Ask for the total freight for this load.")
    if amount in seen.unclear:
        raise ToolError(f"The two readings of {message['id']} do not agree on {amount:g}. Ask them to type the full amount in digits.")
    if amount not in seen.money:
        raise ToolError(f"{amount:g} is not written in {message['id']}. Never guess a price; ask them to send the full amount in digits.")


def heard_by_ai(ctx: Context, message_id: str) -> str:
    media = ctx.store.media(message_id)
    return f" ({NAMES[media['kind']]}, read by AI)" if media else ""


def secrets(ctx: Context) -> list[float]:
    return [a for a in [ctx.load["customer_rate"], *(q["amount"] for q in ctx.store.quotes(ctx.load_id))] if a]


def other_names(ctx: Context, contact_id: str) -> list[str]:
    on_load = [ctx.load["shipper_id"], *ctx.store.asked_transporters(ctx.load_id)]
    contacts = [ctx.store.contact(c) for c in on_load if c != contact_id]
    return [n for c in contacts for n in (c["business_name"], c["contact_name"]) if n]


def send_automatic(ctx: Context, contact_id: str, text: str) -> dict:
    """Free-text messages sent without approval: checked, limited and held at night."""
    problems = outbound_problems(text, secrets(ctx), other_names(ctx, contact_id))
    if ctx.store.trip(ctx.load_id) and about_payment(text):
        problems.append("is about payment, which only the broker may discuss")
    if problems:
        raise ToolError("Message not sent: it " + "; it ".join(problems) + ".")
    last_in = ctx.store.last_inbound(ctx.load_id, contact_id)
    since = ctx.store.rows("SELECT * FROM messages WHERE load_id=? AND contact_id=? AND direction='out' AND kind='chat' AND seq>?",
                           ctx.load_id, contact_id, last_in["seq"] if last_in else 0)
    if any(m["text"].strip() == text.strip() for m in since):
        raise ToolError("You already sent exactly this and they have not replied.")
    if len(since) >= ctx.limits.unanswered_messages:
        ctx.store.alert(ctx.load_id, "no_reply", f"{contact_id} has not replied to {len(since)} messages. A phone call may help.")
        raise ToolError("They have not replied to your last messages. The broker has been told; do not write to them again until they reply.")
    return queue_automatic(ctx, contact_id, text, "chat")


def queue_automatic(ctx: Context, contact_id: str, text: str, kind: str, template: Optional[dict] = None) -> dict:
    if ctx.store.contact(contact_id)["opted_out"]:
        raise ToolError(f"{contact_id} asked not to be contacted on WhatsApp. The broker knows; do not write to them.")
    now = ctx.store.clock()
    at = ctx.limits.send_time(now)
    message_id = ctx.store.queue_message(ctx.load_id, contact_id, text, kind, at.isoformat(timespec="seconds"), template)
    return {"message_id": message_id, "status": "sending now" if at == now else "it is night; will be sent at 8am IST"}


def missing(load: dict) -> list[str]:
    return [f for f in REQUIRED if load[f] is None]


def route(load: dict) -> str:
    return f"{load['origin']} ➔ {load['destination']}"


def margin(ctx: Context, quote: dict, amount: Optional[float] = None, customer_rate: Optional[float] = None) -> Optional[dict]:
    customer_rate = customer_rate or ctx.load["customer_rate"]
    if not customer_rate:
        return None
    return FinancialGuardrail.evaluate_margin(customer_rate, amount or quote["amount"], quote["charges"])


def snapshot(store, load_id: str) -> dict:
    """What the model is told about the load. No phone numbers."""
    load = store.load(load_id)
    asked = store.asked_transporters(load_id)
    timer = store.row("SELECT * FROM wakeups WHERE load_id=? AND kind='timer' AND status='pending'", load_id)
    return {
        **{k: load[k] for k in ("id", "status", "shipper_id", "origin", "destination", "weight_tonnes", "vehicle", "material", "pickup", "customer_rate", "rate_basis")},
        "missing": missing(load),
        "broker_notes": [redact_phones(n["text"]) for n in store.notes()],
        "transporters_asked": [{"id": t, "replied": bool(store.last_inbound(load_id, t))} for t in asked],
        "quotes": [{k: q[k] for k in ("id", "transporter_id", "amount", "charges", "tolls_included", "status")} for q in store.quotes(load_id)],
        "waiting_for_broker": [{"approval_id": a["id"], "tool": a["tool"], "args": a["args"]}
                               for a in store.rows("SELECT * FROM approvals WHERE load_id=? AND status='pending'", load_id)],
        **({"reminder": {"at": datetime.fromisoformat(timer["due_at"]).astimezone(IST).strftime("%a %d %b, %I:%M %p"), "reason": timer["data"]["reason"]}} if timer else {}),
        **for_model(store, load),
    }


# --- automatic tools --------------------------------------------------------
class NoArgs(Args):
    pass


def get_load(ctx: Context, a: NoArgs):
    return {"load": snapshot(ctx.store, ctx.load_id)}


class LoadDetails(Args):
    message_id: str = Field(description="The shipper message these details come from, e.g. M1")
    origin: Optional[str] = Field(None, min_length=2, max_length=80, description="Pickup place in English letters")
    destination: Optional[str] = Field(None, min_length=2, max_length=80, description="Delivery place in English letters")
    weight_tonnes: Optional[float] = Field(None, gt=0, le=60)
    vehicle: Optional[VehicleCategory] = None
    material: Optional[str] = Field(None, max_length=80)
    pickup: Optional[str] = Field(None, max_length=60, description="Loading day and time, e.g. '6 Jan, 2 PM'. No year.")
    shipper_rate: Optional[float] = Field(None, gt=0, description="Total freight the shipper offers in rupees, only if the message states it")


def record_load_details(ctx: Context, a: LoadDetails):
    need_stage(ctx, OPEN, "change load details")
    m = inbound(ctx, a.message_id, "shipper")
    values = a.model_dump(exclude={"message_id", "shipper_rate"}, exclude_none=True, mode="json")
    if not values and a.shipper_rate is None:
        raise ToolError("Give at least one detail.")
    load = ctx.load
    if load["status"] in SOURCING and any(load[k] != v for k, v in values.items()):
        raise ToolError("Transporters already have the old details. Escalate to the broker instead of changing them.")
    for name in ("origin", "destination", "material", "pickup"):
        if values.get(name) and outbound_problems(values[name]):
            raise ToolError(f"{name} goes to transporters, so it cannot contain prices, phone numbers or long numbers.")
    if a.weight_tonnes is not None and not {a.weight_tonnes, a.weight_tonnes * 1000} & ctx.store.evidence(m).numbers:
        raise ToolError(f"A weight of {a.weight_tonnes:g} tonnes is not written in {m['id']}. Ask the shipper.")
    after = {**load, **values}
    if after["vehicle"] and after["weight_tonnes"]:
        limit = VEHICLE_CAPACITY_LIMITS_TONNES[VehicleCategory(after["vehicle"])]
        if after["weight_tonnes"] > limit:
            raise ToolError(f"{after['weight_tonnes']:g} tonnes is too heavy for {after['vehicle']} (limit {limit:g}). Ask the shipper which is right.")
    if a.shipper_rate is not None:
        grounded_rate(ctx, m, a.shipper_rate)
        values |= {"customer_rate": a.shipper_rate, "rate_basis": f"offered by the shipper in {m['id']}{heard_by_ai(ctx, m['id'])}"}
    ctx.store.update("loads", "id", ctx.load_id, **values)
    if load["status"] in BEFORE_SOURCING:
        move(ctx.store, ctx.load_id, LoadStatus.INQUIRY_INCOMPLETE if missing(ctx.load) else LoadStatus.INQUIRY_RECEIVED)
    return {"missing": missing(ctx.load)}


class Text(Args):
    text: str = Field(min_length=3, max_length=600, description="Short WhatsApp message in the other person's language. No prices.")


def ask_shipper(ctx: Context, a: Text):
    need_stage(ctx, OPEN, "message the shipper")
    return send_automatic(ctx, ctx.load["shipper_id"], a.text)


def find_transporters(ctx: Context, a: NoArgs):
    load = ctx.load
    if not load["origin"] or not load["destination"]:
        raise ToolError("Record the origin and destination first.")
    asked = ctx.store.asked_transporters(ctx.load_id)
    rows = ctx.store.rows("SELECT * FROM contacts WHERE kind='transporter' AND verified=1 AND opted_out=0 ORDER BY reliability DESC")
    found = [{"id": t["id"], "name": t["business_name"], "reliability": t["reliability"] or "not rated yet", "serves_this_lane": serves_lane(t["lanes"], load["origin"], load["destination"]),
              "already_asked": t["id"] in asked, "past": transporter_record(ctx.store, t["id"], ctx.load_id)} for t in rows]
    found.sort(key=lambda t: not t["serves_this_lane"])
    return {"transporters": found[:10], "past_prices_on_this_route": route_prices(ctx.store, load)}


def price_wait(ctx: Context) -> tuple[list[str], Optional[datetime]]:
    """Who may still give a price, and until when a booking waits for them. The broker can end the wait by writing to the agent."""
    priced = {q["transporter_id"] for q in ctx.store.quotes(ctx.load_id)}
    asked = {m["contact_id"]: m for m in ctx.store.rows(
        "SELECT * FROM messages WHERE load_id=? AND direction='out' AND kind='request' AND status NOT IN ('cancelled','failed') ORDER BY seq", ctx.load_id)}
    silent = [t for t in asked if t not in priced]
    if not silent:
        return [], None
    told = ctx.store.row("SELECT MAX(seq) AS seq FROM events WHERE load_id=? AND kind='broker_message'", ctx.load_id)["seq"] or 0
    requested = ctx.store.row("SELECT MAX(seq) AS seq FROM events WHERE load_id=? AND kind='message_queued' AND json_extract(unseal(data),'$.message_kind')='request'", ctx.load_id)["seq"] or 0
    until = max(datetime.fromisoformat(asked[t]["send_after"] or asked[t]["created_at"]) for t in silent) + timedelta(minutes=ctx.limits.price_wait_minutes)
    return (silent, until) if told < requested and ctx.store.clock() < until else ([], None)


def plan_price_check(ctx: Context) -> dict:
    """Once there is a price, the app itself wakes the agent when the wait is over, whatever reminders the agent sets."""
    ctx.store.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND kind='prices_due' AND status='pending'", (ctx.load_id,))
    silent, until = price_wait(ctx)
    if not silent or not ctx.store.quotes(ctx.load_id, "open"):
        return {}
    ctx.store.wake(ctx.load_id, "prices_due", {"reason": "The time for other prices is over. Compare the quotes and ask the broker to approve the best one."},
                   until.isoformat(timespec="seconds"))
    return {"may_still_give_a_price": silent, "you_are_woken_to_book_at": f"{until.astimezone(IST):%I:%M %p IST}"}


def wait_for_prices(ctx: Context, a: "Book"):
    silent, until = price_wait(ctx)
    if silent:
        raise ToolError(f"{', '.join(silent)} may still give a price. The broker wants the best price, so wait until {until.astimezone(IST):%I:%M %p IST}. "
                        "You will be woken then; stop now.")


class Transporters(Args):
    transporter_ids: list[str] = Field(min_length=1, max_length=8)


def send_rate_request(ctx: Context, a: Transporters):
    need_stage(ctx, BEFORE_SOURCING | SOURCING, "ask for rates")
    load = ctx.load
    if missing(load):
        raise ToolError(f"Still missing: {', '.join(missing(load))}. Ask the shipper first.")
    asked = ctx.store.asked_transporters(ctx.load_id)
    new = [t for t in dict.fromkeys(a.transporter_ids) if t not in asked]
    if len(asked) + len(new) > ctx.limits.transporters_per_load:
        raise ToolError(f"At most {ctx.limits.transporters_per_load} transporters may be asked per load.")
    contacts = {t: ctx.store.contact(t) for t in new}
    bad = [t for t, c in contacts.items() if not c or c["kind"] != "transporter" or not c["verified"]]
    if bad:
        raise ToolError(f"Not verified transporters in the broker's directory: {', '.join(bad)}.")
    if stopped := [t for t, c in contacts.items() if c["opted_out"]]:
        raise ToolError(f"{', '.join(stopped)} asked not to be contacted on WhatsApp. Leave them out.")
    sent = []
    for t, c in contacts.items():
        params = templates.values(c["contact_name"], c["business_name"], load["origin"], load["destination"], VEHICLE_DISPLAY_NAMES[VehicleCategory(load["vehicle"])],
                                  load["material"] or "to be confirmed", load["weight_tonnes"], load["pickup"] or "to be confirmed")
        sent.append(queue_automatic(ctx, t, templates.render(templates.RATE_REQUEST, params), "request", {"name": templates.RATE_REQUEST, "params": params}) | {"transporter_id": t})
    if sent and load["status"] in BEFORE_SOURCING:
        if load["status"] == LoadStatus.INQUIRY_INCOMPLETE.value:
            move(ctx.store, ctx.load_id, LoadStatus.INQUIRY_RECEIVED)
        move(ctx.store, ctx.load_id, LoadStatus.RFQ_DISPATCHED)
    if sent:
        plan_price_check(ctx)
    return {"sent": sent, "skipped_already_asked": [t for t in a.transporter_ids if t in asked]}


class FollowUp(Text):
    transporter_id: str


def unsaved_price(ctx: Context, transporter_id: str) -> Optional[str]:
    """Said once per message: they already gave one clear amount and it is not saved. The agent may still ask, since the number may not be a price."""
    m = ctx.store.last_inbound(ctx.load_id, transporter_id)
    seen = m and ctx.store.evidence(m)
    if not m or seen.per_tonne or seen.unclear or len(seen.money) != 1 or any(q["message_id"] == m["id"] for q in ctx.store.quotes(ctx.load_id)):
        return None
    why = f"{m['id']} already gives a clear amount: {min(seen.money):.0f}. If it is their total price, save it with record_quote and do not ask again. If it is not their price, send your message again."
    return None if ctx.store.row("SELECT 1 FROM events WHERE load_id=? AND kind='tool_called' AND json_extract(unseal(data),'$.error')=?", ctx.load_id, why) else why


def follow_up_transporter(ctx: Context, a: FollowUp):
    need_stage(ctx, SOURCING | IN_PROGRESS | AFTER, "follow up")
    trip = ctx.store.trip(ctx.load_id)
    if trip and trip["transporter_id"] != a.transporter_id:
        raise ToolError(f"This load is booked with {trip['transporter_id']}. Do not write to the others.")
    if a.transporter_id not in ctx.store.asked_transporters(ctx.load_id):
        raise ToolError("Send this transporter a rate request first.")
    if not trip and (why := unsaved_price(ctx, a.transporter_id)):
        raise ToolError(why)
    return send_automatic(ctx, a.transporter_id, a.text)


class QuoteArgs(Args):
    message_id: str = Field(description="The transporter message containing the price")
    amount: float = Field(gt=0, description="Total freight in rupees, exactly as in the message (46k = 46000)")
    charges: float = Field(0, ge=0, description="Extra loading, unloading or mamool charges in rupees")
    tolls_included: Optional[bool] = Field(None, description="Leave out if the message does not say")


def record_quote(ctx: Context, a: QuoteArgs):
    need_stage(ctx, SOURCING, "record a quote")
    m = inbound(ctx, a.message_id, "transporter")
    grounded_rate(ctx, m, a.amount)
    seen = ctx.store.evidence(m)
    if a.charges and a.charges not in seen.numbers | seen.money:
        raise ToolError(f"Charges of {a.charges:g} are not written in {m['id']}.")
    if any(q["message_id"] == m["id"] for q in ctx.store.quotes(ctx.load_id)):
        raise ToolError(f"A quote from {m['id']} is already recorded.")
    newer = ctx.store.rows("SELECT * FROM messages WHERE load_id=? AND contact_id=? AND direction='in' AND seq>?", ctx.load_id, m["contact_id"], m["seq"])
    if any(money_amounts(n["text"]) for n in newer):
        raise ToolError("This transporter has sent a newer price. Use the newest message.")
    for old in ctx.store.quotes(ctx.load_id, "open"):
        if old["transporter_id"] == m["contact_id"]:
            ctx.store.update("quotes", "id", old["id"], status="superseded")
    quote_id = ctx.store.next_id("Q")
    ctx.store.insert("quotes", id=quote_id, load_id=ctx.load_id, transporter_id=m["contact_id"], message_id=m["id"], amount=a.amount,
                     charges=a.charges, tolls_included=None if a.tolls_included is None else int(a.tolls_included))
    ctx.store.event(ctx.load_id, "quote_recorded", quote_id=quote_id, transporter_id=m["contact_id"], amount=a.amount, message_id=m["id"])
    if ctx.load["status"] == LoadStatus.RFQ_DISPATCHED.value:
        move(ctx.store, ctx.load_id, LoadStatus.QUOTES_RECEIVED)
    return {"quote_id": quote_id, **plan_price_check(ctx)}


def compare_quotes(ctx: Context, a: NoArgs):
    rows = {q["id"]: q for q in ctx.store.quotes(ctx.load_id, "open")}
    quotes = [Quote(id=q["id"], load_id=ctx.load_id, transporter_id=q["transporter_id"], quoted_amount=q["amount"], loading_unloading_charges=q["charges"],
                    raw_message="") for q in rows.values()]
    ranked = RFQAgent.rank_quotes(quotes, ctx.load["customer_rate"])
    return {"cheapest_first": [{
        "quote_id": r["quote_id"], "transporter_id": r["transporter_id"], "total_cost": r["total_cost"],
        "tolls_included": rows[r["quote_id"]]["tolls_included"], "reliability": ctx.store.contact(r["transporter_id"])["reliability"] or "not rated yet",
        "margin": r["margin_eval"] and r["margin_eval"]["gross_margin"], "margin_ok": r["margin_eval"] and r["margin_eval"]["is_safe"]} for r in ranked]}


class Timer(Args):
    minutes: int = Field(ge=5, le=2880)
    reason: str = Field(min_length=3, max_length=200)


def schedule_follow_up(ctx: Context, a: Timer):
    """One reminder per load: every wake-up shows the whole load, so a second one would only cost another look."""
    need_stage(ctx, OPEN, "set a reminder")
    ctx.store.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND kind='timer' AND status='pending'", (ctx.load_id,))
    due = ctx.store.clock() + timedelta(minutes=a.minutes)
    ctx.store.wake(ctx.load_id, "timer", {"reason": a.reason}, due.isoformat(timespec="seconds"))
    return {"wakes_you_in_minutes": a.minutes}


class Reason(Args):
    reason: str = Field(min_length=3, max_length=400, description="What the broker needs to know or decide, in plain words")


def escalate_to_broker(ctx: Context, a: Reason):
    ctx.store.alert(ctx.load_id, "agent", a.reason)
    return {"status": "the broker has been told"}


# --- tools that need the broker ---------------------------------------------
def basis(ctx: Context, *contacts: str) -> dict:
    """The newest message from each side. If one changes, the approval expires."""
    for c in contacts:
        if ctx.store.unread_media(ctx.load_id, c):
            raise ToolError(f"{c} sent a photo or voice note that has not been read yet. Wait for it.")
    return {c: (ctx.store.last_inbound(ctx.load_id, c) or {}).get("id") for c in contacts}


def open_quote(ctx: Context, quote_id: str) -> dict:
    for q in ctx.store.quotes(ctx.load_id, "open"):
        if q["id"] == quote_id:
            return q
    raise ToolError(f"{quote_id} is not an open quote on this load.")


def send_messages(ctx: Context, card: dict):
    for m in card["facts"]["messages"]:
        ctx.store.queue_message(ctx.load_id, m["to"], m["text"], "approved", ctx.store.now())


class Counter(Args):
    quote_id: str
    amount: float = Field(ge=1000, description="Your counter-offer: total freight in rupees")


def propose_counter(ctx: Context, a: Counter) -> Proposal:
    need_stage(ctx, SOURCING, "make a counter-offer")
    q = open_quote(ctx, a.quote_id)
    if a.amount >= q["amount"]:
        raise ToolError("A counter-offer must be lower than the quote.")
    t, load = ctx.store.contact(q["transporter_id"]), ctx.load
    text = f"Namaste {t['contact_name']} Ji, for {route(load)} can you do {rupees(a.amount)} total? Please confirm."
    m = margin(ctx, q, a.amount)
    return Proposal({"transporter_id": t["id"], "transporter": t["business_name"], "quoted": q["amount"], "amount": a.amount, "customer_rate": load["customer_rate"],
                     "margin": m and m["gross_margin"], "messages": [{"to": t["id"], "text": text}], "newest_messages": basis(ctx, t["id"], load["shipper_id"])})


class Price(Args):
    amount: float = Field(ge=1000, description="Total freight to quote the shipper, in rupees")


def propose_customer_quote(ctx: Context, a: Price) -> Proposal:
    need_stage(ctx, OPEN, "quote the shipper")
    load = ctx.load
    if missing(load):
        raise ToolError(f"Still missing: {', '.join(missing(load))}.")
    text = (f"Namaste, our rate for {route(load)}, {load['weight_tonnes']:g} tonnes, {VEHICLE_DISPLAY_NAMES[VehicleCategory(load['vehicle'])]}: "
            f"{rupees(a.amount)} total. Please confirm.")
    quotes = ctx.store.quotes(ctx.load_id, "open")
    best = min(quotes, key=lambda q: q["amount"] + q["charges"], default=None)
    m = margin(ctx, best, customer_rate=a.amount) if best else None
    warnings = m["rejection_reasons"] if m else ["No transporter price yet, so the margin is unknown."]
    return Proposal({"amount": a.amount, "best_transporter_cost": m and m["transporter_cost"], "margin": m and m["gross_margin"],
                     "messages": [{"to": load["shipper_id"], "text": text}], "newest_messages": basis(ctx, load["shipper_id"])},
                    warnings, bool(m and not m["is_safe"]))


def do_customer_quote(ctx: Context, card: dict):
    ctx.store.update("loads", "id", ctx.load_id, customer_rate=card["facts"]["amount"], rate_basis=f"quoted by you ({card['id']}); shipper's yes not verified")
    send_messages(ctx, card)


class Book(Args):
    quote_id: str


def unusual_price(ctx: Context, total: float) -> list[str]:
    past = route_prices(ctx.store, ctx.load)
    if not past or past["quotes"] < ENOUGH_PAST_QUOTES or FAR_BELOW <= total / past["usual"] <= FAR_ABOVE:
        return []
    change = round(abs(total / past["usual"] - 1) * 100)
    return [f"{rupees(total)} is {change}% {'above' if total > past['usual'] else 'below'} the usual {rupees(past['usual'])} on this route ({past['quotes']} past quotes)."]


def propose_booking(ctx: Context, a: Book) -> Proposal:
    need_stage(ctx, SOURCING, "book")
    q, load = open_quote(ctx, a.quote_id), ctx.load
    m = margin(ctx, q)
    if m is None:
        raise ToolError("No customer rate is recorded. Ask the shipper for their rate, or request send_customer_quote first.")
    t = ctx.store.contact(q["transporter_id"])
    warnings = list(m["rejection_reasons"])
    if m["margin_percentage"] > HIGH_MARGIN_PCT:
        warnings.append("The margin is unusually high. Check that the price is for the whole load.")
    for who, message_id in (("transporter's price", q["message_id"]), ("shipper's rate", (load["rate_basis"].partition(" in ")[2].split() or [""])[0])):
        if media := ctx.store.media(message_id):
            warnings.append(f"The {who} was read from a {NAMES[media['kind']]} by AI. {'Listen to it' if media['kind'] == 'voice' else 'Look at it'} before approving.")
    warnings += unusual_price(ctx, q["amount"] + q["charges"])
    best = min(ctx.store.quotes(ctx.load_id, "open"), key=lambda o: o["amount"] + o["charges"])
    if best["amount"] + best["charges"] < q["amount"] + q["charges"]:
        warnings.append(f"{ctx.store.contact(best['transporter_id'])['business_name']} gave a cheaper price: {rupees(best['amount'] + best['charges'])}.")
    if q["tolls_included"] is None:
        warnings.append("The transporter did not say whether tolls are included.")
    elif not q["tolls_included"]:
        warnings.append("Tolls are extra and are not in this margin.")
    warnings.append("Vehicle papers have not been checked.")
    if load["rate_basis"].startswith("quoted by you"):
        reply = ctx.store.last_inbound(ctx.load_id, load["shipper_id"])
        if had_not_seen(ctx.store, reply, load["shipper_id"]):
            raise ToolError("The shipper had not seen your price when they last wrote, so they have not accepted it. Wait for their answer.")
        warnings.append(f"Check the shipper accepted your price. Their last message: “{reply['text']}”")
    tolls = {None: "", 0: " (tolls extra)", 1: " (tolls included)"}[q["tolls_included"]]
    extra = f" + {rupees(q['charges'])} loading charges" if q["charges"] else ""
    pickup = load["pickup"] or "to be confirmed"
    split = FinancialGuardrail.calculate_payment_split(q["amount"])
    return Proposal({
        "transporter_id": t["id"], "transporter": t["business_name"], "amount": q["amount"], "charges": q["charges"], "tolls_included": q["tolls_included"],
        "quoted_in": ctx.store.message(q["message_id"])["text"], "customer_rate": load["customer_rate"], "rate_basis": load["rate_basis"],
        "margin": m["gross_margin"], "margin_pct": m["margin_percentage"], "advance": split["advance_payable"], "balance": split["balance_payable"],
        "load": {k: load[k] for k in ("origin", "destination", "weight_tonnes", "vehicle", "material", "pickup")},
        "messages": [
            {"to": t["id"], "text": f"Namaste {t['contact_name']} Ji, booking confirmed: {route(load)}, loading {pickup}. Rate {rupees(q['amount'])}{extra}{tolls}. "
                                    "Please send the vehicle number, driver's name and phone, and the expiry dates of fitness, insurance, permit, PUC and driving licence."},
            {"to": load["shipper_id"], "text": f"Namaste, your load {route(load)} is booked. Loading: {pickup}. We will share vehicle and driver details soon."}],
        "newest_messages": basis(ctx, t["id"], load["shipper_id"]),
    }, warnings, not m["is_safe"])


def do_booking(ctx: Context, card: dict):
    f, store = card["facts"], ctx.store
    move(store, ctx.load_id, LoadStatus.BOOKED)
    store.insert("trips", id=store.next_id("TRIP"), load_id=ctx.load_id, transporter_id=f["transporter_id"], approval_id=card["id"],
                 amount=f["amount"], customer_rate=f["customer_rate"], terms=f, created_at=store.now())
    store.update("quotes", "id", card["args"]["quote_id"], status="booked")
    store.stop_waiting(ctx.load_id)
    send_messages(ctx, card)


TOOLS = [
    Tool("get_load", "Read the current state of this load.", NoArgs, get_load),
    Tool("record_load_details", "Save details the shipper gave. Only what the message says; leave out the rest.", LoadDetails, record_load_details, stages=OPEN),
    Tool("ask_shipper", "Send the shipper a WhatsApp question, e.g. for missing details.", Text, ask_shipper, stages=OPEN),
    Tool("find_transporters", "List the broker's verified transporters, best lane match first.", NoArgs, find_transporters, stages=OPEN),
    Tool("send_rate_request", "Send the standard rate request to transporters. Needs route, weight and vehicle.", Transporters, send_rate_request, stages=OPEN),
    Tool("follow_up_transporter", "Send a WhatsApp message to a transporter already asked for a rate, or carrying the load.", FollowUp, follow_up_transporter),
    Tool("record_quote", "Save a price a transporter gave. The price must be written in the message.", QuoteArgs, record_quote, stages=SOURCING),
    Tool("compare_quotes", "Rank open quotes by total cost, with margin.", NoArgs, compare_quotes, stages=SOURCING),
    Tool("schedule_follow_up", "Wake yourself later, e.g. to chase transporters who are silent. This ends your turn, so do it last. Replaces your earlier reminder.", Timer, schedule_follow_up, stages=OPEN),
    Tool("escalate_to_broker", "Tell the broker about something you cannot or should not handle.", Reason, escalate_to_broker),
    Tool("send_counter_offer", "Ask the broker to approve a lower price offer to a transporter.", Counter, propose_counter, send_messages, stages=SOURCING),
    Tool("send_customer_quote", "Ask the broker to approve sending the shipper a price.", Price, propose_customer_quote, do_customer_quote, stages=OPEN),
    Tool("book_transporter", "Ask the broker to approve booking a quote.", Book, propose_booking, do_booking, before=wait_for_prices, stages=SOURCING),
]
