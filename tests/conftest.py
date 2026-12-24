import functools
import os
from datetime import datetime, timedelta, timezone

import pytest

from harness.channels.simulated import SimulatedWhatsApp
from harness.memory.directory import seed_transporters
from harness.memory.store import Store
from harness.memory.vault import Vault, new_key
from harness.policy.limits import Limits
from harness.model.scripted import ScriptedModel
from harness.runtime.harness import Harness

if os.environ.get("TEST_ENCRYPTED"):  # the same tests with every broker's file encrypted; CI runs both
    _open, _vault = Store.__init__, Vault(new_key())

    @functools.wraps(_open)
    def _encrypted(self, *a, vault=None, **kw):
        _open(self, *a, vault=vault or _vault, **kw)
    Store.__init__ = _encrypted

SHIPPER = "+919000011111"
SHARMA = "+919845012345"  # TR_01
PATIL = "+919448034567"  # TR_03
FULL = "Need 32ft MXL from Peenya to Bhiwandi tomorrow 2 PM, 14 MT pharma. Rate 52k."


class Clock:
    """Moves a little on every look, as a real one does. With a still clock, code that compared two looks passed here and never worked outside."""

    def __init__(self):
        self.t = datetime(2026, 1, 5, 5, 30, tzinfo=timezone.utc)  # 11:00 IST

    def __call__(self):
        self.t += timedelta(microseconds=1)
        return self.t

    def forward(self, **kw):
        self.t += timedelta(**kw)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make(tmp_path, clock):
    """make(*steps) -> Harness on one database file; call it again to simulate a restart.

    Bookings do not wait for other prices here, so each test can stay on its own rule. test_price_wait.py covers the wait."""
    channel = SimulatedWhatsApp()

    def _make(*steps, **kw):
        store = Store(tmp_path / "broker.db", clock)
        seed_transporters(store)
        kw.setdefault("limits", Limits(price_wait_minutes=0))
        return Harness(store, ScriptedModel(steps), kw.pop("channel", channel), clock, **kw)

    return _make
