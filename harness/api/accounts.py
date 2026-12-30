"""Who may sign in, and to which broker's data. Passwords and session keys are stored only as hashes.

  python -m harness.api.accounts reset someone@example.com            set a new password; it is typed hidden
  python -m harness.api.accounts two-step-off someone@example.com     they lost their phone and their recovery codes. Make sure it is them
  python -m harness.api.accounts demos                                who asked for a demo on the website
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

from . import twostep

SCHEMA = """
CREATE TABLE IF NOT EXISTS brokers(id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, broker_id TEXT NOT NULL REFERENCES brokers(id), name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('owner','dispatcher')), password TEXT NOT NULL, removed_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(key TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS failures(email TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invites(key TEXT PRIMARY KEY, expires_at TEXT NOT NULL, used_at TEXT, broker_id TEXT);
CREATE TABLE IF NOT EXISTS links(key TEXT PRIMARY KEY, purpose TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL, made_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tries(id INTEGER PRIMARY KEY, what TEXT NOT NULL, address TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recovery(user_id TEXT NOT NULL REFERENCES users(id), key TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS demos(id INTEGER PRIMARY KEY, email TEXT NOT NULL, name TEXT NOT NULL, company TEXT NOT NULL, at TEXT NOT NULL);
"""
# Columns that files from before do not have. Everybody in those chose a password already.
ADDED = {"joined": "INTEGER NOT NULL DEFAULT 1", "confirmed_at": "TEXT", "two_step": "TEXT", "two_step_new": "TEXT", "two_step_used": "INTEGER NOT NULL DEFAULT 0"}
SHORT, LONG = timedelta(hours=12), timedelta(days=30)
TRIES, WINDOW = 5, timedelta(minutes=15)
ADDRESS_TRIES, DEMO_TRIES = 30, 5  # from one network address in the same time; a whole office can share one
LINKS = {"join": timedelta(days=7), "reset": timedelta(hours=1), "confirm": timedelta(days=7)}
MAIL_EVERY = timedelta(minutes=5)  # between two reset mails to one person
MIN_PASSWORD = 10
EMAIL = re.compile(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+")


class TooManyTries(Exception):
    pass


class CodeNeeded(Exception):
    """The password is right, and the code from the authenticator app is still missing."""


def _hash(password: str, salt: bytes) -> str:
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024).hex()


def _matches(password: str, saved: str) -> bool:
    return secrets.compare_digest(_hash(password, bytes.fromhex(saved.partition(":")[0])), saved)


_NOBODY = _hash("nobody", b"0" * 16)  # checked for unknown emails too, so the time taken does not reveal who has an account


def _key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, path: Path, clock: Callable[[], datetime], open_sign_up: bool = False, vault=None):
        """With `open_sign_up` a new business needs no invite. Only for practice data."""
        self.path, self.clock, self.open_sign_up, self.vault = Path(path), clock, open_sign_up, vault
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)
            have = {r["name"] for r in db.execute("PRAGMA table_info(users)")}
            for name, kind in ADDED.items():
                if name not in have:
                    db.execute(f"ALTER TABLE users ADD COLUMN {name} {kind}")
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

    def add_person(self, broker_id: str, name: str, email: str) -> dict:
        """A dispatcher. They choose their password with a link, so nobody else ever knows it."""
        with self._db() as db:
            user = self._add(db, broker_id, name, email, "dispatcher", secrets.token_urlsafe(32))
            db.execute("UPDATE users SET joined=0 WHERE id=?", (user["id"],))
            return user

    # --- links ----------------------------------------------------------
    def new_link(self, purpose: str, user_id: str) -> str:
        """The secret part of a link. Only its hash is kept, and it replaces an earlier one of the same kind."""
        token = secrets.token_urlsafe(32)
        with self._db() as db:
            db.execute("DELETE FROM links WHERE (purpose=? AND user_id=?) OR expires_at<?", (purpose, user_id, self._at()))
            db.execute("INSERT INTO links VALUES(?,?,?,?,?)", (_key(token), purpose, user_id, self._at(LINKS[purpose]), self._at()))
        return token

    def team_link(self, broker_id: str, user_id: str) -> Optional[str]:
        """For a dispatcher who has not joined, or who forgot their password. Never for an owner: an open screen must not be enough to take over the account."""
        with self._db() as db:
            found = db.execute("SELECT 1 FROM users WHERE id=? AND broker_id=? AND role!='owner' AND removed_at IS NULL", (user_id, broker_id)).fetchone()
        return self.new_link("join", user_id) if found else None

    def forgotten(self, email: str) -> Optional[tuple[str, str]]:
        """(email, secret) to write to, or None if there is no such person or they were written to just now."""
        with self._db() as db:
            user = db.execute("SELECT id, email FROM users WHERE email=? AND removed_at IS NULL", (email.strip().lower(),)).fetchone()
            if not user or db.execute("SELECT 1 FROM links WHERE purpose='reset' AND user_id=? AND made_at>?", (user["id"], self._at(-MAIL_EVERY))).fetchone():
                return None
        return user["email"], self.new_link("reset", user["id"])

    def _use_link(self, db, token: str, purposes: tuple) -> str:
        """Used up in the caller's transaction, so a mistake in the rest gives it back."""
        r = db.execute(f"SELECT l.user_id FROM links l JOIN users u ON u.id=l.user_id WHERE l.key=? AND l.expires_at>? AND u.removed_at IS NULL AND l.purpose IN ({','.join('?' * len(purposes))})",
                       (_key(token), self._at(), *purposes)).fetchone()
        if not r or not db.execute("DELETE FROM links WHERE key=?", (_key(token),)).rowcount:
            raise ValueError("This link does not work any more. It may be used already or too old. Ask for a new one.")
        return r["user_id"]

    def set_password(self, token: str, password: str):
        self._check_password(password)
        with self._db() as db:
            user_id = self._use_link(db, token, ("join", "reset"))
            self._save_password(db, user_id, password)
            db.execute("UPDATE users SET joined=1 WHERE id=?", (user_id,))

    def confirm(self, token: str):
        with self._db() as db:
            db.execute("UPDATE users SET confirmed_at=? WHERE id=?", (self._at(), self._use_link(db, token, ("confirm",))))

    def _save_password(self, db, user_id: str, password: str, stay: Optional[str] = None):
        """Everyone signed in as this person is signed out, except in the session `stay`."""
        db.execute("UPDATE users SET password=? WHERE id=?", (_hash(password, secrets.token_bytes(16)), user_id))
        db.execute("DELETE FROM sessions WHERE user_id=? AND key!=?", (user_id, _key(stay or "")))
        db.execute("DELETE FROM links WHERE user_id=? AND purpose!='confirm'", (user_id,))

    def change_password(self, user: dict, old: str, new: str, session: str):
        self._check_password(new)
        self.must_be(user, old)
        with self._db() as db:
            self._save_password(db, user["id"], new, session)

    def must_be(self, user: dict, password: str):
        """Asked again before something that would lock the person out."""
        if not self.check(user["email"], password):
            raise ValueError("That is not your current password.")
        self._forgive(user["email"])

    # --- the second step --------------------------------------------------
    def _seal(self, key: str) -> str:
        return self.vault.seal(key) if self.vault else key

    def _unseal(self, key: str) -> str:
        return self.vault.unseal(key) if self.vault else key

    def start_two_step(self, user: dict, password: str) -> dict:
        self.must_be(user, password)
        key = twostep.new_key()
        with self._db() as db:
            db.execute("UPDATE users SET two_step_new=? WHERE id=?", (self._seal(key), user["id"]))
        return twostep.for_app(key, user["email"])

    def turn_on_two_step(self, user_id: str, code: str) -> list[str]:
        """Only once the person's app shows the right code, so that nobody locks themself out. Returns the recovery codes, this once."""
        with self._db() as db:
            waiting = db.execute("SELECT two_step_new FROM users WHERE id=?", (user_id,)).fetchone()["two_step_new"]
            step = waiting and twostep.matching_step(self._unseal(waiting), code, self.clock(), 0)
            if not step:
                raise ValueError("That code is not right. Look at the newest code in your app and try again.")
            codes = twostep.recovery_codes()
            db.execute("UPDATE users SET two_step=two_step_new, two_step_new=NULL, two_step_used=? WHERE id=?", (step, user_id))
            db.execute("DELETE FROM recovery WHERE user_id=?", (user_id,))
            db.executemany("INSERT INTO recovery VALUES(?,?)", [(user_id, _key(c)) for c in codes])
        return codes

    def turn_off_two_step(self, email: str) -> bool:
        with self._db() as db:
            user = db.execute("SELECT id FROM users WHERE email=? AND removed_at IS NULL", (email.strip().lower(),)).fetchone()
            if user:
                db.execute("UPDATE users SET two_step=NULL, two_step_new=NULL WHERE id=?", (user["id"],))
                db.execute("DELETE FROM recovery WHERE user_id=?", (user["id"],))
            return bool(user)

    def _second_step(self, user, code: str) -> bool:
        with self._db() as db:
            # Written in the same step as it is checked, so two sign-ins at one moment cannot share a code.
            step = twostep.matching_step(self._unseal(user["two_step"]), code, self.clock(), user["two_step_used"])
            if step and db.execute("UPDATE users SET two_step_used=? WHERE id=? AND two_step_used<?", (step, user["id"], step)).rowcount:
                return True
            return bool(db.execute("DELETE FROM recovery WHERE user_id=? AND key=?", (user["id"], _key(code.strip().lower()))).rowcount)

    # --- limits for one network address ------------------------------------
    def count(self, what: str, address: str, most: int) -> int:
        """Counted before the work, so many tries at one moment cannot slip past. A try that turns out fine is taken back with `uncount`."""
        with self._db() as db:
            db.execute("DELETE FROM tries WHERE at<?", (self._at(-WINDOW),))
            if db.execute("SELECT COUNT(*) FROM tries WHERE what=? AND address=?", (what, address)).fetchone()[0] >= most:
                raise TooManyTries("Too many tries from your network. Try again in 15 minutes.")
            return db.execute("INSERT INTO tries(what,address,at) VALUES(?,?,?)", (what, address, self._at())).lastrowid

    def uncount(self, try_id: int):
        with self._db() as db:
            db.execute("DELETE FROM tries WHERE id=?", (try_id,))

    # --- the website's demo form -------------------------------------------
    def add_demo(self, email: str, name: str, company: str):
        """`email` may also be a WhatsApp number: the form on the website takes either."""
        if not EMAIL.fullmatch(email.strip()) and not re.fullmatch(r"\+?[\d\s()-]{10,20}", email.strip()):
            raise ValueError("Give your full email address or WhatsApp number.")
        with self._db() as db:
            db.execute("INSERT INTO demos(email,name,company,at) VALUES(?,?,?,?)", (email.strip(), name.strip(), company.strip(), self._at()))

    def demos(self) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT email,name,company,at FROM demos ORDER BY id DESC")]

    def _add(self, db, broker_id, name, email, role, password) -> dict:
        email, name = email.strip().lower(), name.strip()
        if not name or not EMAIL.fullmatch(email):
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
            return [{**dict(r), "joined": bool(r["joined"])} for r in db.execute("SELECT id,name,email,role,joined FROM users WHERE broker_id=? AND removed_at IS NULL ORDER BY rowid", (broker_id,))]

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
                self._save_password(db, user["id"], password)
                db.execute("UPDATE users SET joined=1 WHERE id=?", (user["id"],))
            return bool(user)

    # --- sessions -------------------------------------------------------
    def sign_in(self, email: str, password: str, code: str = "") -> Optional[dict]:
        """The person, or None. Raises CodeNeeded when only the second step is missing. A wrong code counts as a wrong password does."""
        user = self.check(email, password, forgive=False)
        if user and user["two_step"]:
            if not code.strip():
                raise CodeNeeded
            user = user if self._second_step(user, code) else None
        if user:
            self._forgive(user["email"])
        return user

    def _forgive(self, email: str):
        with self._db() as db:
            db.execute("DELETE FROM failures WHERE email=?", (email,))

    def check(self, email: str, password: str, forgive: bool = True) -> Optional[dict]:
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
        if forgive and not user["two_step"]:  # otherwise somebody who knows only the password could clear the count between guesses at the code
            self._forgive(email)
        return dict(user)

    def start_session(self, user_id: str, remember: bool) -> tuple[str, timedelta]:
        token, lasts = secrets.token_urlsafe(32), LONG if remember else SHORT
        with self._db() as db:
            db.execute("DELETE FROM sessions WHERE expires_at<?", (self._at(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (_key(token), user_id, self._at(lasts)))
        return token, lasts

    def user(self, token: Optional[str]) -> Optional[dict]:
        with self._db() as db:
            r = token and db.execute("SELECT u.id,u.broker_id,u.name,u.email,u.role,u.two_step IS NOT NULL AS two_step,u.confirmed_at IS NOT NULL AS email_confirmed,b.name AS business FROM sessions s JOIN users u ON u.id=s.user_id JOIN brokers b ON b.id=u.broker_id "
                                     "WHERE s.key=? AND s.expires_at>? AND u.removed_at IS NULL", (_key(token), self._at())).fetchone()
            return dict(r) if r else None

    def end_session(self, token: Optional[str]):
        with self._db() as db:
            db.execute("DELETE FROM sessions WHERE key=?", (_key(token or ""),))


def main():
    from ..settings import ROOT
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["reset", "two-step-off", "demos"])
    p.add_argument("email", nargs="?")
    p.add_argument("--data", default=str(ROOT / "data" / "app"), help="use data/practice for the practice agent's accounts")
    a = p.parse_args()
    accounts = Accounts(Path(a.data) / "accounts.db", lambda: datetime.now(timezone.utc))
    if a.action == "demos":
        print("\n".join(f"{d['at']}  {d['email']}  {d['name']}  {d['company']}" for d in accounts.demos()) or "Nobody yet.")
        return
    if not a.email:
        p.error("say whose account")
    if a.action == "two-step-off":
        print("The second step is off. Ask them to turn it on again in Settings." if accounts.turn_off_two_step(a.email) else "No such account.")
        return
    try:
        done = accounts.reset(a.email, getpass.getpass("New password: "))
    except ValueError as e:
        p.exit(2, f"{e}\n")
    print("Password changed. Everyone signed in as this person has been signed out." if done else "No such account.")


if __name__ == "__main__":
    main()
