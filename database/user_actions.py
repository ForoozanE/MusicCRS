"""
User Actions Database Module for Conversational Memory, storage and retrieval of user interaction history.
"""

from pymongo import MongoClient
from datetime import datetime
from typing import Dict, List, Optional, Any

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"


def connect_db():
    """Connect to MongoDB database."""
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]

db = connect_db()


def initialize_collections() -> None:
    """
    R7.4: Initialize user_actions collection.

    Creates the collection and indexes for efficient queries.
    It is safe to call this many times.
    """
    try:
        # Create collection if it does not exist
        if "user_actions" not in db.list_collection_names():
            db.create_collection("user_actions")

        # Indexes used by memory search
        db.user_actions.create_index([("user_id", 1), ("timestamp", -1)])
        db.user_actions.create_index([("user_id", 1), ("action", 1)])
        db.user_actions.create_index([("user_id", 1), ("attributes.moods", 1)])
        db.user_actions.create_index([("user_id", 1), ("attributes.themes", 1)])
        db.user_actions.create_index([("user_id", 1), ("song_title", 1)])
        db.user_actions.create_index([("user_id", 1), ("artist_name", 1)])

        print("User actions collection initialized successfully")
    except Exception as e:
        print(f"Error initializing collections: {e}")


    """
    R7.4: Store one interaction after it is completed.
    """
def log_user_action(user_action: Dict[str, Any]) -> bool:
    try:
        # Normalize timestamp to datetime in UTC
        ts = user_action.get("timestamp")
        if isinstance(ts, str):
            try:
                user_action["timestamp"] = datetime.fromisoformat(ts)
            except ValueError:
                # Fallback to now if parsing fails
                user_action["timestamp"] = datetime.utcnow()
        elif not isinstance(ts, datetime):
            user_action["timestamp"] = datetime.utcnow()

        # attributes dictionary has all expected arrays
        attrs = user_action.get("attributes") or {}
        attrs.setdefault("moods", [])
        attrs.setdefault("themes", [])
        attrs.setdefault("keywords", [])
        user_action["attributes"] = attrs

        db.user_actions.insert_one(user_action)
        return True
    except Exception as e:
        print(f"Error logging user action: {e}")
        return False


def _safe_parse_iso(date_str: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    """
    Internal helper: convert a string to datetime if possible.
    """
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str)
        # If date-only string (YYYY-MM-DD) and end_of_day requested
        if end_of_day and len(date_str) == 10:
            # Set to end of day
            return dt.replace(hour=23, minute=59, second=59)
        return dt
    except Exception:
        # LLM may return placeholders such as
        # "today's date in ISO format" so we ignore invalid values
        return None


def search_user_actions(
    user_id: str,
    time_range: Optional[Dict[str, str]] = None,
    action_types: Optional[List[str]] = None,
    moods: Optional[List[str]] = None,
    themes: Optional[List[str]] = None,
    keywords: Optional[List[str]] = None,
    song_title: Optional[str] = None,
    artist_name: Optional[str] = None,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    R7.4: Filter by user, optional time range, and optional attributes.
    Returns:
        List of matching user actions, most recent first.
    """
    try:
        query: Dict[str, Any] = {"user_id": user_id}

        # Time range filter
        if time_range:
            start_dt = _safe_parse_iso(time_range.get("start"), end_of_day=False)
            end_dt = _safe_parse_iso(time_range.get("end"), end_of_day=True)  # End of day for end date
            time_query: Dict[str, Any] = {}
            if start_dt is not None:
                time_query["$gte"] = start_dt
            if end_dt is not None:
                time_query["$lte"] = end_dt
            if time_query:
                query["timestamp"] = time_query

        # Action type filter. If action_types is None we search all actions.
        if action_types:
            query["action"] = {"$in": action_types}

        # Attribute filters
        if moods:
            query["attributes.moods"] = {"$in": moods}
        if themes:
            query["attributes.themes"] = {"$in": themes}
        if keywords:
            query["attributes.keywords"] = {"$in": keywords}

        # Song title filter (case insensitive partial match)
        if song_title:
            query["song_title"] = {"$regex": song_title, "$options": "i"}

        # Artist name filter (case insensitive partial match)
        if artist_name:
            query["artist_name"] = {"$regex": artist_name, "$options": "i"}

        # Execute query and sort by timestamp (most recent first)
        cursor = (
            db.user_actions.find(query)
            .sort("timestamp", -1)
            .limit(int(limit))
        )
        results: List[Dict[str, Any]] = list(cursor)

        # Convert ObjectId to string so the agent can safely send results to the LLM
        for result in results:
            if "_id" in result:
                result["_id"] = str(result["_id"])

        return results
    except Exception as e:
        print(f"Error searching user actions: {e}")
        return []