from pymongo import MongoClient
import re

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "musiccrs"

def connect_db():
    client = MongoClient(MONGO_URI)
    return client[DB_NAME]

db = connect_db()
# db.playlists.create_index("tracks.track_uri")

def song_exists(artist: str, title: str):
    track = db.tracks.find_one({
        "artist_name": artist, "track_name": title
    }, collation={"locale": "en", "strength": 2})

    return track


def find_by_title(title: str, limit: int = 100):
    if not title:
        return []

    col = db.tracks

    # Direct exact match query
    cursor = col.find({"track_name": title.strip()}).limit(limit)

    return [doc for doc in cursor]



import re

def most_frequent_artist_in_album(album_name: str):

    compilation_keywords = [
        r"best\s+of",
        r"greatest\s+hits",
        r"hits\s+of",
        r"now\s+that('|’)s",
        r"the\s+very\s+best",
        r"ultimate\s+collection",
        r"essentials"
    ]

    # Build a single regex pattern to match any of the keywords, case-insensitive
    pattern = "|".join(compilation_keywords)

    # MongoDB aggregation pipeline
    pipeline = [
        {"$match": {"album_name": {"$regex": pattern, "$options": "i"}}},
        {"$group": {"_id": "$artist_name", "count": {"$sum": 1}}},        
        {"$sort": {"count": -1}},                                          
        {"$limit": 1}                                                      
    ]
    

    result = list(db.tracks.aggregate(pipeline))
    return result


def get_artist_albums(artist):
    """
    Get all unique albums by an artist.
    Returns a list of album names.
    """
    albums = db.tracks.distinct("album_name", {"artist_name": artist})
    return albums


def get_most_popular_artist_album(artist):
    """
    Find which album by an artist appears in the most playlists.
    Returns tuple of (album_name, playlist_count).
    """
    
    # Aggregation pipeline to find most popular album
    pipeline = [
        # Unwind the tracks array in playlists
        {"$unwind": "$tracks"},
        # Lookup track information
        {"$lookup": {
            "from": "tracks",
            "localField": "tracks.track_uri",
            "foreignField": "_id",
            "as": "track_info"
        }},
        # Unwind track_info
        {"$unwind": "$track_info"},
        # Match the specific artist
        {"$match": {"track_info.artist_name": artist}},
        # Group by album and count playlists
        {"$group": {
            "_id": "$track_info.album_name",
            "playlist_count": {"$sum": 1}
        }},
        # Sort by count descending
        {"$sort": {"playlist_count": -1}},
        # Get top result
        {"$limit": 1}
    ]
    
    result = list(db.playlists.aggregate(pipeline))
    
    if result:
        return (result[0]["_id"], result[0]["playlist_count"])
    return (None, 0)


def get_track_playlist_count(track_uri):
    return db.playlists.count_documents(
        {"tracks.track_uri": track_uri},
        hint="tracks.track_uri_1"  # optional: force MongoDB to use the index
    )


def get_artist_track_count(artist):
    """
    Count total number of tracks by an artist in the database.
    Returns the count.
    """
    count = db.tracks.count_documents({"artist_name": artist})
    return count


def who_sings(title, limit=20):
    cursor = db.tracks.find(
        {"track_name": title},
        collation={"locale": "en", "strength": 2}
    ).limit(limit)
    
    return list(cursor)

if __name__ == "__main__":
    artist = "Missy Elliott"
    title = "Lose Control (feat. Ciara & Fat Man Scoop)"
    track = song_exists(artist, title)
    if track:
        # print(f"Found '{title}' by {artist} in database.")
        print(track)
    else:
        print(f"'{title}' by {artist} not found.")
        
    
    # candidates = find_by_title("mohsen", limit=10)
    # print("Candidates found:", candidates)
