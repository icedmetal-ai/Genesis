"""The append-only, hash-chained event log (design §8).

One SQLite database per run. Every event's hash covers the previous event's
hash, so a published log can be checked end to end: any edited, inserted or
missing event breaks the chain. Triggers refuse UPDATE and DELETE. The log is
never visible to the inhabitant.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

GENESIS_HASH = "0" * 64
KINDS = frozenset({
    "manifest", "bootstrap", "prompt", "generation", "parse", "operation", "result", "tick",
    "snapshot", "operator", "tripwire", "budget", "error", "checkpoint", "end",
})

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY, cycle INTEGER NOT NULL, kind TEXT NOT NULL,
    payload TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events
    BEGIN SELECT RAISE(ABORT, 'event log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events
    BEGIN SELECT RAISE(ABORT, 'event log is append-only'); END;
"""


class LogError(RuntimeError):
    """A log write failed. Runs stop on this (fail closed)."""


@dataclass(frozen=True)
class Event:
    seq: int
    cycle: int
    kind: str
    payload: dict
    prev_hash: str
    hash: str


def canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def event_hash(prev_hash: str, seq: int, cycle: int, kind: str, payload_text: str) -> str:
    # Fields joined with a unit separator so no two different events can serialize the same way.
    data = "\x1f".join([prev_hash, str(seq), str(cycle), kind, payload_text])
    return hashlib.sha256(data.encode()).hexdigest()


class EventLog:
    def __init__(self, path: Path, readonly: bool = False):
        self.path = Path(path)
        if readonly:
            self.db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        else:
            self.db = sqlite3.connect(self.path)
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript(SCHEMA)
        row = self.db.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        self.last_seq, self.last_hash = (row[0], row[1]) if row else (0, GENESIS_HASH)

    def append(self, cycle: int, kind: str, payload: dict) -> Event:
        if kind not in KINDS:
            raise LogError(f"unknown event kind {kind!r}")
        seq = self.last_seq + 1
        text = canonical(payload)
        h = event_hash(self.last_hash, seq, cycle, kind, text)
        try:
            self.db.execute(
                "INSERT INTO events (seq, cycle, kind, payload, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?)",
                (seq, cycle, kind, text, self.last_hash, h),
            )
        except sqlite3.Error as e:
            raise LogError(f"log write failed: {e}") from e
        ev = Event(seq, cycle, kind, payload, self.last_hash, h)
        self.last_seq, self.last_hash = seq, h
        return ev

    def commit(self) -> None:
        try:
            self.db.commit()
        except sqlite3.Error as e:
            raise LogError(f"log commit failed: {e}") from e

    def close(self) -> None:
        self.db.close()

    def events(self, kinds: set[str] | None = None) -> Iterator[Event]:
        for seq, cycle, kind, payload, prev, h in self.db.execute(
            "SELECT seq, cycle, kind, payload, prev_hash, hash FROM events ORDER BY seq"
        ):
            if kinds is None or kind in kinds:
                yield Event(seq, cycle, kind, json.loads(payload), prev, h)

    def verify(self) -> tuple[bool, str]:
        """Check the whole chain. Returns (ok, message)."""
        prev, expected_seq = GENESIS_HASH, 1
        for seq, cycle, kind, payload, prev_hash, h in self.db.execute(
            "SELECT seq, cycle, kind, payload, prev_hash, hash FROM events ORDER BY seq"
        ):
            if seq != expected_seq:
                return False, f"gap: expected seq {expected_seq}, found {seq}"
            if prev_hash != prev:
                return False, f"seq {seq}: prev_hash does not match the previous event"
            if event_hash(prev_hash, seq, cycle, kind, payload) != h:
                return False, f"seq {seq}: hash does not match its contents"
            prev, expected_seq = h, seq + 1
        return True, f"{expected_seq - 1} events, chain intact, head {prev[:16]}"

    def export_jsonl(self, out: Path) -> int:
        n = 0
        with open(out, "w") as f:
            for ev in self.events():
                f.write(canonical({
                    "seq": ev.seq, "cycle": ev.cycle, "kind": ev.kind, "payload": ev.payload,
                    "prev_hash": ev.prev_hash, "hash": ev.hash,
                }) + "\n")
                n += 1
        return n
