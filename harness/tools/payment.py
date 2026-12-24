"""The one message about money after a booking. The app puts it forward when a payment is overdue, and the broker approves the exact words."""
from datetime import datetime, timedelta

from ..domain.stages import AFTER
from ..memory import money, proofs
from ..policy.limits import IST
from .freight import NoArgs, basis, need_stage, route, rupees, send_messages
from .registry import Context, Proposal, Tool, ToolError


def _overdue(ctx: Context) -> tuple[dict, datetime]:
    need_stage(ctx, AFTER, "remind the shipper")
    line = next(l for l in money.lines(ctx.store, ctx.load, ctx.limits) if l["line"] == "shipper")
    if line["status"] != "due":
        raise ToolError("The shipper's payment is not due.")
    if proofs.open_damage(ctx.store, ctx.load_id):
        raise ToolError("Damage or shortage was mentioned and is not settled.")
    return line, datetime.fromisoformat(line["due_at"])


def is_it_time(ctx: Context, a: NoArgs):
    """A few cards, days apart. Not while the shipper says it is paid and the broker has not looked."""
    due, now, limits = _overdue(ctx)[1], ctx.store.clock(), ctx.limits
    cards = ctx.store.rows("SELECT * FROM approvals WHERE load_id=? AND tool='remind_shipper' AND status IN ('executed','rejected') ORDER BY rowid", ctx.load_id)
    if now < due + timedelta(days=limits.shipper_reminder_after_days) or limits.send_time(now) != now:
        raise ToolError("It is too early.")
    if len(cards) >= limits.shipper_reminders or cards and now < datetime.fromisoformat(cards[-1]["created_at"]) + timedelta(days=limits.shipper_reminder_every_days):
        raise ToolError("They were reminded already.")
    if ctx.store.row("SELECT 1 FROM alerts WHERE load_id=? AND kind='payment_claim' AND status='open'", ctx.load_id):
        raise ToolError("They wrote about the payment. The broker has to check first.")


def propose_reminder(ctx: Context, a: NoArgs) -> Proposal:
    line, due = _overdue(ctx)
    shipper, day = ctx.load["shipper_id"], lambda at: f"{at.day} {at:%b}"
    what = f"payment of {rupees(line['left'])}" if not line["paid"] else f"the remaining payment of {rupees(line['left'])}"
    delivered = datetime.fromisoformat(proofs.stage_time(ctx.store, ctx.load_id, "DELIVERED")).astimezone(IST)
    text = f"Namaste, a gentle reminder: {what} for your load {route(ctx.load)}, delivered on {day(delivered)}, was due on {day(due)}. If you have already paid, please tell us the date."
    last = ctx.store.last_inbound(ctx.load_id, shipper)
    return Proposal({"amount": line["left"], "due": due.date().isoformat(), "messages": [{"to": shipper, "text": text}], "newest_messages": basis(ctx, shipper)},
                    ["Check your bank first.", *([] if last and ctx.store.clock() - datetime.fromisoformat(last["created_at"]) < timedelta(hours=20) else
                                                 ["The shipper has not written lately. WhatsApp may refuse a message to them; then please call."])])


PAYMENT_TOOLS = [Tool("remind_shipper", "Ask the broker to approve a payment reminder to the shipper.", NoArgs, propose_reminder, send_messages, before=is_it_time, by_app=True)]
