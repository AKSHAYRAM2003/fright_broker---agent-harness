"""Photos of delivery receipts, and damage or shortage people mention. What was decided about each, and by whom."""
from typing import Optional

from ..domain.stages import HAS_TRIP
from ..domain.schemas import LoadStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS proofs(message_id TEXT PRIMARY KEY REFERENCES messages(id), load_id TEXT NOT NULL REFERENCES loads(id), status TEXT NOT NULL,
  problems TEXT NOT NULL, marks_seen INTEGER NOT NULL DEFAULT 0, times_read INTEGER NOT NULL DEFAULT 0, note TEXT, decided_by TEXT, decided_at TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS damage_notes(message_id TEXT NOT NULL REFERENCES messages(id), load_id TEXT NOT NULL REFERENCES loads(id), note TEXT, decided_by TEXT, decided_at TEXT,
  created_at TEXT NOT NULL, PRIMARY KEY(load_id, message_id));
"""
# proofs.status: review (the broker decides), verified (by the app), accepted (by the broker), refused (a new one was asked for), replaced (a better one came)


def all_proofs(store, load_id: str) -> list[dict]:
    return store.rows("SELECT * FROM proofs WHERE load_id=? ORDER BY rowid", load_id)


def in_review(store, load_id: str) -> list[dict]:
    return [p for p in all_proofs(store, load_id) if p["status"] == "review"]


def open_damage(store, load_id: str) -> list[dict]:
    return store.rows("SELECT * FROM damage_notes WHERE load_id=? AND decided_at IS NULL ORDER BY rowid", load_id)


def for_model(store, load: dict) -> dict:
    if load["status"] not in HAS_TRIP or LoadStatus(load["status"]) not in (LoadStatus.DELIVERED, LoadStatus.POD_VERIFIED, LoadStatus.CLOSED):
        return {}
    return {"receipt": "verified" if load["status"] != LoadStatus.DELIVERED.value else "the broker is looking at it" if in_review(store, load["id"]) else "not received"}


def stage_time(store, load_id: str, status: str) -> Optional[str]:
    """When the load last reached a stage."""
    return store.row("SELECT MAX(created_at) AS at FROM events WHERE load_id=? AND kind='stage_changed' AND json_extract(unseal(data),'$.to')=?", load_id, status)["at"]
