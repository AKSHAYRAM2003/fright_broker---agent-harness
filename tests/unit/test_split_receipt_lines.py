"""Some readers put a printed label and its value on two lines. That must change nothing."""
from datetime import date

import pytest

from harness.sensors.proof import differ, receipt_problems

ONE_LINE = """Lorry receipt
LORRY RECEIPT
LR No. 4471
From Peenya
To Bhiwandi
Vehicle No. KA 01 AB 1234
Packages 120 boxes
Damage / shortage, if any: NIL
Received on: 8 Jan 2026
[receiver stamp]
[receiver signature]
[no remarks]"""
SPLIT = ONE_LINE.replace("Packages 120", "Packages\n120").replace("any: NIL", "any:\nNIL").replace("on: 8", "on:\n8").replace("No. KA", "No.\nKA")


def problems(text):
    return receipt_problems(text, "KA01AB1234", ["Peenya"], ["Bhiwandi"], date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 8))[0]


def test_the_same_receipt_in_two_layouts_agrees():
    assert not differ([ONE_LINE, SPLIT]) and problems(ONE_LINE) == problems(SPLIT) == {}


@pytest.mark.parametrize("gap", ["\n", "\n\n", " \n "])
def test_a_wrong_receiving_day_is_found_in_both_layouts(gap):
    assert set(problems(SPLIT.replace("Received on:\n8", f"Received on:{gap}5"))) == {"date"}


@pytest.mark.parametrize("was, now", [("8 Jan", "7 Jan"), ("120 boxes", "118 boxes"), ("KA\n", "KA\n"), ("NIL", "2 boxes short")])
def test_a_real_difference_still_goes_to_the_broker(was, now):
    assert differ([ONE_LINE, SPLIT.replace(was, now)]) is (was != now)


def test_fewer_packages_received_than_sent_is_found_in_both_layouts():
    text = SPLIT.replace("Received on:\n8 Jan 2026", "Received:\n118 boxes\nReceived on:\n8 Jan 2026")
    assert "damage" in problems(text)


def test_a_stamp_followed_by_another_field_is_left_alone():
    assert not differ([ONE_LINE, ONE_LINE.replace("[receiver stamp]", "RECEIVED\nBHIWANDI\n[receiver stamp]")])
