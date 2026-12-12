"""SQLite persistence with transactional snapshots and structured events."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS missions (id TEXT PRIMARY KEY, state TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, mission TEXT NOT NULL, data TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS events_mission ON events(mission, seq)")
            db.execute("CREATE TABLE IF NOT EXISTS configs (agent TEXT PRIMARY KEY, data TEXT NOT NULL)")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def save(db, state):
        db.execute("INSERT INTO missions VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",
                   (state["id"], json.dumps(state)))

    @staticmethod
    def load(db, mission):
        row = db.execute("SELECT state FROM missions WHERE id=?", (mission,)).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def events(db, mission, after=0):
        return [{"seq": seq, **json.loads(data)} for seq, data in db.execute(
            "SELECT seq,data FROM events WHERE mission=? AND seq>? ORDER BY seq LIMIT 500",
            (mission, after))]
