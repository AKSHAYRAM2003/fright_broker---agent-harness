"""What WhatsApp posts to us is saved first and handled after, so a crash or a slow model never loses a message."""
import json

from ..channels import whatsapp
from ..memory.store import normalize_phone
from . import window


def save(store, raw: str):
    store.insert("inbox", raw=raw, created_at=store.now())


def process(h) -> None:
    """Handles saved deliveries in order. Each is handled fully or not at all; one that breaks is kept for a developer and reported."""
    s = h.store
    for item in s.rows("SELECT * FROM inbox WHERE status='waiting' ORDER BY seq"):
        try:
            with s.tx():
                messages, reports = whatsapp.read(json.loads(item["raw"]), h.channel.number_id)
                for m in messages:
                    _receive(h, m)
                for r in reports:
                    _report(h, r)
                s.db.execute("DELETE FROM inbox WHERE seq=?", (item["seq"],))
        except Exception as e:
            with s.tx():
                s.update("inbox", "seq", item["seq"], status="failed")
                s.event(None, "inbox_error", inbox=item["seq"], error=type(e).__name__)
                s.alert(None, "inbox", "Something arrived from WhatsApp that the app could not handle. Check WhatsApp for messages that are missing here.")


def _receive(h, m: whatsapp.Incoming):
    if not m.phone:
        return h.store.alert(None, "stranger", "Someone wrote on WhatsApp without sharing their phone number, so the message was not used.")
    phone = normalize_phone(m.phone)
    if h.channel.allowed is not None and phone not in h.channel.allowed:
        return h.store.alert(None, "stranger", f"A number ending in {phone[-4:]} wrote, but it is not on your test list. The message was not read.")
    h.receive(phone, m.text, m.id, m.name, m.media, m.reply_to)


def _report(h, r: dict):
    """A delivery report. It also settles a send we were unsure about, because Meta repeats our own message id."""
    s, new = h.store, r["status"]
    m = s.row("SELECT * FROM messages WHERE direction='out' AND external_id=seal(?)", r["id"]) or \
        s.row("SELECT * FROM messages WHERE direction='out' AND external_id IS NULL AND id=?", r.get("biz_opaque_callback_data"))
    if not m or normalize_phone(r.get("recipient_id") or "") != s.contact(m["contact_id"])["phone"] or m["status"] not in whatsapp.ORDER:
        return
    now = whatsapp.ORDER.index(m["status"])
    if new == "failed":
        if m["status"] in ("delivered", "read"):
            return
    elif new not in ("sent", "delivered", "read") or whatsapp.ORDER.index(new) <= now:
        return
    s.update("messages", "id", m["id"], status=new, external_id=r["id"])
    s.event(m["load_id"], "message_" + new, message_id=m["id"])
    if m["status"] == "unknown":
        s.db.execute("UPDATE alerts SET status='resolved' WHERE kind='send_unknown' AND load_id IS ? AND unseal(reason) LIKE ?", (m["load_id"], f"% {m['id']} to %"))
    if new == "failed":
        if m["kind"] == "opener":
            window.not_asked(s, m)
        why = whatsapp.explain((r.get("errors") or [{}])[0])
        s.alert(m["load_id"], "send_failed", f"Message {m['id']} to {m['contact_id']} was not delivered: {why}")
