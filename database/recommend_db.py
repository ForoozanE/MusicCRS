from __future__ import annotations

from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"


def _db():
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]


def recommend_by_cooccurrence(seed_track_uris: list[str], limit: int = 5) -> list[dict]:
    """
    Recommend tracks that co-occur with the seed tracks in existing playlists.

    Assumes playlists schema from database/set_up.py:
      playlists: { _id: pid, name: str, tracks: [{pos:int, track_uri:str}, ...] }
      tracks: { _id: track_uri, track_name, artist_name, album_name, duration_ms }

    Returns list of:
      {track_uri, track_name, artist_name, album_name, score, cooccur_playlists}
    """
    if not seed_track_uris:
        return []

    db = _db()

    pipeline = [
        {"$match": {"tracks.track_uri": {"$in": seed_track_uris}}},
        {"$project": {"_id": 1, "tracks": 1}},
        {"$unwind": "$tracks"},
        {"$match": {"tracks.track_uri": {"$nin": seed_track_uris}}},
        {"$group": {"_id": "$tracks.track_uri", "cooccur_playlists": {"$addToSet": "$_id"}, "score": {"$sum": 1}}},
        {"$sort": {"score": -1}},
        {"$limit": int(limit) * 20},
        {
            "$lookup": {
                "from": "tracks",
                "localField": "_id",
                "foreignField": "_id",
                "as": "track",
            }
        },
        {"$unwind": "$track"},
        {
            "$project": {
                "_id": 0,
                "track_uri": "$_id",
                "track_name": "$track.track_name",
                "artist_name": "$track.artist_name",
                "album_name": "$track.album_name",
                "duration_ms": "$track.duration_ms",
                "score": 1,
                "cooccur_playlists_count": {"$size": "$cooccur_playlists"},
            }
        },
        {"$sort": {"score": -1, "cooccur_playlists_count": -1}},
        {"$limit": int(limit)},
    ]

    return list(db.playlists.aggregate(pipeline))


def sample_tracks_from_playlists(playlist_ids: list[int], limit: int) -> list[dict]:
    """
    Fetch distinct tracks from a set of playlists, returning track docs.
    """
    if not playlist_ids:
        return []
    db = _db()

    pipeline = [
        {"$match": {"_id": {"$in": playlist_ids}}},
        {"$unwind": "$tracks"},
        {"$group": {"_id": "$tracks.track_uri"}},
        {"$limit": int(limit) * 5},
        {"$lookup": {"from": "tracks", "localField": "_id", "foreignField": "_id", "as": "track"}},
        {"$unwind": "$track"},
        {"$project": {"_id": 0, "track_uri": "$track._id", "track_name": "$track.track_name", "artist_name": "$track.artist_name", "album_name": "$track.album_name", "duration_ms": "$track.duration_ms"}},
        {"$limit": int(limit)},
    ]
    return list(db.playlists.aggregate(pipeline))


def find_playlists_by_name_keywords(keywords: list[str], limit: int = 20) -> list[dict]:
    """
    Find playlists whose name matches any of the keywords (case-insensitive regex).
    Returns playlist docs with _id and name and num_tracks (if present).
    """
    if not keywords:
        return []
    db = _db()
    regex = "|".join([k for k in keywords if k])
    if not regex:
        return []
    cur = db.playlists.find({"name": {"$regex": regex, "$options": "i"}}, {"_id": 1, "name": 1, "num_tracks": 1}).limit(int(limit))
    return list(cur)

