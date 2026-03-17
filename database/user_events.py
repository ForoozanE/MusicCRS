"""
R7.4 Optional User Events Module

This module enriches memory logging with:
- per-track listening history
- inferred moods/themes from genre
- last known user interaction with a track

It is OPTIONAL. If the collection or data does not exist, all functions
fail safely and return None without affecting the agent.
"""

from pymongo import MongoClient
from typing import Optional, Dict, Any

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"


def connect_db():
    """Connect to MongoDB for optional user event enrichment."""
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]


db = connect_db()


def get_user_event(user_id: str, track_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve the most recent user event for a specific track.

    Expected schema for user_events collection (optional):
        user_id: str
        track_id: str
        song_moods: [str]
        genre: str
        last_played: datetime

    Returns:
        dict or None
    """
    try:
        if "user_events" not in db.list_collection_names():
            return None

        result = (
            db.user_events.find_one(
                {"user_id": user_id, "track_id": track_id},
                sort=[("last_played", -1)]
            )
        )

        if not result:
            return None

        # Convert ObjectId to string so agent can safely use it
        if "_id" in result:
            result["_id"] = str(result["_id"])

        return result

    except Exception:
        # Always fail safely
        return None


def genre_to_themes(genre: str) -> list:
    """
    Map a genre to thematic tags.

    This helps MusicCRS enrich songs if user_events exists.
    """
    if not genre:
        return []

    genre_lower = genre.lower()

    if "pop" in genre_lower:
        return ["upbeat", "energetic"]

    if "rock" in genre_lower:
        return ["energetic", "intense"]

    if "indie" in genre_lower:
        return ["emotional", "calm"]

    if "hip hop" in genre_lower or "rap" in genre_lower:
        return ["energetic", "urban"]

    if "r&b" in genre_lower:
        return ["romantic", "smooth"]

    if "jazz" in genre_lower:
        return ["relaxing", "calm"]

    if "classical" in genre_lower:
        return ["calm", "focused"]

    if "ambient" in genre_lower:
        return ["relaxing", "soft"]

    # fallback
    return ["happy"]