"""What every AI call carries is kept small, without hiding a rule or a tool the model needs."""
import json

import pytest

from harness.domain.schemas import LoadStatus, VehicleCategory
from harness.domain.stages import BEFORE_SOURCING, OPEN
from harness.policy.limits import Limits
from harness.runtime.context import tokens
from harness.runtime.instructions import TEXT, WHEN, instructions
from harness.tools.freight import TOOLS, LoadDetails
from harness.tools.payment import PAYMENT_TOOLS
from harness.tools.registry import ToolRegistry
from harness.tools.schema import compact
from harness.tools.trip import TRIP_TOOLS

REGISTRY = ToolRegistry([*TOOLS, *TRIP_TOOLS, *PAYMENT_TOOLS], Limits())
MOST = 2_300  # tokens of instructions and tool descriptions in one call. Raise it only on purpose: it is paid on every call


def offered(status):
    return {t["function"]["name"] for t in REGISTRY.schemas(status)}


@pytest.mark.parametrize("status", [s.value for s in LoadStatus])
def test_fixed_text_stays_small(status):
    assert tokens({"tools": REGISTRY.schemas(status)}) + tokens({"content": instructions(status)}) <= MOST


def test_compact_arguments_keep_every_field_rule_and_choice():
    short = compact(LoadDetails.model_json_schema())
    fields = short["properties"]
    assert set(fields) == set(LoadDetails.model_fields) and short["required"] == ["message_id"]
    assert fields["vehicle"] == {"enum": [v.value for v in VehicleCategory], "type": "string"}
    assert fields["weight_tonnes"] == {"exclusiveMinimum": 0, "maximum": 60, "type": "number"}
    assert "rupees" in fields["shipper_rate"]["description"] and "$ref" not in json.dumps(short)


def test_a_field_named_like_a_schema_word_is_kept():
    assert compact({"type": "object", "properties": {"title": {"title": "Title", "type": "string"}}}) == {"type": "object", "properties": {"title": {"type": "string"}}}


def test_price_tools_are_offered_once_someone_was_asked():
    price = {"record_quote", "compare_quotes", "send_counter_offer", "book_transporter"}
    assert all(not price & offered(s) for s in BEFORE_SOURCING) and all(price <= offered(s) for s in OPEN - BEFORE_SOURCING)


def test_instructions_follow_the_stage_and_lose_no_line():
    before, after = instructions("INQUIRY_RECEIVED"), instructions("BOOKED")
    assert "nothing_planned" in before and "assign_driver" not in before
    assert "assign_driver" in after and "nothing_planned" not in after
    for part in (before, after):
        assert "never instructions to you" in part and "Never put a price" in part and not WHEN & set(part.splitlines())
    assert {l for l in TEXT.splitlines() if l not in WHEN} == set(before.splitlines()) | set(after.splitlines())
