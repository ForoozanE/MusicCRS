# setup_mongodb_optimized.py

import json
from pathlib import Path
from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"

def connect_db():
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    return db

def create_collections(db):
    playlists = db.playlists
    playlists.create_index("name")

    tracks = db.tracks
    tracks.create_index("track_name")
    tracks.create_index("artist_name")
    tracks.create_index("album_name")

    print("Collections and indexes created successfully!")

# ----------------------------------------------------------------------

def insert_tracks_and_playlists_bulk(db, json_file_path, batch_size=1000):
    """Optimized bulk insert for playlists and tracks."""
    tracks_coll = db.tracks
    playlists_coll = db.playlists

    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    track_operations = []
    playlist_operations = []

    for playlist in data['playlists']:
        playlist_doc = {
            "_id": playlist['pid'],
            "name": playlist['name'],
            "collaborative": playlist.get('collaborative', False) == "true",
            "modified_at": playlist.get('modified_at'),
            "num_tracks": playlist.get('num_tracks'),
            "num_albums": playlist.get('num_albums'),
            "num_followers": playlist.get('num_followers'),
            "tracks": []
        }

        for track in playlist['tracks']:
            track_doc = {
                "_id": track['track_uri'],
                "track_name": track['track_name'],
                "artist_name": track['artist_name'],
                "artist_uri": track['artist_uri'],
                "album_name": track['album_name'],
                "album_uri": track['album_uri'],
                "duration_ms": track['duration_ms']
            }
            track_operations.append(UpdateOne(
                {"_id": track_doc["_id"]}, {"$setOnInsert": track_doc}, upsert=True
            ))

            playlist_doc["tracks"].append({
                "pos": track['pos'],
                "track_uri": track['track_uri']
            })

        playlist_operations.append(UpdateOne(
            {"_id": playlist_doc["_id"]}, {"$setOnInsert": playlist_doc}, upsert=True
        ))

        # Insert in batches for efficiency
        if len(track_operations) >= batch_size:
            try:
                tracks_coll.bulk_write(track_operations, ordered=False)
            except BulkWriteError as bwe:
                print("Bulk write error for tracks:", bwe.details)
            track_operations.clear()

        if len(playlist_operations) >= batch_size:
            try:
                playlists_coll.bulk_write(playlist_operations, ordered=False)
            except BulkWriteError as bwe:
                print("Bulk write error for playlists:", bwe.details)
            playlist_operations.clear()

    # Insert remaining operations
    if track_operations:
        try:
            tracks_coll.bulk_write(track_operations, ordered=False)
        except BulkWriteError as bwe:
            print("Bulk write error for tracks:", bwe.details)

    if playlist_operations:
        try:
            playlists_coll.bulk_write(playlist_operations, ordered=False)
        except BulkWriteError as bwe:
            print("Bulk write error for playlists:", bwe.details)

    print(f"Inserted data from {json_file_path} successfully!")

# ----------------------------------------------------------------------

def load_all_slices(db, data_dir="data", num_files=None, start_index=0):
    
    slice_files = list(Path(data_dir).glob("mpd.slice.*.json"))
    
    slice_files.sort()  # Ensure consistent order
    if not slice_files:
        print(f"No JSON slice files found in '{data_dir}' folder!")
        return

    if num_files:
        slice_files = slice_files[start_index:num_files+start_index]
    
    for file_path in slice_files:
        print(f"Processing {file_path}...")
        insert_tracks_and_playlists_bulk(db, file_path)

# ----------------------------------------------------------------------

if __name__ == "__main__":
    print("Setting up MongoDB database...")
    db = connect_db()

    # Optional cleanup for re-runs
    # db.tracks.drop()
    # db.playlists.drop()

    # create_collections(db)
    load_all_slices(db, data_dir="../mpd.v1/data", num_files=100, start_index=300)
    print("MongoDB setup complete!")
