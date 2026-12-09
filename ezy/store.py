"""Local SQLite store: download history and connection events.

Schema is versioned (PRAGMA user_version) and migrated forward on start. Writes go through one lock,
so threads can record events safely. Old events are pruned (keeps 90 days)."""

import json
import sqlite3
import threading
import time

SCHEMA_VERSION = 1

MIGRATIONS = {
    1: """
    CREATE TABLE IF NOT EXISTS history (
        id TEXT PRIMARY KEY, kind TEXT, name TEXT, source TEXT, path TEXT, size INTEGER,
        added REAL, finished REAL, avg_speed REAL, links TEXT, sha256 TEXT, verify TEXT
    );
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL, level TEXT, text TEXT
    );
    CREATE INDEX IF NOT EXISTS events_t ON events(t);
    """,
}


class Store:
    def __init__(self, path):
        self.path = str(path)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self._migrate()
        self.prune()

    def _migrate(self):
        v = self.db.execute("PRAGMA user_version").fetchone()[0]
        for n in range(v + 1, SCHEMA_VERSION + 1):
            with self.lock, self.db:
                self.db.executescript(MIGRATIONS[n])
                self.db.execute(f"PRAGMA user_version={n}")

    def prune(self, days=90):
        with self.lock, self.db:
            self.db.execute("DELETE FROM events WHERE t < ?", (time.time() - days * 86400,))

    # ---- history
    def record_download(self, t):
        links = json.dumps({k: int(v) for k, v in t.link_total.items()})
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO history VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.id, t.kind, t.name, getattr(t, "url", None) or getattr(t, "source", ""), t.path, int(t.total),
                 t.added, t.finished or time.time(), t.avg_speed, links, t.sha256, t.verify))

    def update_hash(self, t):
        with self.lock, self.db:
            self.db.execute("UPDATE history SET sha256=?, verify=? WHERE id=?", (t.sha256, t.verify, t.id))

    def history(self, limit=200):
        with self.lock:
            rows = self.db.execute("SELECT id, kind, name, source, path, size, added, finished, avg_speed, links, "
                                   "sha256, verify FROM history ORDER BY finished DESC LIMIT ?", (limit,)).fetchall()
        keys = ("id", "kind", "name", "source", "path", "size", "added", "finished", "avg_speed", "links", "sha256", "verify")
        out = []
        for r in rows:
            d = dict(zip(keys, r))
            d["links"] = json.loads(d["links"] or "{}")
            out.append(d)
        return out

    def clear_history(self):
        with self.lock, self.db:
            self.db.execute("DELETE FROM history")

    # ---- events
    def add_event(self, level, text):
        with self.lock, self.db:
            self.db.execute("INSERT INTO events(t, level, text) VALUES (?,?,?)", (time.time(), level, text))

    def events(self, limit=200):
        with self.lock:
            return self.db.execute("SELECT t, level, text FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
