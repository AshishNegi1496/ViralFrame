"""SQLite persistence (jobs, devices, uploads, media, audit). One lock-guarded connection."""
from __future__ import annotations
import json, sqlite3, threading, time
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, name TEXT, token_hash TEXT UNIQUE,
  created REAL, last_seen REAL, last_ip TEXT, revoked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS uploads(id TEXT PRIMARY KEY, device_id TEXT, filename TEXT, size INTEGER,
  received INTEGER DEFAULT 0, mime TEXT, kind TEXT, tmp_path TEXT, status TEXT, media_id TEXT, created REAL);
CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY, name TEXT, path TEXT UNIQUE, kind TEXT, size INTEGER,
  source TEXT, folder TEXT, created REAL, thumb_path TEXT);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, parent_id TEXT, device_id TEXT, status TEXT, stage TEXT,
  progress REAL DEFAULT 0, eta_s REAL, message TEXT, prompt TEXT, params TEXT, story TEXT, timeline TEXT,
  output_path TEXT, error TEXT, review TEXT, deleted INTEGER DEFAULT 0, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS job_events(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, ts REAL, type TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS ev_job ON job_events(job_id, id);
CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY, ts REAL, device_id TEXT, text TEXT, command TEXT,
  status TEXT, result TEXT);
"""


class DB:
    def __init__(self, path: Path):
        self._c = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._c.execute("PRAGMA journal_mode=WAL")
            self._c.executescript(SCHEMA)

    def run(self, sql: str, args: Iterable[Any] = ()) -> int:
        with self._lock:
            return self._c.execute(sql, tuple(args)).lastrowid

    def all(self, sql: str, args: Iterable[Any] = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._c.execute(sql, tuple(args)).fetchall()]

    def one(self, sql: str, args: Iterable[Any] = ()) -> dict | None:
        rows = self.all(sql, args)
        return rows[0] if rows else None


def now() -> float:
    return time.time()


def jdump(o: Any) -> str:
    return json.dumps(o, ensure_ascii=False)
