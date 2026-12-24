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
    "record_trip_details": Permission.AUTO,
    "record_trip_stage": Permission.AUTO,
    "trucks__suggest_trucks": Permission.AUTO,  # MCP tools are named server__tool
    "send_counter_offer": Permission.ASK,
    "send_customer_quote": Permission.ASK,
    "book_transporter": Permission.ASK,
    "assign_driver": Permission.ASK,
    "remind_shipper": Permission.ASK,  # the app puts it forward; the model is never offered it
}


def permission_for(tool: str) -> Permission:
    return PERMISSIONS.get(tool, Permission.DENY)
