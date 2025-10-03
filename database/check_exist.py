from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"

def connect_db():
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]

def song_exists(artist, title):
    """
    Check if a song exists in the tracks collection by artist and title.
    """
    db = connect_db()
    track = db.tracks.find_one({
        "artist_name": artist,
        "track_name": title
    })
    return track is not None

if __name__ == "__main__":
    # db = connect_db()
    artist = "Missy Elliott"
    title = "Lose Control (feat. Ciara & Fat Man Scoop)"

    if song_exists(artist, title):
        print(f"✅ Found '{title}' by {artist} in database.")
    else:
        print(f"❌ '{title}' by {artist} not found.")
