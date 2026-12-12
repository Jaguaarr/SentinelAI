"""Canonical proposal binding and append-only application events."""
from datetime import datetime, timezone
import hashlib
import json
from uuid import uuid4


def now():
    return datetime.now(timezone.utc)


def uid():
    return uuid4().hex


def event(db, state, kind, description, **details):
    entry = dict(id=uid(), mission=state["id"], timestamp=now().isoformat(),
                 type=kind, description=description, **details)
    db.execute("INSERT INTO events(mission,data) VALUES (?,?)", (state["id"], json.dumps(entry)))


def binding(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
