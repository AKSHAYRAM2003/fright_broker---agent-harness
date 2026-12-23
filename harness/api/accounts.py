"""Who may sign in, and to which broker's data. Passwords and session keys are stored only as hashes.

  python -m harness.api.accounts reset someone@example.com      set a new password; it is typed hidden
"""
import argparse
import getpass
import hashlib
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS brokers(id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, broker_id TEXT NOT NULL REFERENCES brokers(id), name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('owner','dispatcher')), password TEXT NOT NULL, removed_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(key TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS failures(email TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invites(key TEXT PRIMARY KEY, expires_at TEXT NOT NULL, used_at TEXT, broker_id TEXT);
"""
SHORT, LONG = timedelta(hours=12), timedelta(days=30)
TRIES, WINDOW = 5, timedelta(minutes=15)
MIN_PASSWORD = 10


class TooManyTries(Exception):
    pass


def _hash(password: str, salt: bytes) -> str:
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024).hex()


def _matches(password: str, saved: str) -> bool:
    return secrets.compare_digest(_hash(password, bytes.fromhex(saved.partition(":")[0])), saved)


_NOBODY = _hash("nobody", b"0" * 16)  # checked for unknown emails too, so the time taken does not reveal who has an account


def _key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, path: Path, clock: Callable[[], datetime], open_sign_up: bool = False):
        """With `open_sign_up` a new business needs no invite. Only for practice data."""
        self.path, self.clock, self.open_sign_up = Path(path), clock, open_sign_up
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)
        self.path.chmod(0o600)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _at(self, shift: timedelta = timedelta()) -> str:
        return (self.clock().astimezone(timezone.utc) + shift).isoformat(timespec="seconds")

    def brokers(self) -> list[str]:
        with self._db() as db:
            return [r["id"] for r in db.execute("SELECT id FROM brokers ORDER BY rowid")]

    # --- people ---------------------------------------------------------
    def new_invite(self, lasts: timedelta) -> str:
        """A code for one new business. Only its hash is kept."""
        code = secrets.token_urlsafe(16)
        with self._db() as db:
            db.execute("DELETE FROM invites WHERE used_at IS NULL AND expires_at<?", (self._at(),))
            db.execute("INSERT INTO invites(key,expires_at) VALUES(?,?)", (_key(code), self._at(lasts)))
        return code

    def sign_up(self, business: str, name: str, email: str, password: str, invite: str = "") -> dict:
        """A new broker and its owner."""
        if len(business.strip()) < 2:
            raise ValueError("Give your business a name.")
        broker_id = secrets.token_hex(8)
        with self._db() as db:
            # Used up in the same step as the account is made: a mistake in the form gives it back, and two people cannot share it.
            if not self.open_sign_up and not db.execute("UPDATE invites SET used_at=?, broker_id=? WHERE key=? AND used_at IS NULL AND expires_at>?",
                                                        (self._at(), broker_id, _key(invite.strip()), self._at())).rowcount:
                raise ValueError("That invite code does not work. It may be mistyped, used or too old. Ask for a new one.")
            db.execute("INSERT INTO brokers VALUES(?,?,?)", (broker_id, business.strip(), self._at()))
            return self._add(db, broker_id, name, email, "owner", password)

    def add_person(self, broker_id: str, name: str, email: str, password: str) -> dict:
        with self._db() as db:
            return self._add(db, broker_id, name, email, "dispatcher", password)

    def _add(self, db, broker_id, name, email, role, password) -> dict:
        email, name = email.strip().lower(), name.strip()
        if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Give a name and a full email address.")
        self._check_password(password)
        user = {"id": "U" + secrets.token_hex(6), "broker_id": broker_id, "name": name, "email": email, "role": role}
        try:
            db.execute("INSERT INTO users(id,broker_id,name,email,role,password) VALUES(?,?,?,?,?,?)", (*user.values(), _hash(password, secrets.token_bytes(16))))
        except sqlite3.IntegrityError:
            raise ValueError("That email already has an account.") from None
        return user

    @staticmethod
    def _check_password(password: str):
        if not MIN_PASSWORD <= len(password) <= 200:
            raise ValueError(f"Use a password of at least {MIN_PASSWORD} characters.")

    def people(self, broker_id: str) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT id,name,email,role FROM users WHERE broker_id=? AND removed_at IS NULL ORDER BY rowid", (broker_id,))]

    def remove_person(self, broker_id: str, user_id: str) -> bool:
        with self._db() as db:
            found = db.execute("UPDATE users SET removed_at=? WHERE id=? AND broker_id=? AND role!='owner' AND removed_at IS NULL", (self._at(), user_id, broker_id)).rowcount
            if found:
                db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            return bool(found)

    def reset(self, email: str, password: str) -> bool:
        self._check_password(password)
        with self._db() as db:
            user = db.execute("SELECT id FROM users WHERE email=? AND removed_at IS NULL", (email.strip().lower(),)).fetchone()
            if user:
                db.execute("UPDATE users SET password=? WHERE id=?", (_hash(password, secrets.token_bytes(16)), user["id"]))
                db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            return bool(user)

    # --- sessions -------------------------------------------------------
    def check(self, email: str, password: str) -> Optional[dict]:
        email = email.strip().lower()
        with self._db() as db:
            db.execute("DELETE FROM failures WHERE at<?", (self._at(-WINDOW),))
            if db.execute("SELECT COUNT(*) FROM failures WHERE email=?", (email,)).fetchone()[0] >= TRIES:
                raise TooManyTries("Too many wrong passwords. Try again in 15 minutes.")
            user = db.execute("SELECT * FROM users WHERE email=? AND removed_at IS NULL", (email,)).fetchone()
            # Counted before checking, so many guesses at the same moment cannot slip past the limit.
            db.execute("INSERT INTO failures VALUES(?,?)", (email, self._at()))
        if not _matches(password, user["password"] if user else _NOBODY) or not user:
            return None
        with self._db() as db:
            db.execute("DELETE FROM failures WHERE email=?", (email,))
        return dict(user)

    def start_session(self, user_id: str, remember: bool) -> tuple[str, timedelta]:
        token, lasts = secrets.token_urlsafe(32), LONG if remember else SHORT
        with self._db() as db:
            db.execute("DELETE FROM sessions WHERE expires_at<?", (self._at(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (_key(token), user_id, self._at(lasts)))
        return token, lasts

    def user(self, token: Optional[str]) -> Optional[dict]:
        with self._db() as db:
            r = token and db.execute("SELECT u.id,u.broker_id,u.name,u.email,u.role,b.name AS business FROM sessions s JOIN users u ON u.id=s.user_id JOIN brokers b ON b.id=u.broker_id "
                                     "WHERE s.key=? AND s.expires_at>? AND u.removed_at IS NULL", (_key(token), self._at())).fetchone()
            return dict(r) if r else None

    def end_session(self, token: Optional[str]):
        with self._db() as db:
            db.execute("DELETE FROM sessions WHERE key=?", (_key(token or ""),))


def main():
    from ..settings import ROOT
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["reset"])
    p.add_argument("email")
    p.add_argument("--data", default=str(ROOT / "data" / "app"), help="use data/practice for the practice agent's accounts")
    a = p.parse_args()
    try:
        done = Accounts(Path(a.data) / "accounts.db", lambda: datetime.now(timezone.utc)).reset(a.email, getpass.getpass("New password: "))
    except ValueError as e:
        p.exit(2, f"{e}\n")
    print("Password changed. Everyone signed in as this person has been signed out." if done else "No such account.")


if __name__ == "__main__":
    main()
