import pytest

from harness.sensors.leaks import outbound_problems
from harness.sensors.numbers import is_per_tonne, money_amounts, redact_phones


@pytest.mark.parametrize("text,amount", [
    ("46k final", 46000), ("rate 55,000", 55000), ("४८००० रुपये", 48000), ("೩೮ ಸಾವಿರ", 38000),
    ("48 hazaar", 48000), ("48 हजार", 48000), ("1.2 lakh", 120000), ("₹1,25,000", 125000), ("46.5k", 46500),
])
def test_reads_indian_money_formats(text, amount):
    assert amount in money_amounts(text)


@pytest.mark.parametrize("text", [
    "ok sir will check", "32ft MXL 14 MT", "call 98450 12345", "+919845012345",
    "truck KA01AB1234", "KA 01 AB 1234 ready", "loading 05/01/2026", "2 PM",
])
def test_other_numbers_are_not_money(text):
    assert money_amounts(text) == set()


@pytest.mark.parametrize("text", ["2800 per ton", "2800 pmt", "2800/MT", "2800 प्रति टन", "2800 per tonne final"])
def test_detects_per_tonne_rates(text):
    assert is_per_tonne(text)


def test_total_rate_is_not_per_tonne():
    assert not is_per_tonne("46k for 14 ton load")


def test_phone_numbers_are_hidden_but_prices_stay():
    out = redact_phones("call +91 98450 12345 or 9845012345, rate 46000")
    assert "98450" not in out and "46000" in out


@pytest.mark.parametrize("text", [
    "Can you do ₹48,000?", "Can you do 48k?", "rate 48000 ok?", "our margin is low", "forty eight thousand ok?",
    "48 hazaar chalega?", "customer is paying 52 for this", "Your truck is booked", "Load is for Acme Pharma",
    "talk to him on 9000011111",
])
def test_blocks_money_commitments_and_other_party_details(text):
    assert outbound_problems(text, secret_amounts=[52000], private_names=["Acme Pharma"])


@pytest.mark.parametrize("text", [
    "Namaste ji, please share your best rate for the 32ft MXL load.",
    "Please confirm the pickup location and weight in tonnes.",
    "Is the 14 MT load going in a 10 wheeler?",
])
def test_allows_ordinary_questions(text):
    assert outbound_problems(text, secret_amounts=[52000], private_names=["Acme Pharma"]) == []


@pytest.mark.parametrize("text,expected", [("1 lakh 46 hazaar total", {146000}), ("1 lakh 46,000 total", {146000}), ("1.25 lakh final", {125000}), ("1 lakh", {100000}),
                                           ("ಒಟ್ಟು 1 ಲಕ್ಷ 20 ಸಾವಿರ", {120000})])
def test_lakh_and_thousand_together_are_one_amount(text, expected):
    assert money_amounts(text) == expected


@pytest.mark.parametrize("text", ["45-46k lagega", "45k se 46k", "46000 - 48000", "45 to 46 hazaar", "४५-४६ हजार"])
def test_a_price_range_is_not_a_price(text):
    assert money_amounts(text) == set()


@pytest.mark.parametrize("text", ["10-12 ton, 46k", "46k 6-7 baje loading", "46000/- final"])
def test_other_ranges_do_not_hide_the_price(text):
    assert money_amounts(text) == {46000}
