from __future__ import annotations

from datetime import datetime
from typing import Any

from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"


def _db():
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]


def init() -> None:
    db = _db()
    if "user_actions" not in db.list_collection_names():
        db.create_collection("user_actions")
    db.user_actions.create_index([("user_id", 1), ("timestamp", -1)])
    db.user_actions.create_index([("user_id", 1), ("action", 1)])
    db.user_actions.create_index([("user_id", 1), ("song_title", 1)])
    db.user_actions.create_index([("user_id", 1), ("artist_name", 1)])


def log_action(user_id: str, action: str, song_title: str = "", artist_name: str = "", meta: dict[str, Any] | None = None) -> None:
    db = _db()
    doc = {
        "user_id": user_id,
        "timestamp": datetime.utcnow(),
        "action": action,
        "song_title": song_title,
        "artist_name": artist_name,
        "meta": meta or {},
    }
    db.user_actions.insert_one(doc)


def recent_actions(user_id: str, days: int = 7, limit: int = 10) -> list[dict]:
    db = _db()
    start = datetime.utcnow()
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    # naive window
    cur = (
        db.user_actions.find({"user_id": user_id})
        .sort("timestamp", -1)
        .limit(int(limit))
    )
    out = list(cur)
    for d in out:
        d["_id"] = str(d.get("_id"))
    return out


def search_actions(user_id: str, song_title: str | None = None, artist_name: str | None = None, limit: int = 10) -> list[dict]:
    db = _db()
    q: dict[str, Any] = {"user_id": user_id}
    if song_title:
        q["song_title"] = {"$regex": song_title, "$options": "i"}
    if artist_name:
        q["artist_name"] = {"$regex": artist_name, "$options": "i"}
    cur = db.user_actions.find(q).sort("timestamp", -1).limit(int(limit))
    out = list(cur)
    for d in out:
        d["_id"] = str(d.get("_id"))
    return out

