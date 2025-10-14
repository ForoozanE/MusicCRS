"""MusicCRS conversational agent."""

import ollama
from dialoguekit.core.annotated_utterance import AnnotatedUtterance
from dialoguekit.core.dialogue_act import DialogueAct
from dialoguekit.core.intent import Intent
from dialoguekit.core.slot_value_annotation import SlotValueAnnotation
from dialoguekit.core.utterance import Utterance
from dialoguekit.participant.agent import Agent
from dialoguekit.participant.participant import DialogueParticipant
from dialoguekit.platforms import FlaskSocketPlatform
import re
import sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import check_exist

# Config
OLLAMA_HOST = "https://ollama.ux.uis.no"
OLLAMA_MODEL = "llama3.3:70b"
OLLAMA_API_KEY = "SET YOUR API KEY HERE"

# Intents
_INTENT_OPTIONS = Intent("OPTIONS")
_INTENT_INFO = Intent("INFO")
_INTENT_HELP = Intent("HELP")
_INTENT_ADD = Intent("ADD_TRACK")
_INTENT_REMOVE = Intent("REMOVE_TRACK")
_INTENT_VIEW = Intent("VIEW_PLAYLIST")
_INTENT_VIEW_NAME = Intent("VIEW_PLAYLIST_NAME")
_INTENT_CLEAR = Intent("CLEAR_PLAYLIST")
_INTENT_CREATE_PLAYLIST = Intent("CREATE_PLAYLIST")
_INTENT_SWITCH_PLAYLIST = Intent("SWITCH_PLAYLIST")
_INTENT_DELETE_PLAYLIST = Intent("DELETE_PLAYLIST")
_INTENT_LIST_PLAYLISTS = Intent("LIST_PLAYLISTS")
_INTENT_QUERY_TRACK = Intent("QUERY_TRACK")
_INTENT_QUERY_ARTIST = Intent("QUERY_ARTIST")
_INTENT_PLAYLIST_STATS = Intent("PLAYLIST_STATS")


class MusicCRS(Agent):
    def __init__(self, use_llm: bool = True):
        """Initialize MusicCRS agent."""
        super().__init__(id="MusicCRS")

        if use_llm:
            self._llm = ollama.Client(
                host=OLLAMA_HOST,
                headers={"Authorization": f"Bearer {OLLAMA_API_KEY}"},
            )
        else:
            self._llm = None

        self._playlists = {"default": []}
        self._current_playlist = "default"

    # Playlist Logic

    def add_song(self, artist: str, title: str):
        if not artist or not title:
            return "Please provide the artist and title in the format: /add Artist : Title", []

        track = check_exist.song_exists(artist, title)
        if track:
            song_entry = {
                "artist": track["artist_name"],
                "title": track["track_name"],
                "album": track.get("album_name", ""),
                "duration_ms": track.get("duration_ms", 0),
                "track_uri": track.get("_id") or track.get("track_uri", "")
            }
            self._playlists[self._current_playlist].append(song_entry)
            return f"Added '{title}' by {artist} to playlist '{self._current_playlist}'.", [
                DialogueAct(
                    intent=_INTENT_ADD,
                    annotations=[
                        SlotValueAnnotation("playlist", self._current_playlist),
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("title", title),
                    ],
                )
            ]
        else:
            return f"'{title}' by {artist} was not found in the database.", []

    def remove_song(self, artist: str, title: str):
        playlist = self._playlists[self._current_playlist]
        # Find song entry in playlist
        song_entry = None
        for song in playlist:
            if song["artist"] == artist and song["title"] == title:
                song_entry = song
                break
        
        if song_entry:
            playlist.remove(song_entry)
            return f"Removed '{title}' by {artist} from playlist '{self._current_playlist}'.", [
                DialogueAct(
                    intent=_INTENT_REMOVE,
                    annotations=[
                        SlotValueAnnotation("playlist", self._current_playlist),
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("title", title),
                    ],
                )
            ]
        else:
            return f"'{title}' by {artist} is not in playlist '{self._current_playlist}'.", []
    
    def view_playlist(self):
        playlist = self._playlists[self._current_playlist]
        if playlist:
            playlist_items = [f"'{song['title']}' by {song['artist']}" for song in playlist]
            playlist_str = "<ol>\n" + "\n".join([f"<li>{item}</li>" for item in playlist_items]) + "\n</ol>"
            return (
                f"Playlist '{self._current_playlist}':\n{playlist_str}",
                [
                    DialogueAct(
                        intent=_INTENT_VIEW,
                        annotations=[SlotValueAnnotation("playlist", self._current_playlist)]
                        + [SlotValueAnnotation("track", f"{song['artist']}:{song['title']}") for song in playlist],
                    )
                ]
            )
        else:
            return (
                f"Playlist '{self._current_playlist}' is empty.",
                [
                    DialogueAct(
                        intent=_INTENT_VIEW,
                        annotations=[SlotValueAnnotation("playlist", self._current_playlist)]
                    )
                ]
            )


    def view_playlist_by_name(self, name: str):
        if name not in self._playlists:
            return f"Playlist '{name}' does not exist.", []
        playlist = self._playlists[name]
        print(playlist)
        if playlist:
            playlist_items = [f"'{song['title']}' by {song['artist']}" for song in playlist]
            playlist_str = "<ol>\n" + "\n".join([f"<li>{item}</li>" for item in playlist_items]) + "\n</ol>"
            return f"Playlist '{name}':\n{playlist_str}", [
                DialogueAct(
                    intent=_INTENT_VIEW_NAME,
                    annotations=[SlotValueAnnotation("playlist", name)]
                    + [SlotValueAnnotation("track", f"{song['artist']}:{song['title']}") for song in playlist],
                )
            ]
        else:
            return (
                f"Playlist '{name}' is empty.",
                [
                    DialogueAct(
                        intent=_INTENT_VIEW,
                        annotations=[SlotValueAnnotation("playlist", name)]
                    )
                ]
            )

    def clear_playlist(self):
        self._playlists[self._current_playlist].clear()
        return f"Cleared playlist '{self._current_playlist}'.", [
            DialogueAct(intent=_INTENT_CLEAR, annotations=[SlotValueAnnotation("playlist", self._current_playlist)])
        ]

    def create_playlist(self, name: str):
        if not name:
            return "Please provide a playlist name.", []
        if name in self._playlists:
            return f"Playlist '{name}' already exists.", []
        self._playlists[name] = []
        self._current_playlist = name
        return f"Created and switched to playlist '{name}'.", [
            DialogueAct(intent=_INTENT_CREATE_PLAYLIST, annotations=[SlotValueAnnotation("playlist", name)])
        ]

    def switch_playlist(self, name: str):
        if name not in self._playlists:
            return f"Playlist '{name}' does not exist.", []
        self._current_playlist = name
        return f"Switched to playlist '{name}'.", [
            DialogueAct(intent=_INTENT_SWITCH_PLAYLIST, annotations=[SlotValueAnnotation("playlist", name)])
        ]

        
    def delete_playlist(self, name: str):
        if name not in self._playlists:
            return f"Playlist '{name}' does not exist.", []
        if name == "default":
            return "Cannot delete the default playlist.", []

        # Delete the playlist
        del self._playlists[name]

        dialogue_acts = [
            DialogueAct(
                intent=_INTENT_DELETE_PLAYLIST,
                annotations=[SlotValueAnnotation("playlist", name)]
            )
        ]

        # If we deleted the current playlist, switch to default
        if self._current_playlist == name:
            self._current_playlist = "default"
            dialogue_acts.append(
                DialogueAct(
                    intent=_INTENT_SWITCH_PLAYLIST,
                    annotations=[SlotValueAnnotation("playlist", "default")]
                )
            )
        msg = f"Deleted playlist '{name}'.\n"
        return msg, dialogue_acts


    def list_playlists(self):
        names = sorted(self._playlists.keys())
        html = "<ul>\n" + "\n".join([f"<li>{n}</li>" for n in names]) + "\n</ul>"
        return f"Playlists (current: '{self._current_playlist}'):\n{html}", [
            DialogueAct(
                intent=_INTENT_LIST_PLAYLISTS,
                annotations=[SlotValueAnnotation("playlist", n) for n in names]
            )
        ]

    # R3.3: Query Functions

    def query_track_album(self, artist: str, title: str):
        """R3.3 Track Q1: What album is [track] from?"""
        track = check_exist.song_exists(artist, title)
        if not track:
            return f"Track '{title}' by {artist} not found in database.", []
        
        album = track.get("album_name", "Unknown Album")
        return f"'{title}' by {artist} is from the album '{album}'.", [
            DialogueAct(
                intent=_INTENT_QUERY_TRACK,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("title", title),
                    SlotValueAnnotation("album", album),
                    SlotValueAnnotation("query_type", "album")
                ]
            )
        ]

    def query_track_playlists(self, artist: str, title: str):
        """R3.3 Track Q2: In how many playlists does [track] appear?"""
        track = check_exist.song_exists(artist, title)
        if not track:
            return f"Track '{title}' by {artist} not found in database.", []
        
        track_uri = track.get("_id") or track.get("track_uri")
        count = check_exist.get_track_playlist_count(track_uri)
        
        return f"'{title}' by {artist} appears in {count} playlists.", [
            DialogueAct(
                intent=_INTENT_QUERY_TRACK,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("title", title),
                    SlotValueAnnotation("playlist_count", str(count)),
                    SlotValueAnnotation("query_type", "playlists")
                ]
            )
        ]

    def query_track_artist(self, title: str):
        """R3.3 Track Q3: Who is the artist of [track]?"""
        db = check_exist.connect_db()
        # Search for track by title (case-insensitive)
        track = db.tracks.find_one({"track_name": {"$regex": f"^{title}$", "$options": "i"}})
        
        if not track:
            return f"Track '{title}' not found in database.", []
        
        artist = track.get("artist_name", "Unknown Artist")
        return f"'{title}' is by {artist}.", [
            DialogueAct(
                intent=_INTENT_QUERY_TRACK,
                annotations=[
                    SlotValueAnnotation("title", title),
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("query_type", "artist")
                ]
            )
        ]

    def query_artist_albums(self, artist: str):
        """R3.3 Artist Q1: What albums by [artist] are available?"""
        albums = check_exist.get_artist_albums(artist)
        
        if not albums:
            return f"No albums found for {artist}.", []
        
        # Limit to first 20 albums for display
        display_albums = albums[:20]
        albums_html = "<ol>\n" + "\n".join([f"<li>{album}</li>" for album in display_albums]) + "\n</ol>"
        
        more_text = f"\n(Showing {len(display_albums)} of {len(albums)} albums)" if len(albums) > 20 else ""
        
        return f"{artist} has {len(albums)} album(s) available:\n{albums_html}{more_text}", [
            DialogueAct(
                intent=_INTENT_QUERY_ARTIST,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("album_count", str(len(albums))),
                    SlotValueAnnotation("query_type", "albums")
                ]
            )
        ]

    def query_artist_popular_album(self, artist: str):
        """R3.3 Artist Q2: Which [artist] album appears in most playlists?"""
        album, count = check_exist.get_most_popular_artist_album(artist)
        
        if not album:
            return f"No playlist data found for {artist}.", []
        
        return f"'{album}' by {artist} is the most popular, appearing in {count} playlists.", [
            DialogueAct(
                intent=_INTENT_QUERY_ARTIST,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("album", album),
                    SlotValueAnnotation("playlist_count", str(count)),
                    SlotValueAnnotation("query_type", "popular_album")
                ]
            )
        ]

    def query_artist_track_count(self, artist: str):
        """R3.3 Artist Q3 (BONUS): How many tracks by [artist]?"""
        count = check_exist.get_artist_track_count(artist)
        
        if count == 0:
            return f"No tracks found for {artist}.", []
        
        return f"{artist} has {count} tracks in the database.", [
            DialogueAct(
                intent=_INTENT_QUERY_ARTIST,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("track_count", str(count)),
                    SlotValueAnnotation("query_type", "track_count")
                ]
            )
        ]

    def query_track_duration(self, artist: str, title: str):
        """R3.3 Track Q4 (BONUS): How long is [track]?"""
        track = check_exist.song_exists(artist, title)
        if not track:
            return f"Track '{title}' by {artist} not found in database.", []
        
        duration_ms = track.get("duration_ms", 0)
        minutes = duration_ms // 60000
        seconds = (duration_ms % 60000) // 1000
        
        return f"'{title}' by {artist} is {minutes}:{seconds:02d} long.", [
            DialogueAct(
                intent=_INTENT_QUERY_TRACK,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("title", title),
                    SlotValueAnnotation("duration", f"{minutes}:{seconds:02d}"),
                    SlotValueAnnotation("query_type", "duration")
                ]
            )
        ]

    def query_artist_in_playlist(self, artist: str):
        """R3.3 Artist Q4: How many [artist] songs are in current playlist?"""
        playlist = self._playlists[self._current_playlist]
        
        # Find all tracks by this artist in current playlist
        artist_tracks = [song for song in playlist if song['artist'] == artist]
        count = len(artist_tracks)
        
        if count == 0:
            return f"No {artist} tracks in '{self._current_playlist}'.", [
                DialogueAct(
                    intent=_INTENT_QUERY_ARTIST,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("track_count", "0"),
                        SlotValueAnnotation("playlist", self._current_playlist),
                        SlotValueAnnotation("query_type", "in_playlist")
                    ]
                )
            ]
        
        # Build track list
        track_list = "<ul>\n" + "\n".join([f"<li>{song['title']}</li>" for song in artist_tracks]) + "\n</ul>"
        
        return f"{artist} has {count} track(s) in '{self._current_playlist}':\n{track_list}", [
            DialogueAct(
                intent=_INTENT_QUERY_ARTIST,
                annotations=[
                    SlotValueAnnotation("artist", artist),
                    SlotValueAnnotation("track_count", str(count)),
                    SlotValueAnnotation("playlist", self._current_playlist),
                    SlotValueAnnotation("query_type", "in_playlist")
                ]
            )
        ]

    # R3.5: Playlist Statistics

    def get_playlist_stats(self):
        """R3.5: Get statistics for current playlist"""
        playlist = self._playlists[self._current_playlist]
        
        if not playlist:
            return f"Playlist '{self._current_playlist}' is empty. Add some songs first!", []
        
        # Calculate basic statistics
        total_tracks = len(playlist)
        total_duration_ms = sum(song.get("duration_ms", 0) for song in playlist)
        
        # Convert duration to readable format
        total_seconds = total_duration_ms // 1000
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        
        # Format duration
        if hours > 0:
            duration_str = f"{hours}h {minutes}m {seconds}s"
        elif minutes > 0:
            duration_str = f"{minutes}m {seconds}s"
        else:
            duration_str = f"{seconds}s"
        
        # Count artists and find top artist
        artist_count = {}
        for song in playlist:
            artist = song["artist"]
            artist_count[artist] = artist_count.get(artist, 0) + 1
        
        unique_artists = len(artist_count)
        top_artist = max(artist_count, key=artist_count.get) if artist_count else "N/A"
        top_artist_count = artist_count.get(top_artist, 0)
        top_artist_percent = int((top_artist_count / total_tracks) * 100)
        
        # Count unique albums
        unique_albums = len(set(song.get("album", "") for song in playlist if song.get("album")))
        
        # Calculate average track duration
        avg_duration_ms = total_duration_ms // total_tracks if total_tracks > 0 else 0
        avg_minutes = (avg_duration_ms // 60000)
        avg_seconds = ((avg_duration_ms % 60000) // 1000)
        
        # Format response
        stats = f"""<strong> Playlist Statistics: '{self._current_playlist}'</strong><br><br><strong>Overview:</strong><br>• Total Tracks: {total_tracks}<br>• Total Duration: {duration_str}<br>• Average Track Length: {avg_minutes}m {avg_seconds}s<br>• Unique Artists: {unique_artists}<br>• Unique Albums: {unique_albums}<br><br><strong> Top Artist:</strong><br>• {top_artist} - {top_artist_count} track(s) ({top_artist_percent}% of playlist)"""
        
        return stats, [
            DialogueAct(
                intent=_INTENT_PLAYLIST_STATS,
                annotations=[
                    SlotValueAnnotation("playlist", self._current_playlist),
                    SlotValueAnnotation("total_tracks", str(total_tracks)),
                    SlotValueAnnotation("total_duration", duration_str),
                    SlotValueAnnotation("unique_artists", str(unique_artists)),
                    SlotValueAnnotation("unique_albums", str(unique_albums)),
                    SlotValueAnnotation("top_artist", top_artist)
                ]
            )
        ]

    # Dialogue Flow

    def welcome(self) -> None:
        utterance = AnnotatedUtterance(
            "👋 Hey There! I'm MusicCRS, your personal music discovery assistant🎵",
            participant=DialogueParticipant.AGENT,
        )
        self._dialogue_connector.register_agent_utterance(utterance)

    def goodbye(self) -> None:
        utterance = AnnotatedUtterance(
            " Keep the music playing! 👋",
            dialogue_acts=[DialogueAct(intent=self.stop_intent)],
            participant=DialogueParticipant.AGENT,
        )
        self._dialogue_connector.register_agent_utterance(utterance)

    def receive_utterance(self, utterance: Utterance) -> None:
        response, dialogue_acts = (
            "🤔 Hmm, I didn't quite understand that command. "
            "Try typing <strong>/help</strong> to see what I can do!",
            []
        )

        cmd = utterance.text.strip()

        if cmd.startswith("/info"):
            response = self._info()
            dialogue_acts = [DialogueAct(intent=_INTENT_INFO)]

        elif cmd.startswith("/ask_llm "):
            prompt = cmd[9:]
            response = self._ask_llm(prompt)

        elif cmd.startswith("/options"):
            options = [
                "Play some jazz music",
                "Recommend me some pop songs",
                "Create a workout playlist",
            ]
            response = self._options(options)
            dialogue_acts = [
                DialogueAct(
                    intent=_INTENT_OPTIONS,
                    annotations=[SlotValueAnnotation("option", option) for option in options],
                )
            ]

        elif cmd.startswith("/add"):
            artist, title = self._extract_artist_title(cmd)
            response, dialogue_acts = self.add_song(artist, title)

        elif cmd.startswith("/remove"):
            artist, title = self._extract_artist_title(cmd)
            response, dialogue_acts = self.remove_song(artist, title)

        elif cmd.startswith("/view_playlist"):
            response, dialogue_acts = self.view_playlist()

        elif cmd.startswith("/clear_playlist"):
            response, dialogue_acts = self.clear_playlist()

        elif cmd.startswith("/create_playlist "):
            name = cmd[len("/create_playlist "):].strip()
            response, dialogue_acts = self.create_playlist(name)
            list_msg, _ = self.list_playlists()
            response = response + "\n" + list_msg

        elif cmd.startswith("/switch_playlist "):
            name = cmd[len("/switch_playlist "):].strip()
            response, dialogue_acts = self.switch_playlist(name)

        elif cmd.startswith("/delete_playlist "):
            name = cmd[len("/delete_playlist "):].strip()
            response, dialogue_acts = self.delete_playlist(name)

        elif cmd.startswith("/list_playlists"):
            response, dialogue_acts = self.list_playlists()

        elif cmd.startswith("/view_playlist "):
            name = cmd[len("/view_playlist "):].strip()
            response, dialogue_acts = self.view_playlist_by_name(name)

        # R3.3: Track queries
        elif cmd.startswith("/query_track_album "):
            artist, title = self._extract_artist_title(cmd.replace("/query_track_album", "/add"))
            response, dialogue_acts = self.query_track_album(artist, title)

        elif cmd.startswith("/query_track_playlists "):
            artist, title = self._extract_artist_title(cmd.replace("/query_track_playlists", "/add"))
            response, dialogue_acts = self.query_track_playlists(artist, title)

        elif cmd.startswith("/query_track_artist "):
            title = cmd[len("/query_track_artist "):].strip()
            response, dialogue_acts = self.query_track_artist(title)

        elif cmd.startswith("/query_track_duration "):
            artist, title = self._extract_artist_title(cmd.replace("/query_track_duration", "/add"))
            response, dialogue_acts = self.query_track_duration(artist, title)

        # R3.3: Artist queries
        elif cmd.startswith("/query_artist_albums "):
            artist = cmd[len("/query_artist_albums "):].strip()
            response, dialogue_acts = self.query_artist_albums(artist)

        elif cmd.startswith("/query_artist_popular "):
            artist = cmd[len("/query_artist_popular "):].strip()
            response, dialogue_acts = self.query_artist_popular_album(artist)

        elif cmd.startswith("/query_artist_count "):
            artist = cmd[len("/query_artist_count "):].strip()
            response, dialogue_acts = self.query_artist_track_count(artist)

        elif cmd.startswith("/query_artist_in_playlist "):
            artist = cmd[len("/query_artist_in_playlist "):].strip()
            response, dialogue_acts = self.query_artist_in_playlist(artist)

        # R3.5: Playlist statistics
        elif cmd.startswith("/stats"):
            response, dialogue_acts = self.get_playlist_stats()

        elif cmd.startswith("/help"):
            response = self._help()
            dialogue_acts = [DialogueAct(intent=_INTENT_HELP)]

        elif cmd == "/quit":
            self.goodbye()
            return

        self._dialogue_connector.register_agent_utterance(
            AnnotatedUtterance(
                response,
                participant=DialogueParticipant.AGENT,
                dialogue_acts=dialogue_acts,
            )
        )

    # Helper Methods

    def _info(self) -> str:
        return """
<h3>🎵 About MusicCRS</h3>
<p>I'm a conversational music recommender system designed to help you discover and organize music!</p>

<h4>What I can do:</h4>
<ul>
    <li>🎼 <strong>Build Playlists:</strong> Create, manage, and organize multiple playlists</li>
    <li>🔍 <strong>Search Music:</strong> Find songs and artists from the Spotify Million Playlist Dataset</li>
    <li>📊 <strong>Get Insights:</strong> Learn about album popularity, track counts, and more</li>
    <li>💬 <strong>Chat Naturally:</strong> Ask me questions about music in a conversational way</li>
</ul>

<p><strong>Database:</strong> I have access to thousands of tracks and playlists from Spotify!</p>
<p><strong>Need help?</strong> Type <code>/help</code> to see all available commands.</p>
"""

    def _ask_llm(self, prompt: str) -> str:
        if not self._llm:
            return "The agent is not configured to use an LLM"
        llm_response = self._llm.generate(
            model=OLLAMA_MODEL,
            prompt=prompt,
            options={"stream": False, "temperature": 0.7, "max_tokens": 100},
        )
        return f"LLM response: {llm_response['response']}"

    def _options(self, options: list[str]) -> str:
        return (
            "Here are some options:\n<ol>\n"
            + "\n".join([f"<li>{option}</li>" for option in options])
            + "</ol>\n"
        )

    def _extract_artist_title(self, command: str):
        pattern = r"^/(add|remove)\s+([^:]+)\s*:\s*(.+)$"
        match = re.match(pattern, command)
        return (match.group(2).strip(), match.group(3).strip()) if match else ("", "")

    def _help(self) -> str:
        return """Here's what you can ask me:<br><br><strong>About Artists:</strong><br>• Which [Artist Name] album is most popular?<br>  → /query_artist_popular Artist<br><br>• How many songs by [Artist Name] are available?<br>  → /query_artist_count Artist<br><br>• Show me [Artist Name] tracks in my playlist<br>  → /query_artist_in_playlist Artist<br><br><br><strong>About Songs:</strong><br>• What album is [Song] by [Artist] from?<br>  → /query_track_album Artist : Title<br><br>• How popular is [Song] by [Artist]?<br>  → /query_track_playlists Artist : Title<br><br>• Who sings [Song Name]?<br>  → /query_track_artist Title<br><br><br><strong>Manage Your Playlists:</strong><br>• Add a song: /add Artist : Title<br>• Remove a song: /remove Artist : Title<br>• View your playlist: /view_playlist<br>• Clear playlist: /clear_playlist<br>• Create new playlist: /create_playlist [name]<br>• Switch playlist: /switch_playlist [name]<br>• Delete playlist: /delete_playlist [name]<br>• List all playlists: /list_playlists<br><br><br><strong> Playlist Statistics:</strong><br>• /stats - View statistics for current playlist<br><br><br><strong>Other Commands:</strong><br>• /info - Learn about me<br>• /ask_llm [question] - Ask me anything using AI<br>• /options - Get suggestions<br>• /quit - End our conversation"""



if __name__ == "__main__":
    platform = FlaskSocketPlatform(MusicCRS)
    platform.start()
    # platform.start()
