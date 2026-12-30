"""The two messages Meta has to approve. WhatsApp takes nothing else for somebody who has not written in the last 24 hours.

A rate request is sent whole. Everything else, such as a price or a booking, waits behind a short "please reply" and then goes out word for
word as the broker approved it: a template cannot carry free text, and an approved message must not be reworded to fit one.
"""
import re
from dataclasses import dataclass

LANGUAGE = "en"


@dataclass(frozen=True)
class Template:
    body: str
    examples: tuple[str, ...]  # Meta's reviewers want one for every {{n}}


RATE_REQUEST, MESSAGE_WAITING = "hf_rate_request", "hf_message_waiting"
ALL = {
    RATE_REQUEST: Template(
        "Namaste {{1}} Ji ({{2}}),\nWe have an urgent confirmed load available:\n\n📍 Route: {{3}} ➔ {{4}}\n🚛 Truck: {{5}}\n📦 Cargo: {{6}} ({{7}} Tonnes)\n⏰ Loading: {{8}}\n\n"
        "Please reply with your best freight rate and vehicle availability. (Tolls & loading terms please mention).",
        ("Ramesh", "Sharma Road Carriers", "Peenya", "Bhiwandi", "32ft Multi-Axle Container (14-18T)", "Pharma", "14.0", "5 Jan, 2 PM")),
    MESSAGE_WAITING: Template(
        "Namaste {{1}}, {{2}} has a message for you about a load. Please reply OK to receive it here. Reply STOP if you do not want these messages.",
        ("Ramesh", "Asha Freight")),
}


def values(*given) -> list[str]:
    """Meta refuses line breaks, tabs and long gaps inside a value, and empty ones."""
    return [re.sub(r"\s+", " ", str(v)).strip() or "-" for v in given]


def render(name: str, params: list[str]) -> str:
    """What the person will read. This is what the dashboard shows and the audit log keeps."""
    return re.sub(r"\{\{(\d+)\}\}", lambda m: params[int(m[1]) - 1], ALL[name].body)
