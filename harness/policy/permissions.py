"""The one place that says what the agent may do. A tool that is not listed is denied."""
from enum import Enum


class Permission(str, Enum):
    AUTO = "auto"
    ASK = "ask"
    DENY = "deny"


PERMISSIONS = {
    "get_load": Permission.AUTO,
    "find_transporters": Permission.AUTO,
    "compare_quotes": Permission.AUTO,
    "record_load_details": Permission.AUTO,
    "record_quote": Permission.AUTO,
    "schedule_follow_up": Permission.AUTO,
    "escalate_to_broker": Permission.AUTO,
    "ask_shipper": Permission.AUTO,
    "send_rate_request": Permission.AUTO,
    "follow_up_transporter": Permission.AUTO,
    "send_counter_offer": Permission.ASK,
    "send_customer_quote": Permission.ASK,
    "book_transporter": Permission.ASK,
}


def permission_for(tool: str) -> Permission:
    return PERMISSIONS.get(tool, Permission.DENY)
