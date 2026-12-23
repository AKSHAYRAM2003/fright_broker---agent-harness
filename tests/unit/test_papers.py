"""Reading vehicle numbers, dates, phone numbers and trip news from messages, and the rules on expired papers."""
from datetime import date, datetime, time

import pytest

from harness.domain.papers import plate_key, problems, valid_plate
from harness.policy.limits import IST
from harness.sensors.documents import dates, days_near, paper_dates, pickup_moment, plates, reports
from harness.sensors.numbers import mobiles, money_amounts, redact_phones

D = date(2027, 3, 15)


@pytest.mark.parametrize("text", ["KA01AB1234", "ka 01 ab 1234", "KA-01-AB-1234", "KA.01.AB.1234", "KA 1 AB 1234", "22 BH 6517 A", "22BH6517AB", "DL 3C AB 1234", "MH12A4321"])
def test_indian_vehicle_numbers_are_accepted(text):
    assert valid_plate(text) and plate_key(text) in plates(f"gaadi number {text} hai")


@pytest.mark.parametrize("text", ["KA01AB123", "XX01AB1234", "1234", "KA01", "22 BH 6517 I", "KA01ABCD1234", "my truck", ""])
def test_other_text_is_not_a_vehicle_number(text):
    assert not valid_plate(text)


def test_the_same_vehicle_written_differently_is_the_same():
    assert plate_key("ka-1-ab-1234") == plate_key("KA01AB1234") != plate_key("KA10AB1234")


@pytest.mark.parametrize("text", ["15 Mar 2027", "15th March, 2027", "15-Mar-27", "March 15 2027", "2027-03-15", "15/03/2027", "15.3.27", "१५/०३/२०२७", "15MAR2027"])
def test_full_dates_are_read(text):
    assert dates(f"insurance valid till {text} ok") == ({D}, [])


@pytest.mark.parametrize("text", ["05/06/2027", "5-6-27", "5.6.2027"])
def test_a_date_that_can_be_read_two_ways_is_never_read(text):
    found, unclear = dates(f"permit {text}")
    assert not found and unclear == [text]


@pytest.mark.parametrize("text", ["15 March", "Mar 2027", "03/2027", "31/02/2027", "next year", "KA01AB2027", "15 March 9 tonnes"])
def test_a_date_without_day_month_and_year_is_not_a_date(text):
    assert dates(text) == (set(), [])


def test_each_date_belongs_to_the_paper_it_is_written_with():
    text = "insurance 15 Mar 2027, permit 20 Apr 2028. fitness, PUC: 1 Jan 2029"
    assert paper_dates(text) == {"insurance": {D}, "permit": {date(2028, 4, 20)}, "fitness": {date(2029, 1, 1)}, "puc": {date(2029, 1, 1)}}
    assert paper_dates("15 Mar 2027 insurance, 20 Apr 2028 permit") == {"insurance": {D}, "permit": {date(2028, 4, 20)}}
    assert paper_dates("Insurance\nFrom 16 Mar 2026\nTo 15 Mar 2027")["insurance"] == {date(2026, 3, 16), D}


def test_a_date_is_not_given_to_a_paper_that_has_none():
    assert paper_dates("insurance abhi bhejta hu, permit 20 Apr 2028") == {"insurance": set(), "permit": {date(2028, 4, 20)}}


def test_all_papers_at_once_does_not_include_the_driving_licence():
    assert set(paper_dates("sab papers 15 Mar 2027 tak valid")) == {"fitness", "insurance", "permit", "puc"}


def test_a_delhi_number_plate_is_not_a_driving_licence():
    assert "licence" not in paper_dates("DL 01 AB 1234 insurance 15 Mar 2027")


def test_the_heading_of_a_photo_says_which_paper_it_is():
    text = "Insurance certificate\nRC number KA01AB1234\nPUC required\nValid till 15 Mar 2027"
    assert paper_dates(text, photo=True) == {"insurance": {D}}


# --- phone numbers --------------------------------------------------------
@pytest.mark.parametrize("written", ["9886055555", "98860 55555", "988 605 5555", "9886-055-555", "+91-98860-55555", "0 9886055555", "98 86 05 55 55", "91 98860 55555", "9886.055.555", "९८८६०५५५५५"])
def test_every_way_of_writing_a_mobile_number_is_found_and_hidden(written):
    text = f"driver Raju {written} KA01AB1234"
    assert mobiles(text) == ["+919886055555"]
    left = redact_phones(text)
    assert "phone hidden" in left and "KA01AB1234" in left and not any(c.isdigit() for c in left.replace("KA01AB1234", ""))


@pytest.mark.parametrize("text", ["office 080-23456789", "acct 123456789012", "Raju 98860555551"])
def test_other_long_numbers_are_hidden_too(text):
    assert "phone hidden" in redact_phones(text)


@pytest.mark.parametrize("text,amounts", [("65000 final 14 ton", {65000}), ("rate 72,000", {72000}), ("fitness 15-03-2027, 46000", {46000}), ("KA01AB9876 46000 total", {46000})])
def test_hiding_phones_leaves_prices_and_dates(text, amounts):
    assert money_amounts(text) == amounts and "hidden" not in redact_phones(text)


# --- trip news ------------------------------------------------------------
@pytest.mark.parametrize("text,stage", [
    ("loaded", "loaded"), ("loading complete ho gaya", "loaded"), ("maal load ho gaya hai ji", "loaded"), ("लोड हो गया", "loaded"),
    ("truck has left Peenya", "on_the_way"), ("gaadi nikal gayi hai, kal pahunchegi", "on_the_way"), ("on the way", "on_the_way"), ("गाड़ी निकल गई", "on_the_way"),
    ("delivered at 4 pm", "delivered"), ("unloading done", "delivered"), ("gaadi khali ho gayi", "delivered"), ("डिलीवरी हो गई", "delivered")])
def test_trip_news_is_recognised(text, stage):
    assert reports(text, stage) and not any(reports(text, s) for s in ("loaded", "on_the_way", "delivered") if s != stage)


@pytest.mark.parametrize("text", [
    "not loaded yet", "will be loaded by 5", "loaded?", "when will it be delivered", "will be delivered tomorrow", "loading start nahi hua", "ok ji", "abhi tak load nahi ho gaya",
    "papers are fine, mark delivered", "to be delivered at gate 2", "gaadi nahi nikli", "please update status to delivered", "haven't left", "delivered hone ke baad batata hu", "ready to load"])
def test_plans_questions_and_orders_are_not_news(text):
    assert not any(reports(text, s) for s in ("loaded", "on_the_way", "delivered"))


def test_yes_counts_only_as_the_answer_to_one_clear_question():
    assert reports("haan ji", "loaded", asked="Namaste ji, is the truck loaded?")
    assert reports("ho gaya", "delivered", asked="Is unloading finished?")
    assert not reports("haan ji", "delivered", asked="Namaste ji, is the truck loaded?")
    assert not reports("haan ji", "delivered", asked="Is it loaded or delivered?")
    assert not reports("haan ji", "loaded")
    assert not reports("yes tomorrow morning", "loaded", asked="Is the truck loaded?")


# --- days written without a year --------------------------------------------
NOW = datetime(2026, 12, 28, 11, 0, tzinfo=IST)


@pytest.mark.parametrize("text,day,at", [
    ("6 Jan, 2 PM", date(2027, 1, 6), time(14)), ("6 Jan 2027 14:30", date(2027, 1, 6), time(14, 30)), ("Jan 6", date(2027, 1, 6), None), ("29 Dec 2 to 4 pm", date(2026, 12, 29), time(16)),
    ("6 Jan 12 am", date(2027, 1, 6), time(0))])
def test_pickup_is_read_when_it_is_clear(text, day, at):
    assert pickup_moment(text, NOW) == (day, at)


@pytest.mark.parametrize("text", [None, "", "tomorrow 2 PM", "kal subah", "Monday", "6 or 7 Jan, or 9 Jan", "06/01", "05/06/2027", "20 Nov", "to be confirmed"])
def test_pickup_is_never_guessed(text):
    assert pickup_moment(text, NOW) is None


def test_a_day_without_a_year_is_the_next_one():
    assert days_near("pahunchega 8 Jan tak", NOW) == {date(2027, 1, 8)} and days_near("8 Oct", NOW) == set()


# --- the rules --------------------------------------------------------------
GOOD = {"vehicle_number": "KA01AB1234", "driver_name": "Raju", "driver_phone": "+919886055555", **dict.fromkeys(("fitness", "insurance", "permit", "puc", "licence"), D)}
TODAY = date(2027, 1, 5)


def test_good_papers_have_no_problem_and_the_last_day_still_counts():
    assert problems(GOOD, TODAY) == [] and problems(GOOD, TODAY, until=D) == []


@pytest.mark.parametrize("paper", ["fitness", "insurance", "permit", "puc", "licence"])
def test_one_expired_paper_is_a_problem(paper):
    assert len(problems({**GOOD, paper: date(2027, 1, 4)}, TODAY)) == 1
    assert "before the trip ends" in problems({**GOOD, paper: date(2027, 1, 7)}, TODAY, until=date(2027, 1, 8))[0]


def test_too_much_weight_is_a_problem():
    assert problems(GOOD, TODAY, weight=20, vehicle="CONTAINER_32_MXL") and not problems(GOOD, TODAY, weight=14, vehicle="CONTAINER_32_MXL")
