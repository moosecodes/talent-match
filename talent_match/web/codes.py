"""Recruiter access codes, created by the admin, with a log of every use.

Admin codes come from the ACCESS_CODES setting. Recruiter codes live in a
small SQLite database (DATA_DIR/talent-match.db) so they survive restarts and
redeploys; without DATA_DIR they're kept in memory only.

Each use records the time, event (visit, screening, build), IP address and
browser. Repeat visits from the same code and IP within VISIT_WINDOW count
once, so refreshing a page isn't a new visit.
"""

from __future__ import annotations

import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

VISIT_WINDOW = 30 * 60  # seconds
EVENTS = ("visit", "screening", "build")
CODE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{5,63}$")

# Short, unambiguous words for codes that are easy to read out or type
WORDS = """
amber anchor aspen atlas birch blaze bloom brook cedar cinder clover comet coral cove crest dawn delta
drift ember fable falcon fern fjord flint frost garnet glade grove harbor hazel heron indigo iris jade
juniper kestrel lagoon lark linden lotus maple marble meadow mesa mint moss nova oak onyx orbit
pebble pine plume prism quartz raven reef ridge river sable sage sierra slate spruce summit tide
topaz tundra vale willow wren zephyr
""".split()

SCHEMA = """
CREATE TABLE IF NOT EXISTS codes (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    note TEXT NOT NULL,
    created REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS uses (
    id INTEGER PRIMARY KEY,
    code_id INTEGER NOT NULL REFERENCES codes(id) ON DELETE CASCADE,
    at REAL NOT NULL,
    event TEXT NOT NULL,
    ip TEXT,
    user_agent TEXT
);
CREATE INDEX IF NOT EXISTS uses_code ON uses(code_id, at);
"""


class CodeError(ValueError):
    """A problem with a requested code, safe to show to the admin."""


def normalize(code: str) -> str:
    return code.strip().lower()


def generate_code() -> str:
    return f"{secrets.choice(WORDS)}-{secrets.choice(WORDS)}-{secrets.randbelow(900) + 100}"


class CodeStore:
    def __init__(self, path: Path | None = None, clock=time.time):
        self.path = path
        self.clock = clock
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path) if path else ":memory:", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute("PRAGMA foreign_keys = ON")
            if path:
                self._db.execute("PRAGMA journal_mode = WAL")
            self._db.executescript(SCHEMA)

    @property
    def persistent(self) -> bool:
        return self.path is not None

    def _query(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _write(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock, self._db:
            return self._db.execute(sql, args)

    # ------------------------------------------------------------ admin
    def create(self, note: str, code: str | None = None, reserved: list[str] = ()) -> dict:
        note = note.strip()
        if not note:
            raise CodeError("Add a note, such as who the code is for.")
        if len(note) > 200:
            raise CodeError("Keep the note under 200 characters.")
        if code and code.strip():
            code = normalize(code)
            if not CODE_PATTERN.match(code):
                raise CodeError("Codes are 6-64 characters: letters, numbers, - and _.")
        else:
            code = generate_code()
            while self._query("SELECT 1 FROM codes WHERE code = ?", (code,)):
                code = generate_code()
        if code in {normalize(r) for r in reserved}:
            raise CodeError("That code is already in use.")
        try:
            cur = self._write("INSERT INTO codes (code, note, created) VALUES (?, ?, ?)", (code, note, self.clock()))
        except sqlite3.IntegrityError:
            raise CodeError("That code is already in use.") from None
        return self.get(cur.lastrowid)

    def update(self, code_id: int, note: str | None = None, active: bool | None = None) -> dict | None:
        if note is not None:
            note = note.strip()
            if not note or len(note) > 200:
                raise CodeError("The note must be 1-200 characters.")
            self._write("UPDATE codes SET note = ? WHERE id = ?", (note, code_id))
        if active is not None:
            self._write("UPDATE codes SET active = ? WHERE id = ?", (int(active), code_id))
        return self.get(code_id)

    def delete(self, code_id: int) -> bool:
        return self._write("DELETE FROM codes WHERE id = ?", (code_id,)).rowcount > 0

    _SUMMARY = """
        SELECT c.id, c.code, c.note, c.created, c.active,
               SUM(u.event = 'visit') AS visits,
               SUM(u.event = 'screening') AS screenings,
               SUM(u.event = 'build') AS builds,
               COUNT(u.id) AS uses,
               COUNT(DISTINCT u.ip) AS distinct_ips,
               MIN(u.at) AS first_used,
               MAX(u.at) AS last_used,
               (SELECT ip FROM uses WHERE code_id = c.id ORDER BY at DESC LIMIT 1) AS last_ip
        FROM codes c LEFT JOIN uses u ON u.code_id = c.id
    """

    @staticmethod
    def _summary(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["active"] = bool(d["active"])
        for key in ("visits", "screenings", "builds"):
            d[key] = d[key] or 0
        return d

    def list(self) -> list[dict]:
        rows = self._query(self._SUMMARY + " GROUP BY c.id ORDER BY c.created DESC")
        return [self._summary(r) for r in rows]

    def get(self, code_id: int, events: int = 200) -> dict | None:
        rows = self._query(self._SUMMARY + " WHERE c.id = ? GROUP BY c.id", (code_id,))
        if not rows:
            return None
        out = self._summary(rows[0])
        out["ips"] = [dict(r) for r in self._query(
            "SELECT ip, COUNT(*) AS uses, MIN(at) AS first_seen, MAX(at) AS last_seen FROM uses "
            "WHERE code_id = ? GROUP BY ip ORDER BY last_seen DESC", (code_id,))]
        out["events"] = [dict(r) for r in self._query(
            "SELECT at, event, ip, user_agent FROM uses WHERE code_id = ? ORDER BY at DESC LIMIT ?",
            (code_id, events))]
        return out

    # --------------------------------------------------------- checking
    def find_active(self, code: str | None) -> int | None:
        if not code:
            return None
        rows = self._query("SELECT id FROM codes WHERE code = ? AND active = 1", (normalize(code),))
        return rows[0]["id"] if rows else None

    def record(self, code_id: int, event: str, ip: str | None, user_agent: str | None) -> bool:
        """Log a use. Returns False for a repeat visit inside VISIT_WINDOW."""
        if event not in EVENTS:
            raise ValueError(event)
        now = self.clock()
        if event == "visit" and self._query(
            "SELECT 1 FROM uses WHERE code_id = ? AND event = 'visit' AND ip IS ? AND at > ?",
            (code_id, ip, now - VISIT_WINDOW),
        ):
            return False
        self._write("INSERT INTO uses (code_id, at, event, ip, user_agent) VALUES (?, ?, ?, ?, ?)",
                    (code_id, now, event, ip, (user_agent or "")[:300] or None))
        return True
