"""WhatsApp Business Cloud API: sending, downloading media, and reading what Meta posts to us.

The rules here (signature check on the raw body, media only from Meta's hosts, delivery reports that only move forward, honest handling
of message types we cannot open) were learned from wacrm, https://github.com/ArnasDon/wacrm (MIT). The code is our own.
"""
import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterable, Mapping, Optional
from urllib.parse import urlsplit

import httpx

from ..memory.store import normalize_phone
from ..model.base import Media
from .base import ChannelError, DownloadError, MaybeSent
from .templates import LANGUAGE

VERSION = "v26.0"  # released July 2026; check https://developers.facebook.com/docs/graph-api/changelog/versions once a year
MAX_BYTES, MAX_TEXT = 16 * 1024 * 1024, 4096
MEDIA_HOSTS = (".fbsbx.com", ".fbcdn.net", ".whatsapp.net")
SETTINGS = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_ALLOWED_NUMBERS")
ORDER = ["sending", "unknown", "sent", "delivered", "read"]
_WHY = {190: "WhatsApp did not accept the access token; it may have expired.", 131026: "This number cannot receive WhatsApp messages from us.",
        131030: "This number is not on the test list in your Meta app.", 131042: "There is a payment problem on the WhatsApp Business account.",
        131047: "They have not written in the last 24 hours, so WhatsApp only allows an approved template.",
        **dict.fromkeys((132001, 132007, 132015, 132016), "The message template is missing, not approved yet, or switched off at Meta."),
        131049: "WhatsApp chose not to deliver it, to limit business messages to this person.",
        **dict.fromkeys((4, 80007, 130429, 131048, 131056), "WhatsApp's sending limit was reached.")}


def explain(error: dict) -> str:
    code = error.get("code")
    return _WHY.get(code, f"WhatsApp refused it (error {code}).")


def signed(raw: bytes, header: Optional[str], secrets: str) -> bool:
    """Meta signs the exact bytes with the app secret. Several secrets, separated by commas, allow changing it without downtime."""
    given = (header or "").encode()
    return any([hmac.compare_digest(b"sha256=" + hmac.new(s.encode(), raw, hashlib.sha256).hexdigest().encode(), given)
                for s in map(str.strip, secrets.split(",")) if s])


class WhatsApp:
    reply_window = timedelta(hours=24)

    def __init__(self, token: str, number_id: str, allowed: Optional[Iterable[str]], transport: Optional[httpx.BaseTransport] = None, business: str = "", templates: bool = False):
        """`allowed` None means everybody. `templates` says that Meta has approved the ones in templates.py; without them only open chats can be answered."""
        self.number_id, self.allowed, self.business, self.templates = number_id, None if allowed is None else set(allowed), business, templates
        # Redirects are never followed: that could carry the token to another site.
        self.http = httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=30, follow_redirects=False, transport=transport)
        self.base = f"https://graph.facebook.com/{VERSION}"

    def send(self, phone: str, text: str, key: str) -> str:
        if len(text) > MAX_TEXT:
            raise ChannelError("The message is too long for WhatsApp.")
        return self._post(phone, key, {"type": "text", "text": {"body": text, "preview_url": False}})

    def send_template(self, phone: str, name: str, params: list[str], key: str) -> str:
        return self._post(phone, key, {"type": "template", "template": {"name": name, "language": {"code": LANGUAGE}, "components": [
            {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]}})

    def _post(self, phone: str, key: str, content: dict) -> str:
        if self.allowed is not None and phone not in self.allowed:
            raise ChannelError("This number is not on your test list (WHATSAPP_ALLOWED_NUMBERS).")
        try:
            r = self.http.post(f"{self.base}/{self.number_id}/messages", json={
                "messaging_product": "whatsapp", "recipient_type": "individual", "to": phone.lstrip("+"), **content, "biz_opaque_callback_data": key})  # Meta repeats this in delivery reports
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            raise ChannelError("WhatsApp could not be reached.") from e
        except httpx.HTTPError as e:
            raise MaybeSent("WhatsApp did not answer in time.") from e
        try:
            if 400 <= r.status_code < 500:
                raise ChannelError(explain(r.json()["error"]))
            if r.status_code == 200:
                return r.json()["messages"][0]["id"]
        except (ValueError, KeyError, IndexError, TypeError) as e:
            if r.status_code != 200:
                raise ChannelError(f"WhatsApp refused it (error {r.status_code}).") from e
        raise MaybeSent(f"WhatsApp gave an unclear answer ({r.status_code}).")

    def download(self, remote_id: str) -> tuple[str, bytes]:
        if not re.fullmatch(r"\d{1,32}", remote_id):
            raise DownloadError("WhatsApp gave a file id that is not valid.")
        try:
            r = self.http.get(f"{self.base}/{remote_id}")
            if r.status_code != 200:
                raise DownloadError(f"WhatsApp did not give the file (error {r.status_code}).")
            info = r.json()
            url = urlsplit(info["url"])
            if url.scheme != "https" or url.username or url.port or not (url.hostname or "").endswith(MEDIA_HOSTS):
                raise DownloadError("WhatsApp gave a file address that is not one of Meta's.")
            content = b""
            with self.http.stream("GET", info["url"]) as f:
                if f.status_code != 200:
                    raise DownloadError(f"WhatsApp did not give the file (error {f.status_code}).")
                for chunk in f.iter_bytes():
                    content += chunk
                    if len(content) > MAX_BYTES:
                        raise DownloadError("The file is too large.")
            return info["mime_type"], content
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            raise DownloadError("The file could not be downloaded from WhatsApp.") from e


@dataclass(frozen=True)
class Incoming:
    id: str
    phone: Optional[str]  # missing when the sender uses a WhatsApp username
    name: Optional[str]
    text: str
    media: Optional[Media]
    reply_to: Optional[str]


def _content(m: dict) -> tuple[str, Optional[Media]]:
    kind, body = m["type"], m.get(m["type"]) or {}
    if kind == "text":
        return body["body"], None
    if kind == "button":
        return body.get("text") or "", None
    if kind == "interactive":
        return (body.get("button_reply") or body.get("list_reply") or {}).get("title") or "", None
    if kind in ("image", "audio"):
        return body.get("caption") or "", Media("image" if kind == "image" else "voice", body.get("mime_type") or "", b"", body["id"])
    if kind == "location":
        return f"[shared a location: {body['name']}]" if body.get("name") else "[shared a location]", None
    what = f"a {kind}" if kind in ("document", "video", "sticker") else "a message"
    return "\n".join(t for t in (body.get("caption"), f"[sent {what} that the app cannot open]") if t), None


def read(payload: dict, number_id: str) -> tuple[list[Incoming], list[dict]]:
    """(messages, delivery reports) for our own number. Reactions are left out: a thumbs up is not an acceptance."""
    messages, reports = [], []
    for value in (c["value"] for e in payload.get("entry", []) for c in e.get("changes", []) if c.get("field") == "messages"):
        if value["metadata"]["phone_number_id"] != number_id:
            continue
        names = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts") or []}
        reports += value.get("statuses") or []
        for m in value.get("messages") or []:
            if m["type"] != "reaction":
                sender = m.get("from")
                messages.append(Incoming(m["id"], "+" + sender if sender else None, names.get(sender), *_content(m), (m.get("context") or {}).get("id")))
    return messages, reports


def by_number(payload: dict) -> dict[str, dict]:
    """One delivery can hold messages for several businesses. Each gets only its own part."""
    parts: dict[str, list] = {}
    for change in (c for e in payload.get("entry", []) for c in e.get("changes", []) if c.get("field") == "messages"):
        parts.setdefault(change["value"]["metadata"]["phone_number_id"], []).append(change)
    return {number: {"entry": [{"changes": changes}]} for number, changes in parts.items()}


def from_env(env: Mapping[str, str]) -> WhatsApp:
    missing = [k for k in SETTINGS if not env.get(k)]
    if missing:
        raise ValueError(f"Set {', '.join(missing)} in .env (see docs/WHATSAPP.md).")
    return WhatsApp(env["WHATSAPP_TOKEN"], env["WHATSAPP_PHONE_NUMBER_ID"], (normalize_phone(n) for n in env["WHATSAPP_ALLOWED_NUMBERS"].split(",") if n.strip()))
