"""Suggested edits from the book's other adults, and the owner's answers.

An adult writes a suggestion, optionally about the module they were reading.
The owner sees every suggestion in an inbox and moves each one along:
new -> accepted -> implemented, or declined, with a short note back. The
adult sees the status and the note on their own suggestions; nobody sees
anybody else's.
"""
import time
from typing import Dict, List, Optional

STATUSES = ("new", "accepted", "implemented", "declined")
BODY_MAX = 4000
NOTE_MAX = 1000

FEEDBACK_DDL = """
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reader_id INTEGER NOT NULL,
    node_id TEXT,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new', 'accepted', 'implemented', 'declined')),
    note TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
)
"""


class FeedbackError(ValueError):
    """A refusal written for the reader: `public_message` is safe to show."""
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.public_message = message
        self.status = status


def clean_body(raw) -> str:
    body = str(raw or "").strip()
    if not body:
        raise FeedbackError("Write the suggestion first.")
    if len(body) > BODY_MAX:
        raise FeedbackError("Keep a suggestion to %d characters." % BODY_MAX)
    return body


class FeedbackStore:
    def __init__(self, conn_fn, lock):
        self._conn = conn_fn
        self._lock = lock

    @staticmethod
    def _row(row) -> Dict:
        return {"id": int(row[0]), "reader_id": int(row[1]), "node_id": row[2],
                "body": row[3], "status": row[4], "note": row[5] or "",
                "created_at": row[6], "updated_at": row[7],
                "author": row[8] if len(row) > 8 else None}

    _SELECT = ("SELECT f.id, f.reader_id, f.node_id, f.body, f.status, f.note, "
               "f.created_at, f.updated_at, a.name FROM feedback f "
               "LEFT JOIN accounts a ON a.reader_id = f.reader_id ")

    def add(self, reader_id: int, body, node_id: Optional[str] = None) -> Dict:
        body = clean_body(body)
        now = time.time()
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO feedback(reader_id, node_id, body, created_at, "
                      "updated_at) VALUES (?,?,?,?,?)",
                      (reader_id, node_id or None, body, now, now))
            row = c.execute(self._SELECT + "WHERE f.reader_id=? ORDER BY f.id DESC LIMIT 1",
                            (reader_id,)).fetchone()
        return self._row(row)

    def mine(self, reader_id: int) -> List[Dict]:
        with self._conn() as c:
            rows = c.execute(self._SELECT + "WHERE f.reader_id=? ORDER BY f.id DESC",
                             (reader_id,)).fetchall()
        return [self._row(r) for r in rows]

    def all(self) -> List[Dict]:
        with self._conn() as c:
            rows = c.execute(self._SELECT + "ORDER BY CASE f.status WHEN 'new' THEN 0 "
                             "WHEN 'accepted' THEN 1 ELSE 2 END, f.id DESC").fetchall()
        return [self._row(r) for r in rows]

    def answer(self, feedback_id: int, status: Optional[str] = None,
               note: Optional[str] = None) -> Dict:
        if status is not None and status not in STATUSES:
            raise FeedbackError("Unknown status.")
        if note is not None and len(note) > NOTE_MAX:
            raise FeedbackError("Keep the note to %d characters." % NOTE_MAX)
        with self._lock, self._conn() as c:
            row = c.execute("SELECT status, note FROM feedback WHERE id=?",
                            (feedback_id,)).fetchone()
            if row is None:
                raise FeedbackError("No such suggestion.", 404)
            c.execute("UPDATE feedback SET status=?, note=?, updated_at=? WHERE id=?",
                      (status if status is not None else row[0],
                       note.strip() if note is not None else row[1],
                       time.time(), feedback_id))
            out = c.execute(self._SELECT + "WHERE f.id=?", (feedback_id,)).fetchone()
        return self._row(out)

    def open_count(self) -> int:
        with self._conn() as c:
            return int(c.execute(
                "SELECT COUNT(*) FROM feedback WHERE status='new'").fetchone()[0])
