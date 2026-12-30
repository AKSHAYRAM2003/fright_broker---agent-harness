"""SQLite state for one broker. One file per broker keeps tenants fully apart.

Only one worker may run the agent and send messages for a file. Others may read, and save what a person did: the dashboard API
through a `Harness(worker=False)`, and the WhatsApp webhook, which only adds rows to `inbox`.
"""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from ..domain.stages import SOURCING
from ..sensors.evidence import Evidence, from_readings, typed
from . import erase, money, proofs, stops
from . import vault as vault_module
from .trips import TRIP_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY, n INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS contacts(id TEXT PRIMARY KEY, kind TEXT NOT NULL, phone TEXT UNIQUE NOT NULL, business_name TEXT,
  contact_name TEXT, lanes TEXT NOT NULL DEFAULT '[]', reliability REAL NOT NULL DEFAULT 0, verified INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS loads(id TEXT PRIMARY KEY, shipper_id TEXT NOT NULL REFERENCES contacts(id), status TEXT NOT NULL,
  origin TEXT, destination TEXT, weight_tonnes REAL, vehicle TEXT, material TEXT, pickup TEXT, customer_rate REAL, rate_basis TEXT,
  held TEXT, tokens_used INTEGER NOT NULL DEFAULT 0, token_budget INTEGER, retry_at TEXT, failures INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, load_id TEXT, contact_id TEXT NOT NULL REFERENCES contacts(id),
  direction TEXT NOT NULL, text TEXT NOT NULL, external_id TEXT UNIQUE, status TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'chat',
  send_after TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quotes(id TEXT PRIMARY KEY, load_id TEXT NOT NULL REFERENCES loads(id), transporter_id TEXT NOT NULL REFERENCES contacts(id),
  message_id TEXT UNIQUE NOT NULL REFERENCES messages(id), amount REAL NOT NULL CHECK(amount > 0), charges REAL NOT NULL DEFAULT 0 CHECK(charges >= 0),
  tolls_included INTEGER, status TEXT NOT NULL DEFAULT 'open');
CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY, load_id TEXT NOT NULL REFERENCES loads(id), tool TEXT NOT NULL, args TEXT NOT NULL,
  facts TEXT NOT NULL, warnings TEXT NOT NULL, needs_override INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', note TEXT, created_at TEXT NOT NULL,
  decided_by TEXT);
CREATE TABLE IF NOT EXISTS trips(id TEXT PRIMARY KEY, load_id TEXT UNIQUE NOT NULL REFERENCES loads(id), transporter_id TEXT NOT NULL,
  approval_id TEXT UNIQUE NOT NULL, amount REAL NOT NULL, customer_rate REAL NOT NULL, terms TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wakeups(seq INTEGER PRIMARY KEY, load_id TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, due_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS transcript(seq INTEGER PRIMARY KEY, load_id TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alerts(seq INTEGER PRIMARY KEY, load_id TEXT, kind TEXT NOT NULL, reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, load_id TEXT, kind TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS media(message_id TEXT PRIMARY KEY REFERENCES messages(id), load_id TEXT, kind TEXT NOT NULL, mime TEXT NOT NULL, content BLOB NOT NULL, remote_id TEXT,
  caption TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'waiting', readings TEXT NOT NULL DEFAULT '[]', tries INTEGER NOT NULL DEFAULT 0, retry_at TEXT);
CREATE TABLE IF NOT EXISTS inbox(seq INTEGER PRIMARY KEY, raw TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'waiting', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, text TEXT NOT NULL, created_at TEXT NOT NULL, removed_at TEXT);
CREATE TABLE IF NOT EXISTS model_calls(seq INTEGER PRIMARY KEY, load_id TEXT NOT NULL, purpose TEXT NOT NULL, model TEXT NOT NULL, tokens INTEGER NOT NULL,
  cached INTEGER NOT NULL, cost REAL, seconds REAL NOT NULL, failed TEXT, created_at TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
"""
ADDED = {"approvals": {"decided_by": "TEXT"}, "media": {"remote_id": "TEXT"}, "contacts": {"deleted_at": "TEXT", "opted_out": "INTEGER NOT NULL DEFAULT 0"},
         "messages": {"template": "TEXT NOT NULL DEFAULT 'null'", "released_by": "TEXT"}}  # columns that files made by an older version may lack
JSON_COLUMNS = {"lanes", "args", "facts", "warnings", "terms", "data", "readings", "problems", "template"}


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return "+91" + digits if len(digits) == 10 else "+" + digits


class Store:
    def __init__(self, path, clock: Callable[[], datetime], actor: Optional[dict] = None, vault: Optional[vault_module.Vault] = None):
        """`actor` is the signed-in person making changes; their name goes on every audit entry. With a `vault`, people's data is encrypted in the file:
        `rows`, `insert` and `update` do it by themselves, and SQL written by hand uses `seal(?)` and `unseal(column)`."""
        self.path = Path(path)
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA secure_delete = ON")  # what is deleted or replaced is overwritten in the file, not just forgotten
        self.db.execute("PRAGMA journal_mode = WAL")  # people can read while the agent writes
        self.db.executescript(SCHEMA + stops.SCHEMA + erase.SCHEMA + TRIP_SCHEMA + proofs.SCHEMA + money.SCHEMA + vault_module.SCHEMA)
        for table, columns in ADDED.items():
            have = {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for name, kind in columns.items():
                if name not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        self.clock, self.actor, self.vault = clock, actor, vault
        vault_module.prepare(self)

    def close(self):
        self.db.close()

    # --- basics ---------------------------------------------------------
    def now(self) -> str:
        return self.clock().astimezone(timezone.utc).isoformat(timespec="seconds")

    @contextmanager
    def tx(self):
        """All-or-nothing. Nested calls join the outer transaction."""
        if self.db.in_transaction:
            yield
            return
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def rows(self, sql: str, *args) -> list[dict]:
        out = []
        for r in self.db.execute(sql, args):
            d = dict(r)
            if self.vault:
                for k in vault_module.NAMES & d.keys():
                    d[k] = self.vault.unseal(d[k])
            for k in JSON_COLUMNS & d.keys():
                d[k] = json.loads(d[k])
            out.append(d)
        return out

    def row(self, sql: str, *args) -> Optional[dict]:
        found = self.rows(sql, *args)
        return found[0] if found else None

    def _saved(self, table: str, values: dict) -> dict:
        """Values as they are written to the file."""
        values = {k: json.dumps(v, ensure_ascii=False) if k in JSON_COLUMNS else v for k, v in values.items()}
        return {k: self.vault.seal(v) if k in vault_module.SEALED.get(table, ()) else v for k, v in values.items()} if self.vault else values

    def insert(self, table: str, **values):
        values = self._saved(table, values)
        marks = ",".join("?" * len(values))
        self.db.execute(f"INSERT INTO {table}({','.join(values)}) VALUES({marks})", tuple(values.values()))

    def update(self, table: str, key: str, key_value, **values):
        values = self._saved(table, values)
        self.db.execute(f"UPDATE {table} SET {','.join(k + '=?' for k in values)} WHERE {key}=?", (*values.values(), key_value))

    def next_id(self, prefix: str) -> str:
        self.db.execute("INSERT INTO counters VALUES(?,1) ON CONFLICT(name) DO UPDATE SET n=n+1", (prefix,))
        return f"{prefix}{self.row('SELECT n FROM counters WHERE name=?', prefix)['n']}"

    def event(self, load_id: Optional[str], kind: str, **data):
        if self.actor:
            data |= {"by": self.actor["name"], "by_id": self.actor["id"]}
        self.insert("events", load_id=load_id, kind=kind, data=data, created_at=self.now())

    # --- reads ----------------------------------------------------------
    def load(self, load_id: str) -> Optional[dict]:
        return self.row("SELECT * FROM loads WHERE id=?", load_id)

    def contact(self, contact_id: str) -> Optional[dict]:
        return self.row("SELECT * FROM contacts WHERE id=?", contact_id)

    def message(self, message_id: str) -> Optional[dict]:
        return self.row("SELECT * FROM messages WHERE id=?", message_id)

    def media(self, message_id: str) -> Optional[dict]:
        return self.row("SELECT * FROM media WHERE message_id=?", message_id)

    def unread_media(self, load_id: str, contact_id: str) -> Optional[dict]:
        return self.row("SELECT d.message_id FROM media d JOIN messages m ON m.id=d.message_id WHERE d.load_id=? AND m.contact_id=? AND d.status='waiting'", load_id, contact_id)

    def evidence(self, message: dict) -> Evidence:
        media = self.media(message["id"])
        return from_readings(media["caption"], media["readings"] if media["status"] == "read" else []) if media else typed(message["text"])

    def quotes(self, load_id: str, status: Optional[str] = None) -> list[dict]:
        found = self.rows("SELECT * FROM quotes WHERE load_id=? ORDER BY rowid", load_id)
        return [q for q in found if status in (None, q["status"])]

    def trip(self, load_id: str) -> Optional[dict]:
        return self.row("SELECT * FROM trips WHERE load_id=?", load_id)

    def events(self, load_id: str) -> list[dict]:
        return self.rows("SELECT * FROM events WHERE load_id=? ORDER BY seq", load_id)

    def transcript(self, load_id: str) -> list[dict]:
        return [json.loads(r["message"]) for r in self.rows("SELECT message FROM transcript WHERE load_id=? ORDER BY seq", load_id)]

    def last_inbound(self, load_id: str, contact_id: str) -> Optional[dict]:
        return self.row("SELECT * FROM messages WHERE load_id=? AND contact_id=? AND direction='in' ORDER BY seq DESC LIMIT 1", load_id, contact_id)

    def asked_transporters(self, load_id: str) -> list[str]:
        return [r["id"] for r in self.rows(
            "SELECT DISTINCT c.id FROM contacts c JOIN messages m ON m.contact_id=c.id WHERE m.load_id=? AND m.direction='out' "
            "AND c.kind='transporter' AND m.status NOT IN ('cancelled','failed') ORDER BY c.id", load_id)]

    def may_belong(self, contact_id: str, load_id: str) -> bool:
        """Whether this person is part of the load: its shipper, or a transporter asked for or carrying it."""
        load, trip = self.load(load_id), self.trip(load_id)
        return contact_id == load["shipper_id"] or (trip["transporter_id"] == contact_id if trip else load["status"] in SOURCING and contact_id in self.asked_transporters(load_id))

    def notes(self) -> list[dict]:
        return self.rows("SELECT * FROM notes WHERE removed_at IS NULL ORDER BY rowid")

    def stop_waiting(self, load_id: str):
        """Cancels reminders and unsent agent messages once sourcing is over."""
        self.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND kind IN ('timer','nothing_planned','prices_due') AND status='pending'", (load_id,))
        self.db.execute("UPDATE messages SET status='cancelled' WHERE load_id=? AND direction='out' AND kind!='approved' AND status IN ('queued','waiting')", (load_id,))

    # --- writes shared by several parts ---------------------------------
    def append_transcript(self, load_id: str, message: dict):
        self.insert("transcript", load_id=load_id, message=json.dumps(message, ensure_ascii=False))

    def wake(self, load_id: str, kind: str, data: dict, due_at: Optional[str] = None):
        self.insert("wakeups", load_id=load_id, kind=kind, data=data, due_at=due_at or self.now())

    def alert(self, load_id: Optional[str], kind: str, reason: str):
        """Tell the broker once; repeats of an open alert are not stacked up."""
        if self.row("SELECT 1 FROM alerts WHERE load_id IS ? AND kind=? AND reason=seal(?) AND status='open'", load_id, kind, reason):
            return
        self.insert("alerts", load_id=load_id, kind=kind, reason=reason, created_at=self.now())
        self.event(load_id, "broker_alerted", alert=kind, reason=reason)

    def model_used(self, load_id: str, purpose: str, *answers):
        """Counts model answers, and unusable ones paid for on the way, against the load's budget and records what they cost."""
        for usage in [u for a in answers for u in (*a.wasted, a)]:
            self.insert("model_calls", load_id=load_id, purpose=purpose, model=usage.model, tokens=usage.tokens, cached=usage.cached, cost=usage.cost,
                        seconds=round(usage.seconds, 2), failed="; ".join(usage.failed) or None, created_at=self.now())
            self.db.execute("UPDATE loads SET tokens_used=tokens_used+? WHERE id=?", (usage.tokens, load_id))

    def queue_message(self, load_id: str, contact_id: str, text: str, kind: str, send_after: str, template: Optional[dict] = None) -> str:
        """kind: chat (free text), request (fixed template), approved (from an approval card) or opener (asks them to reply, see window.py).

        `template` says how to send the same words to someone who has not written for a day."""
        message_id = self.next_id("M")
        self.insert("messages", id=message_id, load_id=load_id, contact_id=contact_id, direction="out", text=text, status="queued",
                    kind=kind, send_after=send_after, template=template, created_at=self.now())
        self.event(load_id, "message_queued", message_id=message_id, to=contact_id, text=text, message_kind=kind, send_after=send_after)
        return message_id
