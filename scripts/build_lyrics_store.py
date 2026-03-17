from __future__ import annotations

import json
import os
from pathlib import Path

from pymongo import MongoClient

from musiccrs.lyrics_index import synthetic_lyrics

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("MONGO_DB", "musiccrs")


def main() -> None:
    out_path = Path(os.getenv("LYRICS_STORE_PATH", "data/lyrics_store.json"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    n = int(os.getenv("LYRICS_STORE_SIZE", "500"))

    db = MongoClient(MONGO_URI)[DB_NAME]
    cur = db.tracks.find({}, {"_id": 1, "track_name": 1, "artist_name": 1}).limit(n)

    rows = []
    for d in cur:
        track_uri = str(d.get("_id") or "")
        title = str(d.get("track_name") or "")
        artist = str(d.get("artist_name") or "")
        rows.append(
            {
                "track_uri": track_uri,
                "title": title,
                "artist": artist,
                # Simulated lyrics for R7.1/R7.2 (project allows simulated lyrics store)
                "lyrics": synthetic_lyrics(artist, title),
            }
        )

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    print(f"Wrote {len(rows)} lyric docs to {out_path}")


if __name__ == "__main__":
    main()

