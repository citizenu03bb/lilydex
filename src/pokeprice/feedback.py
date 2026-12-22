"""Visitors' opinions on the storefront, read by the team only (decision 0060).

The form asks for no name and no address, and nothing about the sender is kept:
no IP, no browser, no account. The text is a stranger's: it stays out of the
« À toi » queue (a count only), so neither the agents nor the chat's model
ever read it. Kept 6 months, the period announced on /a-propos.
"""

import uuid
from datetime import datetime, timedelta, timezone

TOPICS = ("navigation", "search", "photos", "reservation", "other")
MAX_MESSAGE = 2000
RETENTION = timedelta(days=183)
# A flood stops here instead of filling the disk; the team reads, then deletes.
MAX_KEPT = 1000

# Schema 28.
FEEDBACK_SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS feedback(id TEXT PRIMARY KEY, topic TEXT NOT NULL,
 message TEXT NOT NULL, language TEXT NOT NULL, created_at TEXT NOT NULL,
 read_at TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS feedback_created ON feedback(created_at);
PRAGMA user_version=28;
COMMIT;
"""


class FeedbackFull(Exception):
    """No room left for another opinion until the team clears some."""


def stamp(moment=None):
    return (moment or datetime.now(timezone.utc)).isoformat()


def purge(db, at):
    """Delete what is past its period, inside the caller's transaction."""
    return db.execute("DELETE FROM feedback WHERE created_at<?", (stamp(at - RETENTION),)).rowcount


class Feedback:
    def __init__(self, store):
        self.store = store

    def add(self, topic, message, language):
        with self.store.connect(write=True) as db:
            if db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] >= MAX_KEPT:
                raise FeedbackFull
            db.execute(
                "INSERT INTO feedback(id,topic,message,language,created_at) VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), topic, message, language, stamp()),
            )

    def listing(self, limit=100):
        """Unread first, then the newest."""
        with self.store.connect() as db:
            total, unread = db.execute(
                "SELECT COUNT(*),COALESCE(SUM(read_at=''),0) FROM feedback"
            ).fetchone()
            rows = db.execute(
                "SELECT * FROM feedback ORDER BY read_at!='',created_at DESC,id LIMIT ?", (limit,)
            ).fetchall()
        return {"items": [dict(r) for r in rows], "total": total, "unread": unread}

    def unread(self):
        with self.store.connect() as db:
            return db.execute("SELECT COUNT(*) FROM feedback WHERE read_at=''").fetchone()[0]

    def mark_read(self, feedback_id):
        with self.store.connect(write=True) as db:
            if not db.execute(
                "UPDATE feedback SET read_at=CASE read_at WHEN '' THEN ? ELSE read_at END WHERE id=?",
                (stamp(), feedback_id),
            ).rowcount:
                raise KeyError("Avis introuvable.")

    def delete(self, feedback_id):
        with self.store.connect(write=True) as db:
            if not db.execute("DELETE FROM feedback WHERE id=?", (feedback_id,)).rowcount:
                raise KeyError("Avis introuvable.")
