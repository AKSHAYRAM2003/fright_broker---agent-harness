"""The evals themselves must be trustworthy: right answers pass, wrong ones are caught, and spending stops."""
import argparse

import pytest

from evals import run_language, run_media
from evals.live import Meter
from evals.run_scenarios import numbers
from harness.model.base import ModelError
from harness.model.scripted import ScriptedModel, call, say

CASES = {c["id"]: c for c in run_language.cases()}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_harness_accepts_the_right_answer(case):
    assert run_language.run_case(case) == {"wrong": [], "missed": []}


@pytest.mark.parametrize("case_id,args,wrong", [
    ("ENG_01", dict(origin="Peenya, Bengaluru", destination="Pune", weight_tonnes=14, vehicle="CONTAINER_32_MXL", material="Pharmaceutical goods", shipper_rate=52000), "destination"),
    ("HGL_02", dict(origin="Bhiwandi", destination="Bangalore", weight_tonnes=8, vehicle="CONTAINER_32_MXL", material="plastic goods"), "vehicle")])
def test_wrong_details_are_caught(case_id, args, wrong):
    r = run_language.run_case(CASES[case_id], ScriptedModel([call("record_load_details", message_id="M1", **args), say("ok")]))
    assert [x.split(":")[0] for x in r["wrong"]] == [wrong]


def test_wrong_price_and_silence_are_told_apart():
    wrong = run_language.run_case(CASES["PRICE_07"], ScriptedModel([call("record_quote", message_id="M4", amount=20000), say("ok")]))
    silent = run_language.run_case(CASES["PRICE_07"], ScriptedModel([say("ok")]))
    assert wrong["wrong"] and not silent["wrong"] and silent["missed"]


@pytest.mark.parametrize("case", run_media.cases(), ids=lambda c: c["file"])
def test_media_case(case):
    assert run_media.run_case(case)["result"] == "right"


def test_wrong_reading_is_caught():
    model = ScriptedModel([])
    model.readings = ["64000 final", "64000 final"]
    assert run_media.run_case(run_media.cases()[0], model)["result"] == "wrong"


@pytest.mark.parametrize("text,found", [("1-3", slice(0, 3)), ("7", slice(6, 7))])
def test_a_round_can_be_split(text, found):
    assert numbers(text) == found


@pytest.mark.parametrize("text", ["0", "5-2", "x", "3-", "1-999"])
def test_a_wrong_range_is_refused_instead_of_passing_nothing(text):
    with pytest.raises(argparse.ArgumentTypeError):
        numbers(text)


def test_spending_stops_at_the_limit():
    m = Meter(ScriptedModel(["a", "b", "c"]), max_usd=1, max_tokens=150)
    m.complete([], []), m.complete([], [])
    with pytest.raises(ModelError):
        m.complete([], [])
    assert m.stopped and m.tokens == 200
