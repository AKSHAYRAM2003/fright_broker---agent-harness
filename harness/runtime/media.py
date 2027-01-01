"""Turns photos and voice notes into text, before the agent sees them.

Each one is read twice, by different models when two are set up. A number counts as evidence only if both readings contain it.
Until a note is read, nothing from that person can be booked on. If it cannot be read, the agent asks them to type it.
"""
from datetime import timedelta
from typing import Optional

from ..channels.base import DownloadError
from ..domain.stages import AFTER
from ..memory import stops
from ..model.base import Media, ModelError
from ..model.gateway import AUDIO_FORMATS
from ..policy import approvals
from ..sensors.evidence import for_model
from ..sensors.numbers import redact_phones
from ..sensors.proof import finishes, unfinished
from ..tools.freight import NAMES

MIME = {"image": {"image/jpeg", "image/png", "image/webp"}, "voice": set(AUDIO_FORMATS)}
MAX_BYTES = 16 * 1024 * 1024
READINGS, TRIES = 2, 3


def problem(media: Media) -> Optional[str]:
    if media.mime.split(";")[0].strip().lower() not in MIME.get(media.kind, ()):
        return "file type not supported"
    if not 0 < len(media.content) <= MAX_BYTES:
        return "file is empty or too large"
    return None


def read_waiting(h) -> None:
    """Reads everything that is due. One failure never stops the others."""
    s = h.store
    due = s.rows("SELECT m.message_id FROM media m JOIN loads l ON l.id=m.load_id WHERE m.status='waiting' AND l.held IS NULL AND (m.retry_at IS NULL OR m.retry_at<=?) "
                 "ORDER BY m.rowid", s.now())
    for row in due:
        if stops.ai_stopped(s, h.limits):
            return
        item = s.media(row["message_id"])
        load = s.load(item["load_id"])
        if load["tokens_used"] >= h.budget(load):
            h.hold(load["id"], "This load used up its AI budget.")
            continue
        try:
            _read(h, item)
        except ModelError as e:
            with s.tx():
                s.model_used(item["load_id"], item["kind"], *e.wasted)
            _failed(h, item, f"the AI reader is not available. {e}")
        except DownloadError as e:
            _failed(h, item, str(e))
        except Exception as e:  # a bug must stop this load only, and be visible
            h.crashed(load["id"], e)


def _read(h, item: dict):
    s = h.store
    if item["remote_id"] and not item["content"]:
        item["mime"], item["content"] = h.channel.download(item["remote_id"])
        s.update("media", "message_id", item["message_id"], mime=item["mime"], content=item["content"])
    media = Media(item["kind"], item["mime"], item["content"])
    if why := problem(media):
        return _finish(h, item, [], why)
    if not h.model.can_read(item["kind"]):
        return _finish(h, item, [], f"no AI model is set up for {NAMES[item['kind']]}s", tell_broker=True)
    readings = list(item["readings"])
    while len(readings) < READINGS:
        if stops.ai_stopped(s, h.limits):
            return
        r = h.model.read(media, len(readings))
        with s.tx():
            s.model_used(item["load_id"], item["kind"], r)
        text = r.text.strip()
        if item["kind"] == "image" and unfinished(text) and not stops.ai_stopped(s, h.limits):
            text = _asked_again(h, item, media, len(readings), text)
        readings.append(text)
        with s.tx():  # saved one by one, so a crash or outage never pays for the same reading twice
            s.update("media", "message_id", item["message_id"], readings=readings)
        if readings[-1].strip(" .").upper() == "UNREADABLE":
            return _finish(h, item, readings, "nothing readable in it")
    _finish(h, item, readings)


def _asked_again(h, item: dict, media: Media, attempt: int, first: str) -> str:
    """The same reader once more. The first reading stays unless the new one completes it and changes nothing else."""
    try:
        again = h.model.read(media, attempt)
    except ModelError as e:
        used, text = e.wasted, first
    else:
        used, text = [again], again.text.strip()
    with h.store.tx():
        h.store.model_used(item["load_id"], item["kind"], *used)
    return text if finishes(text, first) else first


def _failed(h, item: dict, reason: str):
    tries = item["tries"] + 1
    if tries >= TRIES:
        return _finish(h, item, item["readings"], reason, tell_broker=True)
    with h.store.tx():
        retry = h.clock() + timedelta(minutes=2 * tries)
        h.store.update("media", "message_id", item["message_id"], tries=tries, retry_at=retry.isoformat(timespec="seconds"))
        h.store.event(item["load_id"], "media_read_failed", message_id=item["message_id"], reason=reason)


def _finish(h, item: dict, readings: list[str], why_not: Optional[str] = None, tell_broker: bool = False):
    s, name = h.store, NAMES[item["kind"]]
    body = f"[{name} could not be read]" if why_not else readings[0]
    text = "\n".join(t for t in (item["caption"], body) if t)
    with s.tx():
        s.update("messages", "id", item["message_id"], text=text)
        s.update("media", "message_id", item["message_id"], status="unreadable" if why_not else "read", readings=readings)
        s.event(item["load_id"], "media_unreadable" if why_not else "media_read", message_id=item["message_id"], readings=readings, reason=why_not)
        m = s.message(item["message_id"])
        if tell_broker and s.load(item["load_id"])["status"] not in AFTER:  # an unread receipt goes to the broker anyway
            s.alert(item["load_id"], "media", f"A {name} from {m['contact_id']} was not read: {why_not}. The agent will ask them to type it.")
        approvals.expire_stale(s, h.registry, item["load_id"])
        evidence = s.evidence(m)
        unclear = {} if why_not or not evidence.unclear else {"unclear_numbers": sorted(evidence.unclear)}
        s.wake(item["load_id"], "message", {"message_id": m["id"], "from": m["contact_id"], "sender_type": s.contact(m["contact_id"])["kind"],
                                            "message_text": redact_phones(text), "source": f"{name}, written down by AI", **for_model(evidence), **unclear})
