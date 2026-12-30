"""Encrypts everything in a broker's file that can name a person, so a copied file or backup tells nobody anything.

  python -m harness.memory.vault new      make the key, once. It is saved in .env as DATA_KEY and not shown

Data that is already there is encrypted at the next start. WITHOUT THE KEY THE DATA IS LOST FOR GOOD: keep a copy of .env somewhere
safe, and never in the same place as the backups. It does not help against somebody who has both the data and the key.

Each value is encrypted alone, and the same value always the same way (AES-SIV), so a phone number can still be looked up and stays
unique. The price: whoever has the file can see that two values are equal, how long they are, and all ids, dates, places and amounts.
"""
import argparse
import base64
import binascii
import os
import secrets
import sqlite3
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESSIV

from ..settings import ENV, load_env, save_line

NAME = "DATA_KEY"
SCHEMA = "CREATE TABLE IF NOT EXISTS vault(id INTEGER PRIMARY KEY CHECK(id=1), proof TEXT NOT NULL);"
TEXT, BYTES = "hf1:", b"hf1:"
PROOF = "HappyFreight"
SEALED = {
    "contacts": ("phone", "business_name", "contact_name"), "loads": ("held",), "messages": ("text", "external_id", "template"), "media": ("content", "caption", "readings"),
    "approvals": ("args", "facts", "warnings", "note"), "trips": ("terms",), "trip_facts": ("value",), "wakeups": ("data",), "transcript": ("message",),
    "alerts": ("reason",), "events": ("data",), "inbox": ("raw",), "notes": ("text",), "proofs": ("problems", "note"), "damage_notes": ("note",),
    "payments": ("note", "removed_why"),
}
NAMES = {c for columns in SEALED.values() for c in columns}


class VaultError(Exception):
    pass


def new_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(64)).decode()


class Vault:
    def __init__(self, key: str):
        try:
            raw = base64.b64decode(key, altchars=b"-_", validate=True)
        except (binascii.Error, ValueError):
            raw = b""
        if len(raw) != 64 or len(set(raw)) < 16:
            raise VaultError(f"{NAME} in .env is not a key this app made. Put the right one back.")
        self._siv = AESSIV(raw)

    def seal(self, v):
        if not v or not isinstance(v, (str, bytes)):
            return v
        if isinstance(v, bytes):
            return BYTES + self._siv.encrypt(v, None)
        return TEXT + base64.urlsafe_b64encode(self._siv.encrypt(v.encode("utf-8", "surrogatepass"), None)).decode()

    def unseal(self, v):
        try:
            if isinstance(v, str) and v.startswith(TEXT):
                return self._siv.decrypt(base64.urlsafe_b64decode(v[len(TEXT):]), None).decode("utf-8", "surrogatepass")
            if isinstance(v, bytes) and v.startswith(BYTES):
                return self._siv.decrypt(v[len(BYTES):], None)
        except (InvalidTag, ValueError):
            raise VaultError(f"Encrypted data could not be read: it is damaged, or {NAME} is not the key it was saved with.") from None
        return v


def from_env(env: dict) -> Optional[Vault]:
    return Vault(env[NAME]) if env.get(NAME) else None


def prepare(store):
    """Called whenever a file is opened. Encrypts a plain file once, and refuses to open an encrypted one without its key."""
    db, vault = store.db, store.vault
    same = lambda v: v
    db.create_function("seal", 1, vault.seal if vault else same, deterministic=True)
    db.create_function("unseal", 1, vault.unseal if vault else same, deterministic=True)
    if _opens(db, vault) or not vault:
        return
    with store.tx():
        if _opens(db, vault):  # somebody else did it while we waited
            return
        lock = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='events_no_update'").fetchone()[0]
        db.execute("DROP TRIGGER events_no_update")  # as in erase.py: taken off and put back inside one transaction
        for table, columns in SEALED.items():
            db.execute(f"UPDATE {table} SET {','.join(f'{c}=seal({c})' for c in columns)}")
        db.execute(lock)
        _mark(db, vault)
    db.execute("VACUUM")  # so no old text is left in unused parts of the file, or beside it
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def _mark(db: sqlite3.Connection, vault: Vault):
    db.execute("INSERT INTO vault VALUES(1,?)", (vault.seal(PROOF),))


def _opens(db: sqlite3.Connection, vault: Optional[Vault]) -> bool:
    """True if the file is encrypted with this key, False if it is not encrypted."""
    row = db.execute("SELECT proof FROM vault").fetchone()
    if row and row[0] != (vault and vault.seal(PROOF)):
        raise VaultError(f"This data is encrypted, and {NAME} in .env is {'not its key' if vault else 'missing'}. Put the key back. Nothing was changed.")
    return bool(row)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["new"])
    p.parse_args(argv)
    if load_env(ENV).get(NAME):
        p.exit(2, f"There is a {NAME} already, and data may be encrypted with it. Nothing was changed.\n")
    save_line(ENV, NAME, new_key())
    print(f"{NAME} is saved in .env, and data will be encrypted at the next start.\n"
          "Now copy .env to a safe place that is not where your backups are. Without this key nobody can read the data again, not even you.\n"
          "Backups made before that start are not encrypted. Delete them once you have a new one.")


if __name__ == "__main__":
    main()
