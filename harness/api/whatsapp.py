"""Every broker's own WhatsApp number, and the one address where Meta delivers messages for all of them.

A broker without a number works with simulated messages. Once they connect one, nothing can be simulated for them again, so a made-up
message can never lead to a real one. The access token is saved encrypted and is never sent to the browser.
"""
import hmac
import json
import logging
import sqlite3
from dataclasses import dataclass
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..channels import whatsapp
from ..channels.account import MetaAccount
from ..channels.base import ChannelError, DownloadError
from ..domain.stages import AFTER, IN_PROGRESS, OPEN
from ..memory.store import Store, normalize_phone
from ..runtime import inbox

HOOK, MAX_HOOK = "/webhooks/whatsapp", 4 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS whatsapp(broker_id TEXT PRIMARY KEY REFERENCES brokers(id), number_id TEXT UNIQUE, account_id TEXT, number TEXT, name TEXT, token TEXT,
  templates TEXT NOT NULL DEFAULT '{}', only_numbers TEXT, connected_at TEXT NOT NULL);
"""
log = logging.getLogger("harness.whatsapp")


@dataclass(frozen=True)
class MetaApp:
    """HappyFreight's own app at Meta. All brokers' numbers deliver through it."""
    secret: str
    verify_token: str
    transport: Optional[httpx.BaseTransport] = None

    @classmethod
    def from_env(cls, env) -> "Optional[MetaApp]":
        secret, verify = env.get("WHATSAPP_APP_SECRET"), env.get("WHATSAPP_VERIFY_TOKEN")
        return cls(secret, verify) if secret and verify else None


class Disconnected:
    """In the place of a number that was taken away. Nothing goes out, and the broker is told for each message."""
    number_id = None

    def send(self, phone, text, key):
        raise ChannelError("WhatsApp is not connected. Connect it in Settings.")

    def download(self, remote_id):
        raise DownloadError("WhatsApp is not connected.")


class Connections:
    def __init__(self, accounts, app: Optional[MetaApp], vault, simulated):
        self.accounts, self.app, self.vault, self.simulated = accounts, app, vault, simulated
        self._open: dict[str, tuple] = {}
        with accounts._db() as db:
            db.executescript(SCHEMA)

    def _row(self, broker_id: str) -> Optional[dict]:
        with self.accounts._db() as db:
            r = db.execute("SELECT * FROM whatsapp WHERE broker_id=?", (broker_id,)).fetchone()
        return dict(r) if r else None

    def ever(self, broker_id: str) -> bool:
        return self._row(broker_id) is not None

    def _only(self, row: dict) -> Optional[list[str]]:
        return json.loads(self.vault.unseal(row["only_numbers"])) if row["only_numbers"] else None

    def channel(self, broker_id: str):
        """What this broker's worker sends with. Asked before each round, so a change works within seconds."""
        row = self._row(broker_id)
        if not row:
            return self.simulated
        if not row["number_id"] or not self.app or not self.vault:
            return Disconnected()
        known = self._open.get(broker_id)
        if not known or known[0] != row:
            ready = set(json.loads(row["templates"]).values()) == {"APPROVED"}
            known = self._open[broker_id] = (row, whatsapp.WhatsApp(self.vault.unseal(row["token"]), row["number_id"], self._only(row), self.app.transport, row["name"], ready))
        return known[1]

    def view(self, broker_id: str, owner: bool) -> dict:
        row = self._row(broker_id)
        if not row:
            return {"state": "simulated", "possible": bool(self.app)}
        if not row["number_id"]:
            return {"state": "disconnected", "possible": bool(self.app)}
        return {"state": "connected", "possible": bool(self.app), "number": row["number"], "name": row["name"], "connected_at": row["connected_at"],
                "templates": [{"name": n, "status": s} for n, s in json.loads(row["templates"]).items()], "only": (self._only(row) or []) if owner else []}

    def state(self, broker_id: str) -> str:
        return self.view(broker_id, False)["state"]

    def connect(self, broker_id: str, token: str, number_id: str, account_id: str, only: list[str]):
        if not self.app:
            raise ValueError("This HappyFreight service is not set up for WhatsApp yet. See docs/WHATSAPP.md.")
        if not self.vault:
            raise ValueError("People's data has to be encrypted first. Whoever runs this service makes a DATA_KEY: python -m harness.memory.vault new")
        if not (number_id.isascii() and number_id.isdigit() and account_id.isascii() and account_id.isdigit()):
            raise ValueError("The number ID and the account ID have only digits. They are not the phone number itself.")
        with self.accounts._db() as db:
            taken = db.execute("SELECT 1 FROM whatsapp WHERE number_id=? AND broker_id!=?", (number_id, broker_id)).fetchone()
        if taken:
            raise ValueError("This number is already connected to another account.")
        try:
            meta = MetaAccount(token, self.app.transport)
            number, name = meta.number(number_id, account_id)
            meta.subscribe(account_id)
            found = meta.templates(account_id)
        except ChannelError as e:
            raise ValueError(str(e)) from None
        try:
            with self.accounts._db() as db:
                db.execute("INSERT OR REPLACE INTO whatsapp VALUES(?,?,?,?,?,?,?,?,?)", (
                    broker_id, number_id, account_id, number, name, self.vault.seal(token), json.dumps(found), self._sealed(only), self.accounts._at()))
        except sqlite3.IntegrityError:
            raise ValueError("This number is already connected to another account.") from None

    def _sealed(self, only: list[str]) -> Optional[str]:
        return self.vault.seal(json.dumps([normalize_phone(n) for n in only if n.strip()])) if any(n.strip() for n in only) else None

    def _connected(self, broker_id: str) -> dict:
        row = self._row(broker_id)
        if not row or not row["number_id"] or not self.app or not self.vault:
            raise ValueError("WhatsApp is not connected.")
        return row

    def check(self, broker_id: str):
        """Asks Meta again about the number and the templates."""
        row = self._connected(broker_id)
        try:
            meta = MetaAccount(self.vault.unseal(row["token"]), self.app.transport)
            number, name = meta.number(row["number_id"], row["account_id"])
            found = meta.templates(row["account_id"])
        except ChannelError as e:
            raise ValueError(str(e)) from None
        with self.accounts._db() as db:
            db.execute("UPDATE whatsapp SET number=?, name=?, templates=? WHERE broker_id=? AND number_id=?", (number, name, json.dumps(found), broker_id, row["number_id"]))

    def limit_to(self, broker_id: str, only: list[str]):
        self._connected(broker_id)
        with self.accounts._db() as db:
            db.execute("UPDATE whatsapp SET only_numbers=? WHERE broker_id=?", (self._sealed(only), broker_id))

    def disconnect(self, broker_id: str):
        self._connected(broker_id)
        with self.accounts._db() as db:
            db.execute("UPDATE whatsapp SET number_id=NULL, account_id=NULL, token=NULL, only_numbers=NULL, templates='{}' WHERE broker_id=?", (broker_id,))
        self._open.pop(broker_id, None)

    def owners_of(self, number_ids) -> dict[str, str]:
        with self.accounts._db() as db:
            return {r["number_id"]: r["broker_id"] for r in db.execute("SELECT number_id, broker_id FROM whatsapp WHERE number_id IS NOT NULL") if r["number_id"] in number_ids}


class Connect(BaseModel):
    token: str = Field(min_length=1, max_length=1000)
    number_id: str = Field(min_length=1, max_length=32)
    account_id: str = Field(min_length=1, max_length=32)
    only: list[str] = Field([], max_length=50)


class Only(BaseModel):
    only: list[str] = Field(max_length=50)


def add_routes(api, desk, person, owner, connections: Connections):
    @api.get("/whatsapp")
    def show(user=Depends(person)):
        return connections.view(user["broker_id"], user["role"] == "owner")

    @api.post("/whatsapp")
    def connect(b: Connect, user=Depends(owner)):
        if not connections.ever(user["broker_id"]):
            with desk(user) as h:
                going = [l["id"] for l in h.store.rows("SELECT id, status FROM loads") if l["status"] in OPEN | IN_PROGRESS | AFTER]
            if going:
                raise ValueError(f"Cancel or close your test loads first ({', '.join(going[:5])}), so that they never write to real people.")
        connections.connect(user["broker_id"], b.token.strip(), b.number_id.strip(), b.account_id.strip(), b.only)
        with desk(user, changes=True) as h:
            h.store.event(None, "whatsapp_connected")
        return {"ok": True}

    @api.patch("/whatsapp")
    def limit(b: Only, user=Depends(owner)):
        connections.limit_to(user["broker_id"], b.only)
        return {"ok": True}

    @api.post("/whatsapp/check")
    def check(user=Depends(owner)):
        connections.check(user["broker_id"])
        return {"ok": True}

    @api.delete("/whatsapp")
    def disconnect(user=Depends(owner)):
        connections.disconnect(user["broker_id"])
        with desk(user, changes=True) as h:
            h.store.event(None, "whatsapp_disconnected")
        return {"ok": True}


def add_webhook(app: FastAPI, connections: Connections, workers, clock, vault):
    """Answers only after saving, so Meta sends again whatever we could not keep."""
    if not connections.app:
        return
    secret, verify = connections.app.secret, connections.app.verify_token

    @app.get(HOOK)
    def confirm(request: Request):
        q = request.query_params
        if q.get("hub.mode") != "subscribe" or not hmac.compare_digest(q.get("hub.verify_token", "").encode(), verify.encode()):
            raise HTTPException(403)
        return Response(q.get("hub.challenge", ""), media_type="text/plain")

    @app.post(HOOK)
    async def deliver(request: Request):
        raw = await request.body()
        if not whatsapp.signed(raw, request.headers.get("x-hub-signature-256"), secret):
            raise HTTPException(401)
        await run_in_threadpool(save, raw)
        return Response()

    def save(raw: bytes):
        try:
            parts = whatsapp.by_number(json.loads(raw))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return log.error("a delivery from Meta could not be read: %s", type(e).__name__)  # sending it again would not help
        for number_id, broker_id in connections.owners_of(parts).items():
            store = Store(workers.path(broker_id), clock, vault=vault)
            try:
                inbox.save(store, json.dumps(parts[number_id]))
            finally:
                store.close()
            if broker_id in workers.running:
                workers.running[broker_id].wake()
