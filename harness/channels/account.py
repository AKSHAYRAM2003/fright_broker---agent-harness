"""Setting up one WhatsApp number at Meta: whose it is, whether our app gets its messages, and the templates. None of it costs money."""
from typing import Optional

import httpx

from . import templates
from .base import ChannelError
from .whatsapp import VERSION, explain


class MetaAccount:
    def __init__(self, token: str, transport: Optional[httpx.BaseTransport] = None):
        self.http = httpx.Client(base_url=f"https://graph.facebook.com/{VERSION}/", headers={"Authorization": f"Bearer {token}"}, timeout=20, follow_redirects=False, transport=transport)

    def _ask(self, method: str, path: str, **kw) -> dict:
        try:
            r = self.http.request(method, path, **kw)
            body = r.json()
            if r.status_code == 200 and isinstance(body, dict):
                return body
            error = body["error"]
        except httpx.HTTPError as e:
            raise ChannelError("WhatsApp could not be reached. Try again in a minute.") from e
        except (ValueError, KeyError, TypeError) as e:
            raise ChannelError("WhatsApp gave an unclear answer. Try again in a minute.") from e
        raise ChannelError("The number ID or account ID does not belong to this access token." if error.get("code") == 100 else explain(error))

    def number(self, number_id: str, account_id: str) -> tuple[str, str]:
        """(the phone number, the name people see). Refuses a number that is not in this account."""
        found = self._ask("GET", number_id, params={"fields": "display_phone_number,verified_name"})
        if number_id not in {n.get("id") for n in self._ask("GET", f"{account_id}/phone_numbers", params={"fields": "id", "limit": 100}).get("data", [])}:
            raise ChannelError("This number is not in that WhatsApp Business account.")
        return found.get("display_phone_number") or "", found.get("verified_name") or ""

    def subscribe(self, account_id: str):
        """Without this Meta sends us nothing people write."""
        self._ask("POST", f"{account_id}/subscribed_apps")

    def templates(self, account_id: str) -> dict[str, str]:
        """Our templates and what Meta says about them. Missing ones are handed in for review."""
        listed = self._ask("GET", f"{account_id}/message_templates", params={"fields": "name,status,language", "limit": 250}).get("data", [])
        found = {t["name"]: t["status"] for t in listed if t.get("name") in templates.ALL and t.get("language") == templates.LANGUAGE}
        for name, t in templates.ALL.items():
            if name not in found:
                try:
                    found[name] = self._ask("POST", f"{account_id}/message_templates", json={
                        "name": name, "language": templates.LANGUAGE, "category": "UTILITY", "parameter_format": "positional",
                        "components": [{"type": "body", "text": t.body, "example": {"body_text": [list(t.examples)]}}]}).get("status", "PENDING")
                except ChannelError:
                    found[name] = "NOT_ACCEPTED"
        return found
