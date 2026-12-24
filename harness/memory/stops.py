"""The two things that stop the agent for a whole broker: the stop switch, and the daily limit on AI use.

Both are read from the database each time, so they hold across a restart and for whoever is connected to it.
"""
from datetime import datetime, time, timezone
from typing import Optional

from ..policy.limits import IST, Limits

SCHEMA = """
CREATE TABLE IF NOT EXISTS pauses(seq INTEGER PRIMARY KEY, by TEXT NOT NULL, at TEXT NOT NULL, ended_at TEXT);
CREATE INDEX IF NOT EXISTS model_calls_by_time ON model_calls(created_at);
CREATE INDEX IF NOT EXISTS events_by_kind ON events(kind);
"""
# Part of the same statement that claims a message, so a pause can never fall between looking and sending.
NOT_PAUSED = "NOT EXISTS (SELECT 1 FROM pauses WHERE ended_at IS NULL)"
HISTORY = ("sending_paused", "sending_resumed", "person_deleted", "driver_deleted")


def paused(store) -> Optional[dict]:
    return store.row("SELECT by, at FROM pauses WHERE ended_at IS NULL")


def _who(store) -> str:
    return store.actor["name"] if store.actor else "the terminal"


def pause(store):
    with store.tx():
        if not paused(store):
            store.insert("pauses", by=_who(store), at=store.now())
            store.event(None, "sending_paused", by=_who(store))


def resume(store, limits: Limits):
    """Held messages count as due now. So those written by the agent keep to night hours, and the wait for prices starts when a request goes out."""
    with store.tx():
        if not paused(store):
            return
        store.db.execute("UPDATE pauses SET ended_at=? WHERE ended_at IS NULL", (store.now(),))
        due = limits.send_time(store.clock()).astimezone(timezone.utc).isoformat(timespec="seconds")
        store.db.execute("UPDATE messages SET send_after=? WHERE direction='out' AND status='queued' AND kind!='approved' AND send_after<?", (due, due))
        store.event(None, "sending_resumed", by=_who(store))


def _day_start(store) -> str:
    today = store.clock().astimezone(IST).date()
    return datetime.combine(today, time.min, IST).astimezone(timezone.utc).isoformat(timespec="seconds")


def used_today(store) -> dict:
    return store.row("SELECT COALESCE(SUM(tokens),0) AS tokens, COALESCE(SUM(cost),0.0) AS cost FROM model_calls WHERE created_at>=?", _day_start(store))


def limit_reached(store, limits: Limits) -> bool:
    """Tokens count as well as dollars, because free models report no cost."""
    used = used_today(store)
    return used["tokens"] >= limits.tokens_per_day or used["cost"] >= limits.dollars_per_day


def ai_stopped(store, limits: Limits) -> bool:
    """Asked before every call to a model. The broker is told once a day that the limit was reached."""
    if paused(store):
        return True
    if not limit_reached(store, limits):
        if store.row("SELECT 1 FROM alerts WHERE kind='daily_limit' AND status='open'"):
            store.db.execute("UPDATE alerts SET status='resolved' WHERE kind='daily_limit' AND status='open'")
        return False
    with store.tx():
        if not store.row("SELECT 1 FROM alerts WHERE kind='daily_limit' AND created_at>=?", _day_start(store)):
            store.alert(None, "daily_limit", "The AI reached its limit for today. Loads are waiting and carry on by themselves after midnight. "
                                             "New messages are still saved, and you can still approve.")
    return True


def history(store) -> list[dict]:
    """Who used the switch or deleted someone's data, newest first."""
    marks = ",".join("?" * len(HISTORY))
    return store.rows(f"SELECT seq, kind, data, created_at AS at FROM events WHERE kind IN ({marks}) ORDER BY seq DESC LIMIT 20", *HISTORY)
