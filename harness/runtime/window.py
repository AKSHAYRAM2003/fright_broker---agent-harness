"""WhatsApp's 24 hours. After that, a message waits while a template asks the person to reply, and goes out when they do."""
import re
from datetime import datetime, timedelta

from ..channels import templates

STOP, START = {"stop", "unsubscribe", "opt out", "optout"}, {"start"}
CLOSED = "They have not written in the last 24 hours, so WhatsApp only allows an approved template. Ask them to message you first."


def is_open(store, contact_id: str, window) -> bool:
    last = store.row("SELECT created_at FROM messages WHERE contact_id=? AND direction='in' ORDER BY seq DESC LIMIT 1", contact_id)
    return bool(last) and store.clock() - datetime.fromisoformat(last["created_at"]) < window


def hold(store, m: dict, business: str, limits) -> None:
    """Keeps this message until they reply, and asks them to. One request a day, and only a few without an answer."""
    store.update("messages", "id", m["id"], status="waiting")
    asked = store.rows("SELECT created_at FROM messages WHERE contact_id=?1 AND kind='opener' AND status NOT IN ('cancelled','failed') "
                       "AND seq>COALESCE((SELECT MAX(seq) FROM messages WHERE contact_id=?1 AND direction='in'),0) ORDER BY seq", m["contact_id"])
    silent = len(asked) >= limits.unanswered_messages
    if not silent and (not asked or store.clock() - datetime.fromisoformat(asked[-1]["created_at"]) >= timedelta(hours=24)):
        c = store.contact(m["contact_id"])
        params = templates.values(c["contact_name"] or c["business_name"] or "Ji", business)
        store.queue_message(m["load_id"], m["contact_id"], templates.render(templates.MESSAGE_WAITING, params), "opener", store.now(),
                            {"name": templates.MESSAGE_WAITING, "params": params})
    store.alert(m["load_id"], "waiting_reply", f"Message {m['id']} to {m['contact_id']} is waiting. They have not written for a day, so WhatsApp lets us send it only after they reply. " +
                ("They did not answer our requests. Please call them." if silent else "They were asked to reply. Call them if it is urgent."))


def _done_waiting(store, message_ids: list[str]) -> None:
    for i in message_ids:
        store.db.execute("UPDATE alerts SET status='resolved' WHERE kind='waiting_reply' AND status='open' AND unseal(reason) LIKE ?", (f"Message {i} to %",))


def replied(store, contact_id: str, message_id: str, text: str) -> list[str]:
    """They wrote, so what was waiting may go. Returns those messages: this reply cannot be an answer to them."""
    word = re.sub(r"[^\w\s]", "", text).strip().lower()
    if word in STOP:
        _stop(store, contact_id)
        return []
    if word in START and store.contact(contact_id)["opted_out"]:
        store.update("contacts", "id", contact_id, opted_out=0)
        store.db.execute("UPDATE alerts SET status='resolved' WHERE kind='opted_out' AND status='open' AND unseal(reason) LIKE ?", (f"{contact_id} %",))
        store.event(None, "opted_in", contact_id=contact_id)
    ids = [m["id"] for m in store.rows("SELECT id FROM messages WHERE contact_id=? AND status='waiting' ORDER BY seq", contact_id)]
    for i in ids:
        store.update("messages", "id", i, status="queued", send_after=store.now(), released_by=message_id)
    _done_waiting(store, ids)
    return ids


def _stop(store, contact_id: str) -> None:
    store.update("contacts", "id", contact_id, opted_out=1)
    ids = [m["id"] for m in store.rows("SELECT id FROM messages WHERE contact_id=? AND direction='out' AND status IN ('queued','waiting')", contact_id)]
    for i in ids:
        store.update("messages", "id", i, status="cancelled")
    _done_waiting(store, ids)
    store.event(None, "opted_out", contact_id=contact_id)
    store.alert(None, "opted_out", f"{contact_id} asked not to be contacted on WhatsApp. Nothing more is sent to them until they write START. Call them if a load needs it.")


def not_asked(store, opener: dict) -> None:
    """The request to reply did not arrive, so nobody will answer it. What waited behind it counts as not sent."""
    ids = [m["id"] for m in store.rows("SELECT id FROM messages WHERE contact_id=? AND status='waiting'", opener["contact_id"])]
    for i in ids:
        store.update("messages", "id", i, status="failed")
    _done_waiting(store, ids)


def had_not_seen(store, inbound: dict, contact_id: str) -> bool:
    """Whether this reply came before they could read our newest approved message."""
    newest = store.row("SELECT * FROM messages WHERE load_id=? AND contact_id=? AND direction='out' AND kind='approved' AND status NOT IN ('cancelled','failed') ORDER BY seq DESC", inbound["load_id"], contact_id)
    return bool(newest) and (newest["status"] == "waiting" or newest["released_by"] == inbound["id"])
