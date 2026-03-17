from __future__ import annotations

from pymongo import MongoClient

try:
    from rapidfuzz import fuzz  # type: ignore
    _HAS_RAPIDFUZZ = True
except Exception:
    _HAS_RAPIDFUZZ = False
    fuzz = None

import difflib

from musiccrs.text_utils import normalize_text

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"


def _db():
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]


def search_tracks_fuzzy(title: str, artist: str | None = None, limit: int = 10) -> list[dict]:
    """
    Fuzzy search tracks by title (+ optional artist).
    Uses a cheap Mongo regex prefilter then rapidfuzz scoring in Python.
    """
    title_n = normalize_text(title)
    if not title_n:
        return []

    tokens = title_n.split()
    regex = ".*".join(tokens[:4])  # loose contains in-order
    q = {"track_name": {"$regex": regex, "$options": "i"}}
    if artist:
        q["artist_name"] = {"$regex": artist, "$options": "i"}

    db = _db()
    cur = db.tracks.find(q).limit(200)
    cand = list(cur)

    def _score(a: str, b: str) -> int:
        if _HAS_RAPIDFUZZ and fuzz is not None:
            return int(fuzz.token_set_ratio(a, b))
        return int(difflib.SequenceMatcher(None, a, b).ratio() * 100)

    scored = []
    for d in cand:
        s_title = normalize_text(d.get("track_name", ""))
        s_artist = normalize_text(d.get("artist_name", ""))
        score = _score(title_n, s_title)
        if artist:
            score = int(0.7 * score + 0.3 * _score(normalize_text(artist), s_artist))
        scored.append((score, d))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[: int(limit)]]

