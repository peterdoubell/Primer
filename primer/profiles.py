"""Family profiles: who is reading, and what they may change.

Every reader is a profile with a name, a role (parent or child) and a
four-digit PIN. A parent can add, rename and remove profiles, reset any PIN,
see a child's progress without switching into it, and change the settings a
child cannot. A child can only read as themselves.

The profile picker at /sign-in is the only door a person meets. On a hosted
copy that has no profiles yet, creating the first parent needs the copy's
setup code (PRIMER_ACCESS_PASSWORD), so a stranger who finds the URL first
cannot make themselves the parent. After that the setup code opens nothing
for a person; it only still answers a Basic header for health checks, curl
and CI (see server._is_signed_in).

A four-digit PIN is a small key space, so wrong guesses lock the profile:
five in a row lock it for five minutes, and each further miss doubles the
lock, up to a day. A parent resetting the PIN clears the lock.
"""
import hashlib
import hmac
import os
import re
import secrets
import time
from typing import Dict, List, Optional

from . import store

PIN_RE = re.compile(r"^[0-9]{4}$")
NAME_MAX = 40
PIN_ITERATIONS = 120_000
FREE_MISSES = 5
FIRST_LOCK_SECONDS = 5 * 60
MAX_LOCK_SECONDS = 24 * 60 * 60
ROLES = ("parent", "child")

ACCOUNTS_DDL = """
CREATE TABLE IF NOT EXISTS accounts (
    reader_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('parent', 'child')),
    pin_salt TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    misses INTEGER NOT NULL DEFAULT 0,
    locked_until REAL NOT NULL DEFAULT 0,
    created_at REAL,
    created_by INTEGER
)
"""

# Everything that belongs to a reader. The article and image caches are the
# library, not anybody's record, so the reset leaves them alone.
READER_TABLES = (
    "profile", "mastery", "srs_cards", "reading_log", "events",
    "attempt_effort_claims", "placement", "burned", "readers", "sessions",
    "sittings", "oauth_states", "lg_steps", "lg_sequences", "lg_days",
    "feedback",
)


def _tables(c) -> set:
    return {r[0] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}


def prepare(c) -> bool:
    """Bring a database onto the profile model. Called by LearnerStore before
    it creates its own tables.

    The hosted database (Turso) written by the code before profiles (it has a
    `profile` table but no `accounts` table) is reset: every reader, session
    and piece of learning history is deleted, and everyone starts again as a
    named profile. A local file is never reset: it gains the accounts table,
    and its existing reader 1 history goes to the first profile made (reader
    ids start at 1). A database this code created gets `accounts` on its first
    open, so it is never reset either. Returns True when a reset happened.
    """
    tables = _tables(c)
    legacy = (store.using_turso() and "profile" in tables
              and "accounts" not in tables)
    if legacy:
        for table in READER_TABLES:
            if table in tables:
                c.execute("DELETE FROM " + table)
        if "sqlite_sequence" in tables:
            c.execute("DELETE FROM sqlite_sequence WHERE name IN ('readers')")
    c.execute(ACCOUNTS_DDL)
    from .feedback import FEEDBACK_DDL
    c.execute(FEEDBACK_DDL)
    return legacy


def clean_name(raw) -> str:
    name = " ".join(str(raw or "").split())
    if not name:
        raise ProfileError("A profile needs a name.")
    if len(name) > NAME_MAX:
        raise ProfileError("Keep the name to %d letters or fewer." % NAME_MAX)
    return name


def check_pin(raw) -> str:
    pin = str(raw or "")
    if not PIN_RE.match(pin):
        raise ProfileError("A PIN is exactly four digits.")
    return pin


def _hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt),
                               PIN_ITERATIONS).hex()


def _lock_seconds(misses: int) -> float:
    if misses < FREE_MISSES:
        return 0
    return min(MAX_LOCK_SECONDS, FIRST_LOCK_SECONDS * 2 ** (misses - FREE_MISSES))


class ProfileError(ValueError):
    """A refusal written for the reader: `public_message` is safe to show."""
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.public_message = message
        self.status = status


class ProfileStore:
    """The accounts table, over the learner store's own connection."""

    def __init__(self, conn_fn, lock):
        self._conn = conn_fn
        self._lock = lock

    @staticmethod
    def _row(row) -> Dict:
        return {"id": int(row[0]), "name": row[1], "role": row[2],
                "locked_until": float(row[3] or 0), "created_at": row[4]}

    def list(self) -> List[Dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT reader_id, name, role, locked_until, created_at "
                "FROM accounts ORDER BY role DESC, name_key").fetchall()
        # ORDER BY role DESC puts 'parent' before 'child'.
        return [self._row(r) for r in rows]

    def count(self) -> int:
        with self._conn() as c:
            return int(c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0])

    def owner_id(self) -> Optional[int]:
        """The owner is the first profile ever made: the parent created with
        the setup code. Reader ids are never reused and the owner cannot be
        removed, so the lowest id stays theirs."""
        with self._conn() as c:
            row = c.execute("SELECT MIN(reader_id) FROM accounts").fetchone()
        return int(row[0]) if row and row[0] is not None else None

    def tier(self, reader_id: int) -> str:
        """owner, adult or child (see primer/access.py). A book with no
        profiles has nobody to hide anything from: that is the owner."""
        with self._conn() as c:
            row = c.execute(
                "SELECT role, reader_id = (SELECT MIN(reader_id) FROM accounts) "
                "FROM accounts WHERE reader_id=?", (reader_id,)).fetchone()
            if row is None:
                anyone = c.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()
        if row is None:
            # No profiles at all: a local book, or the setup-code door before
            # the first parent. A session for a removed profile is nobody.
            return "owner" if anyone is None else "child"
        if row[1]:
            return "owner"
        return "adult" if row[0] == "parent" else "child"

    def get(self, reader_id: int) -> Optional[Dict]:
        with self._conn() as c:
            row = c.execute(
                "SELECT reader_id, name, role, locked_until, created_at "
                "FROM accounts WHERE reader_id=?", (reader_id,)).fetchone()
        return self._row(row) if row else None

    def create(self, name, role, pin, created_by: Optional[int] = None,
               only_if_empty: bool = False) -> Dict:
        name = clean_name(name)
        pin = check_pin(pin)
        if role not in ROLES:
            raise ProfileError("A profile is a parent or a child.")
        salt = secrets.token_hex(16)
        with self._lock, self._conn() as c:
            if only_if_empty and c.execute(
                    "SELECT 1 FROM accounts LIMIT 1").fetchone():
                raise ProfileError("This book already has a parent.", 409)
            if c.execute("SELECT 1 FROM accounts WHERE name_key=?",
                         (name.casefold(),)).fetchone():
                raise ProfileError("There is already a profile called %s." % name, 409)
            c.execute(
                "INSERT INTO accounts(name, name_key, role, pin_salt, pin_hash, "
                "created_at, created_by) VALUES (?,?,?,?,?,?,?)",
                (name, name.casefold(), role, salt, _hash(pin, salt),
                 time.time(), created_by))
            row = c.execute("SELECT reader_id FROM accounts WHERE name_key=?",
                            (name.casefold(),)).fetchone()
        return self.get(int(row[0]))

    def rename(self, reader_id: int, name) -> Dict:
        name = clean_name(name)
        with self._lock, self._conn() as c:
            clash = c.execute(
                "SELECT reader_id FROM accounts WHERE name_key=?",
                (name.casefold(),)).fetchone()
            if clash and int(clash[0]) != reader_id:
                raise ProfileError("There is already a profile called %s." % name, 409)
            changed = c.execute(
                "UPDATE accounts SET name=?, name_key=? WHERE reader_id=?",
                (name, name.casefold(), reader_id)).rowcount
            if changed:
                c.execute("UPDATE profile SET name=? WHERE reader_id=?",
                          (name, reader_id))
        if not changed:
            raise ProfileError("No such profile.", 404)
        return self.get(reader_id)

    def set_pin(self, reader_id: int, pin) -> None:
        pin = check_pin(pin)
        salt = secrets.token_hex(16)
        with self._lock, self._conn() as c:
            changed = c.execute(
                "UPDATE accounts SET pin_salt=?, pin_hash=?, misses=0, "
                "locked_until=0 WHERE reader_id=?",
                (salt, _hash(pin, salt), reader_id)).rowcount
        if not changed:
            raise ProfileError("No such profile.", 404)

    def verify(self, reader_id: int, pin) -> Dict:
        """The profile, if this PIN opens it. Raises with a message a reader
        can act on otherwise; a lock is reported with how long it lasts."""
        now = time.time()
        with self._conn() as c:
            row = c.execute(
                "SELECT pin_salt, pin_hash, misses, locked_until FROM accounts "
                "WHERE reader_id=?", (reader_id,)).fetchone()
        if row is None:
            raise ProfileError("No such profile.", 404)
        salt, stored, misses, locked_until = row[0], row[1], int(row[2] or 0), float(row[3] or 0)
        if locked_until > now:
            raise ProfileError(_lock_message(locked_until - now), 429)
        pin = str(pin or "")
        if PIN_RE.match(pin) and hmac.compare_digest(_hash(pin, salt), stored):
            if misses:
                with self._lock, self._conn() as c:
                    c.execute("UPDATE accounts SET misses=0, locked_until=0 "
                              "WHERE reader_id=?", (reader_id,))
            return self.get(reader_id)
        misses += 1
        lock = _lock_seconds(misses)
        with self._lock, self._conn() as c:
            c.execute("UPDATE accounts SET misses=?, locked_until=? WHERE reader_id=?",
                      (misses, now + lock if lock else 0, reader_id))
        if lock:
            raise ProfileError("That PIN is not right. " + _lock_message(lock), 429)
        left = FREE_MISSES - misses
        raise ProfileError(
            "That PIN is not right." + (
                " %d more tr%s before this profile locks." % (left, "y" if left == 1 else "ies")
                if left <= 2 else ""), 401)

    def delete(self, reader_id: int) -> None:
        """Remove a profile and everything it learned. The caller decides who
        may; this refuses only to leave the book without a parent."""
        with self._lock, self._conn() as c:
            row = c.execute("SELECT role FROM accounts WHERE reader_id=?",
                            (reader_id,)).fetchone()
            if row is None:
                raise ProfileError("No such profile.", 404)
            owner = c.execute("SELECT MIN(reader_id) FROM accounts").fetchone()[0]
            if owner is not None and int(owner) == reader_id:
                raise ProfileError("The book's owner cannot be removed.", 409)
            if row[0] == "parent" and int(c.execute(
                    "SELECT COUNT(*) FROM accounts WHERE role='parent'").fetchone()[0]) <= 1:
                raise ProfileError("The book needs at least one parent.", 409)
            tables = _tables(c)
            for table in READER_TABLES:
                if table in tables and table not in ("readers", "sittings", "oauth_states"):
                    c.execute("DELETE FROM " + table + " WHERE reader_id=?", (reader_id,))
            c.execute("DELETE FROM accounts WHERE reader_id=?", (reader_id,))


def _lock_message(seconds: float) -> str:
    minutes = max(1, int(round(seconds / 60.0)))
    if minutes >= 60:
        hours = int(round(minutes / 60.0))
        span = "%d hour%s" % (hours, "" if hours == 1 else "s")
    else:
        span = "%d minute%s" % (minutes, "" if minutes == 1 else "s")
    return "This profile is locked for %s. A parent can reset its PIN." % span


def setup_code() -> Optional[str]:
    return os.environ.get("PRIMER_ACCESS_PASSWORD") or None
