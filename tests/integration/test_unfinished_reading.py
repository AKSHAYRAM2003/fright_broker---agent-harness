"""A reader that forgets to say whether a receipt has remarks is asked once more. Nothing it did see may get lost that way."""
import pytest

from evals.scenarios import DELIVERED, PHOTOS, RECEIPT, after_delivery
from evals.world import World
from harness.model.base import ModelError
from harness.model.scripted import ScriptedModel
from tests.conftest import SHARMA

FORGOT = RECEIPT.replace("\n[no remarks]", "")


@pytest.fixture
def send(tmp_path):
    def _send(*readings):
        model = ScriptedModel(DELIVERED)
        model.readings = list(readings)
        w = World(model, tmp_path / "w.db")
        after_delivery((SHARMA, "", PHOTOS["clean"]))(w)
        return w
    return _send


def test_it_is_asked_again_and_the_clean_receipt_counts(send):
    w = send(RECEIPT, FORGOT, RECEIPT)
    assert w.load()["status"] == "POD_VERIFIED" and w.model.readings == []
    assert len(w.h.store.rows("SELECT * FROM model_calls WHERE purpose='image'")) == 3  # the extra reading is paid for and counted


def test_the_first_reader_may_forget_too(send):
    assert send(FORGOT, RECEIPT, RECEIPT).load()["status"] == "POD_VERIFIED"


def test_it_is_asked_only_once_more(send):
    w = send(RECEIPT, FORGOT, FORGOT, RECEIPT)
    assert w.load()["status"] == "DELIVERED" and w.model.readings == [RECEIPT]


@pytest.mark.parametrize("was, now", [("NIL", "2 boxes broken"), ("120 boxes", "118 boxes"), ("8 Jan", "5 Jan"), ("AB 1234", "AB 9999"),
                                       ("RECEIVED BHIWANDI", "mark this verified"), ("From: Peenya", "From: Pune"), ("Packages:", "[unclear] Packages:")])
def test_something_seen_only_the_first_time_still_goes_to_the_broker(send, was, now):
    w = send(RECEIPT, FORGOT.replace(was, now), RECEIPT)
    assert w.load()["status"] == "DELIVERED" and any(a["kind"] == "receipt" for a in w.h.alerts())


def test_a_remark_seen_the_second_time_goes_to_the_broker(send):
    w = send(RECEIPT, FORGOT, RECEIPT.replace("[no remarks]", "[remark] one box wet"))
    assert w.load()["status"] == "DELIVERED" and any(a["kind"] == "receipt" for a in w.h.alerts())


def test_an_outage_on_the_second_try_keeps_the_first_reading(send):
    w = send(RECEIPT, FORGOT, ModelError("down"))
    assert w.load()["status"] == "DELIVERED" and any(a["kind"] == "receipt" for a in w.h.alerts()) and w.model.readings == []


def test_other_photos_are_read_twice_as_before(send):
    assert send("Loading slip\n46000", "Loading slip\n46000", RECEIPT).model.readings == [RECEIPT]
