"""MusicCRS conversational agent (R2 + R3 baseline).

Primary interface: slash commands.
Optional: minimal natural-language shortcuts (LLM off by default).
"""

from __future__ import annotations

import os
import re
import sys
from typing import Any

from dialoguekit.core.annotated_utterance import AnnotatedUtterance
from dialoguekit.core.dialogue_act import DialogueAct
from dialoguekit.core.intent import Intent
from dialoguekit.core.slot_value_annotation import SlotValueAnnotation
from dialoguekit.core.utterance import Utterance
from dialoguekit.participant.agent import Agent
from dialoguekit.participant.participant import DialogueParticipant
from dialoguekit.platforms import FlaskSocketPlatform

# Ensure project root is on path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import check_exist
from database import fuzzy_search
from database import memory_db

# Local optional NLP/LLM helpers (single call per turn max)
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import llm_client
from database import recommend_db
from musiccrs.text_utils import normalize_text, parse_title_by_artist, parse_indices, parse_reco_selection
from musiccrs.lyrics_index import InvertedIndex, LyricsDoc, load_lyrics_store, synthetic_lyrics
from musiccrs.news_scraper import (
    fetch_billboard_music_news,
    filter_news_for_artist,
    load_cache,
    save_cache,
)


# Intents (useful for frontend/simulator)
_INTENT_INFO = Intent("INFO")
_INTENT_HELP = Intent("HELP")
_INTENT_OPTIONS = Intent("OPTIONS")

_INTENT_ADD = Intent("ADD_TRACK")
_INTENT_REMOVE = Intent("REMOVE_TRACK")
_INTENT_VIEW = Intent("VIEW_PLAYLIST")
_INTENT_CLEAR = Intent("CLEAR_PLAYLIST")

_INTENT_CREATE_PLAYLIST = Intent("CREATE_PLAYLIST")
_INTENT_SWITCH_PLAYLIST = Intent("SWITCH_PLAYLIST")
_INTENT_DELETE_PLAYLIST = Intent("DELETE_PLAYLIST")
_INTENT_LIST_PLAYLISTS = Intent("LIST_PLAYLISTS")

_INTENT_QUERY_TRACK = Intent("QUERY_TRACK")
_INTENT_QUERY_ARTIST = Intent("QUERY_ARTIST")
_INTENT_PLAYLIST_STATS = Intent("PLAYLIST_STATS")
_INTENT_ALBUM_QUERY = Intent("ALBUM_QUERY")
_INTENT_PLAY = Intent("PLAY")


class MusicCRS(Agent):
    """A simple playlist builder + music QA bot (R2 + R3)."""

    def __init__(self, use_llm: bool = False):
        super().__init__(id="MusicCRS")
        self._use_llm = bool(use_llm)

        self._playlists: dict[str, list[dict[str, Any]]] = {"default": []}
        self._current_playlist: str = "default"

        # For title-only add flow
        self._pending_choices: list[dict[str, Any]] | None = None

        # Optional "play" state for UI extensions
        self._current_track: dict[str, str] | None = None

        # R4: pending recommendations
        self._pending_recommendations: list[dict[str, Any]] | None = None

        # R7.1: lyrics inverted index (load optional store; otherwise synthetic)
        self._lyrics_index = InvertedIndex()
        self._lyrics_store_path = os.getenv("LYRICS_STORE_PATH", os.path.join("data", "lyrics_store.json"))
        docs = load_lyrics_store(self._lyrics_store_path)
        self._lyrics_index.add_docs(docs)

        # R7.4: conversational memory (Mongo)
        self._user_id = os.getenv("USER_ID", "default_user")
        try:
            memory_db.init()
        except Exception:
            pass

    # ----------------------------
    # DialogueKit entry points
    # ----------------------------

    def welcome(self) -> None:
        self._dialogue_connector.register_agent_utterance(
            AnnotatedUtterance(
                "Hi! Use /help to see what I can do.",
                participant=DialogueParticipant.AGENT,
            )
        )

    def goodbye(self) -> None:
        self._dialogue_connector.register_agent_utterance(
            AnnotatedUtterance(
                "Goodbye.",
                dialogue_acts=[DialogueAct(intent=self.stop_intent)],
                participant=DialogueParticipant.AGENT,
            )
        )

    def receive_utterance(self, utterance: Utterance) -> None:
        text = (utterance.text or "").strip()

        if not text:
            self._send("Please type a command. Use /help.", [])
            return

        if text.startswith("/"):
            response, acts, should_quit = self._handle_slash_command(text)
            if should_quit:
                self.goodbye()
                return
            self._send(response, acts)
            return

        # Optional natural-language shortcuts (kept minimal on purpose)
        analysis = llm_client.analyze_user_text(text, use_llm=self._use_llm)
        intent = (analysis.get("intent") or {}).get("intent", "unknown")
        entities = analysis.get("entities") or {}

        response, acts = self._handle_natural_language(text, intent, entities)
        self._send(response, acts)

    # ----------------------------
    # Core playlist operations (R2)
    # ----------------------------

    def add_song(self, artist: str, title: str) -> tuple[str, list[DialogueAct]]:
        artist = (artist or "").strip()
        title = (title or "").strip()

        if not title:
            return "Please provide a song title.", []

        # Exact artist + title
        if artist:
            track = check_exist.song_exists(artist, title)
            if not track:
                return f"'{title}' by {artist} was not found in the database.", []

            song = self._track_doc_to_song(track)
            playlist = self._playlists[self._current_playlist]
            if song in playlist:
                return f"'{song['title']}' by {song['artist']}' is already in '{self._current_playlist}'.", []

            playlist.append(song)
            try:
                memory_db.log_action(
                    self._user_id,
                    "add",
                    song_title=song["title"],
                    artist_name=song["artist"],
                    meta={"playlist": self._current_playlist},
                )
            except Exception:
                pass
            return (
                f"Added '{song['title']}' by {song['artist']} to '{self._current_playlist}'.",
                [
                    DialogueAct(
                        intent=_INTENT_ADD,
                        annotations=[
                            SlotValueAnnotation("playlist", self._current_playlist),
                            SlotValueAnnotation("artist", song["artist"]),
                            SlotValueAnnotation("title", song["title"]),
                        ],
                    )
                ],
            )

        # Title-only: offer choices
        matches = check_exist.find_by_title(title, limit=1000)
        if not matches:
            self._pending_choices = None
            return f"No matches found for '{title}'.", []

        playlist = self._playlists[self._current_playlist]
        candidates: list[dict[str, Any]] = []
        for doc in matches:
            doc["_playlist_count"] = check_exist.get_track_playlist_count(doc.get("_id") or doc.get("track_uri"))
            doc["_sim"] = self._similarity(doc, playlist)
            candidates.append(self._track_doc_to_song(doc))

        # Sort by popularity first, then similarity to current playlist
        matches.sort(key=lambda d: (d.get("_playlist_count", 0), d.get("_sim", 0.0)), reverse=True)
        candidates = [self._track_doc_to_song(d) for d in matches]

        self._pending_choices = candidates
        shown = candidates[:10]

        html = f"Found {len(candidates)} match(es) for '{title}':\n<ol>\n"
        for c in shown:
            html += f"<li>{c['title']} by {c['artist']}</li>\n"
        html += "</ol>\nType <code>/choose N</code> to add one (e.g. <code>/choose 1</code>)."
        return html, []

    # ----------------------------
    # R4: Recommendations
    # ----------------------------

    def recommend(self, k: int = 5) -> tuple[str, list[DialogueAct]]:
        playlist = self._playlists[self._current_playlist]
        if not playlist:
            return "Your playlist is empty. Add some tracks first.", []

        seed = [str(s.get("track_uri") or "") for s in playlist if s.get("track_uri")]
        recs = recommend_db.recommend_by_cooccurrence(seed, limit=int(k))
        if not recs:
            return "I could not find recommendations for this playlist.", []

        out: list[dict[str, Any]] = []
        html = "<strong>Recommendations</strong><br><ol>\n"
        for r in recs:
            song = {
                "artist": r.get("artist_name", "Unknown"),
                "title": r.get("track_name", "Unknown"),
                "album": r.get("album_name", ""),
                "duration_ms": int(r.get("duration_ms", 0) or 0),
                "track_uri": r.get("track_uri", ""),
                "why": f"Appears with your tracks in {int(r.get('score', 0))} playlist(s).",
            }
            out.append(song)
            html += f"<li>{song['title']} by {song['artist']}<br><small>{song['why']}</small></li>\n"
        html += "</ol>\nReply with <code>/add_reco 1 3</code> to add selected (or <code>/add_reco all</code>)."

        self._pending_recommendations = out
        try:
            memory_db.log_action(
                self._user_id,
                "recommend",
                meta={"playlist": self._current_playlist, "count": len(out)},
            )
        except Exception:
            pass
        return html, []

    def add_recommendations(self, selection_text: str) -> tuple[str, list[DialogueAct]]:
        if not self._pending_recommendations:
            return "No pending recommendations. Use /recommend first.", []
        recs = self._pending_recommendations
        indices = parse_reco_selection(selection_text, max_n=len(recs))
        if not indices:
            return "Select recommendations with /add_reco 1 2 (or /add_reco all).", []

        added = 0
        for i in indices:
            song = recs[i - 1]
            msg, _ = self.add_song(song["artist"], song["title"])
            if msg.lower().startswith("added"):
                added += 1
        self._pending_recommendations = None
        try:
            memory_db.log_action(
                self._user_id,
                "select_reco",
                meta={"playlist": self._current_playlist, "added": added},
            )
        except Exception:
            pass
        return f"Added {added} recommended track(s) to '{self._current_playlist}'.", []

    def generate_playlist_from_description(self, description: str) -> tuple[str, list[DialogueAct]]:
        desc = (description or "").strip()
        if not desc:
            return "Use /generate_playlist <description>", []

        # Match playlist names in the dataset using keywords from description
        keywords = [w for w in normalize_text(desc).split() if len(w) >= 3][:8]
        pl = recommend_db.find_playlists_by_name_keywords(keywords, limit=30)
        if not pl:
            return "I could not find similar playlists by name. Try different keywords.", []

        # Intelligent length: average num_tracks (fallback 15), clipped
        lengths = [int(p.get("num_tracks") or 0) for p in pl if p.get("num_tracks")]
        avg = int(sum(lengths) / len(lengths)) if lengths else 15
        target_len = max(10, min(30, avg))

        ids = [int(p["_id"]) for p in pl if "_id" in p][:20]
        tracks = recommend_db.sample_tracks_from_playlists(ids, limit=target_len)
        if not tracks:
            return "Could not sample tracks for that description.", []

        # Auto-name (no extra LLM call)
        name = self._auto_playlist_name(desc, tracks)
        self._playlists[name] = []
        self._current_playlist = name

        for t in tracks:
            self._playlists[name].append(
                {
                    "artist": t.get("artist_name", "Unknown"),
                    "title": t.get("track_name", "Unknown"),
                    "album": t.get("album_name", ""),
                    "duration_ms": int(t.get("duration_ms", 0) or 0),
                    "track_uri": t.get("track_uri", ""),
                }
            )

        msg, acts = self.view_playlist(name)
        return f"Created playlist '{name}' from: {desc}<br><br>{msg}", acts

    def _auto_playlist_name(self, desc: str, tracks: list[dict[str, Any]]) -> str:
        words = [w for w in normalize_text(desc).split() if w]
        if words:
            base = " ".join(words[:3]).title()
        else:
            base = "New Playlist"
        # avoid collisions
        name = base
        n = 2
        while name in self._playlists:
            name = f"{base} {n}"
            n += 1
        return name

    # ----------------------------
    # R7.1: Lyrics search
    # ----------------------------

    def lyrics_search(self, query: str) -> tuple[str, list[DialogueAct]]:
        q = (query or "").strip()
        if not q:
            return "Use /lyrics_search <some lyrics>", []

        # Ensure we have enough docs (simulate if store is empty)
        if len(self._lyrics_index.docs) < 100:
            self._populate_synthetic_lyrics(300)

        hits = self._lyrics_index.search(q, k=10)
        if not hits:
            return "No lyric matches found.", []

        html = "<strong>Lyric matches</strong><br><ol>\n"
        for h in hits:
            html += f"<li>{h['title']} by {h['artist']} <small>(score {h['score']})</small></li>\n"
        html += "</ol>"
        return html, []

    def _populate_synthetic_lyrics(self, n: int) -> None:
        # Add synthetic lyrics for tracks from current playlist and random title lookups
        docs: list[LyricsDoc] = []
        for pl in self._playlists.values():
            for s in pl:
                if len(docs) >= n:
                    break
                docs.append(
                    LyricsDoc(
                        track_uri=str(s.get("track_uri") or ""),
                        artist=str(s.get("artist") or ""),
                        title=str(s.get("title") or ""),
                        lyrics=synthetic_lyrics(str(s.get("artist") or ""), str(s.get("title") or "")),
                    )
                )
        self._lyrics_index.add_docs(docs)

    # ----------------------------
    # R7.2: Song insight (lyrics-based)
    # ----------------------------

    def song_insight(self, artist: str, title: str, personalized: bool = False) -> tuple[str, list[DialogueAct]]:
        # Find lyrics doc if present; otherwise synthesize
        key = f"{artist}:{title}".lower()
        lyrics = None
        for d in self._lyrics_index.docs:
            if f"{d.artist}:{d.title}".lower() == key:
                lyrics = d.lyrics
                break
        if lyrics is None:
            lyrics = synthetic_lyrics(artist, title)

        mood = self._simple_lyrics_mood(lyrics)
        msg = f"Insight: This song feels {mood}."

        if personalized:
            pref = self._infer_user_preference()
            if pref:
                msg = f"{msg} Based on your recent playlists, you often like {pref} tracks, so this may fit."
        return msg, []

    def _simple_lyrics_mood(self, lyrics: str) -> str:
        t = normalize_text(lyrics)
        if any(w in t for w in ["cry", "tears", "alone", "goodbye", "sad"]):
            return "emotional / sad"
        if any(w in t for w in ["love", "heart", "kiss"]):
            return "romantic"
        if any(w in t for w in ["dance", "party", "fire", "wild"]):
            return "energetic"
        if any(w in t for w in ["calm", "peace", "sleep", "dream"]):
            return "relaxing"
        return "neutral"

    def _infer_user_preference(self) -> str:
        # Simple: infer from current playlist titles
        pl = self._playlists.get(self._current_playlist, [])
        if any("love" in normalize_text(s.get("title", "")) for s in pl):
            return "romantic"
        if any("sad" in normalize_text(s.get("title", "")) for s in pl):
            return "emotional"
        if any("dance" in normalize_text(s.get("title", "")) for s in pl):
            return "energetic"
        return ""

    # ----------------------------
    # R7.3: Artist news scraping
    # ----------------------------

    def artist_news(self, artist: str) -> tuple[str, list[DialogueAct]]:
        a = (artist or "").strip()
        if not a:
            return "Use /artist_news Artist Name", []

        cache_path = os.path.join("data", "news_cache.json")
        items = load_cache(cache_path, max_age_seconds=3600)
        if not items:
            try:
                items = fetch_billboard_music_news(limit=50)
                save_cache(cache_path, items)
            except Exception:
                items = []

        hits = filter_news_for_artist(items, a, limit=5)
        if not hits:
            return f"No recent news found for {a}.", []

        html = f"<strong>News for {a}</strong><br><ul>\n"
        for it in hits:
            html += f"<li><a href='{it.url}' target='_blank' rel='noreferrer'>{it.title}</a></li>\n"
        html += "</ul>"
        return html, []

    def choose_song(self, number: int) -> tuple[str, list[DialogueAct]]:
        if not self._pending_choices:
            return "No pending choices. Try /add <title> first.", []

        idx = number - 1
        if idx < 0 or idx >= len(self._pending_choices):
            return f"Invalid choice. Pick 1 to {len(self._pending_choices)}.", []

        choice = self._pending_choices[idx]
        self._pending_choices = None

        playlist = self._playlists[self._current_playlist]
        if choice in playlist:
            return f"'{choice['title']}' by {choice['artist']}' is already in '{self._current_playlist}'.", []

        playlist.append(choice)
        try:
            memory_db.log_action(
                self._user_id,
                "add",
                song_title=choice["title"],
                artist_name=choice["artist"],
                meta={"playlist": self._current_playlist, "via": "choose"},
            )
        except Exception:
            pass
        return (
            f"Added '{choice['title']}' by {choice['artist']} to '{self._current_playlist}'.",
            [
                DialogueAct(
                    intent=_INTENT_ADD,
                    annotations=[
                        SlotValueAnnotation("playlist", self._current_playlist),
                        SlotValueAnnotation("artist", choice["artist"]),
                        SlotValueAnnotation("title", choice["title"]),
                    ],
                )
            ],
        )

    def remove_song(self, artist: str, title: str) -> tuple[str, list[DialogueAct]]:
        artist = (artist or "").strip()
        title = (title or "").strip()
        if not artist or not title:
            return "Use /remove Artist : Title", []

        playlist = self._playlists[self._current_playlist]
        for song in list(playlist):
            if song["artist"].lower() == artist.lower() and song["title"].lower() == title.lower():
                playlist.remove(song)
                try:
                    memory_db.log_action(
                        self._user_id,
                        "remove",
                        song_title=song["title"],
                        artist_name=song["artist"],
                        meta={"playlist": self._current_playlist},
                    )
                except Exception:
                    pass
                return (
                    f"Removed '{song['title']}' by {song['artist']} from '{self._current_playlist}'.",
                    [
                        DialogueAct(
                            intent=_INTENT_REMOVE,
                            annotations=[
                                SlotValueAnnotation("playlist", self._current_playlist),
                                SlotValueAnnotation("artist", song["artist"]),
                                SlotValueAnnotation("title", song["title"]),
                            ],
                        )
                    ],
                )
        return f"'{title}' by {artist} is not in '{self._current_playlist}'.", []

    def view_playlist(self, name: str | None = None) -> tuple[str, list[DialogueAct]]:
        pl_name = name or self._current_playlist
        if pl_name not in self._playlists:
            return f"Playlist '{pl_name}' does not exist.", []

        playlist = self._playlists[pl_name]
        if not playlist:
            return f"Playlist '{pl_name}' is empty.", [
                DialogueAct(intent=_INTENT_VIEW, annotations=[SlotValueAnnotation("playlist", pl_name)])
            ]

        items = [f"'{s['title']}' by {s['artist']}" for s in playlist]
        html = "<ol>\n" + "\n".join([f"<li>{i}</li>" for i in items]) + "\n</ol>"
        acts = [
            DialogueAct(
                intent=_INTENT_VIEW,
                annotations=[SlotValueAnnotation("playlist", pl_name)]
                + [SlotValueAnnotation("track", f"{s['artist']}:{s['title']}") for s in playlist],
            )
        ]
        return f"Playlist '{pl_name}':\n{html}", acts

    def clear_playlist(self) -> tuple[str, list[DialogueAct]]:
        self._playlists[self._current_playlist].clear()
        return (
            f"Cleared playlist '{self._current_playlist}'.",
            [DialogueAct(intent=_INTENT_CLEAR, annotations=[SlotValueAnnotation("playlist", self._current_playlist)])],
        )

    # ----------------------------
    # Multiple playlists (R2.5)
    # ----------------------------

    def create_playlist(self, name: str) -> tuple[str, list[DialogueAct]]:
        name = (name or "").strip()
        if not name:
            return "Please provide a playlist name.", []
        if name in self._playlists:
            return f"Playlist '{name}' already exists.", []
        self._playlists[name] = []
        self._current_playlist = name
        return (
            f"Created and switched to '{name}'.",
            [DialogueAct(intent=_INTENT_CREATE_PLAYLIST, annotations=[SlotValueAnnotation("playlist", name)])],
        )

    def switch_playlist(self, name: str) -> tuple[str, list[DialogueAct]]:
        name = (name or "").strip()
        if name not in self._playlists:
            return f"Playlist '{name}' does not exist.", []
        self._current_playlist = name
        return (
            f"Switched to '{name}'.",
            [DialogueAct(intent=_INTENT_SWITCH_PLAYLIST, annotations=[SlotValueAnnotation("playlist", name)])],
        )

    def delete_playlist(self, name: str) -> tuple[str, list[DialogueAct]]:
        name = (name or "").strip()
        if name == "default":
            return "Cannot delete the default playlist.", []
        if name not in self._playlists:
            return f"Playlist '{name}' does not exist.", []
        del self._playlists[name]
        if self._current_playlist == name:
            self._current_playlist = "default"
        return (
            f"Deleted playlist '{name}'.",
            [DialogueAct(intent=_INTENT_DELETE_PLAYLIST, annotations=[SlotValueAnnotation("playlist", name)])],
        )

    def list_playlists(self) -> tuple[str, list[DialogueAct]]:
        names = sorted(self._playlists.keys())
        html = "<ul>\n" + "\n".join([f"<li>{n}</li>" for n in names]) + "\n</ul>"
        return (
            f"Playlists (current: '{self._current_playlist}'):\n{html}",
            [DialogueAct(intent=_INTENT_LIST_PLAYLISTS, annotations=[SlotValueAnnotation("playlist", n) for n in names])],
        )

    # ----------------------------
    # QA / stats (R3.3 + R3.5)
    # ----------------------------

    def query_track_album(self, artist: str, title: str) -> tuple[str, list[DialogueAct]]:
        track = check_exist.song_exists(artist, title)
        if not track:
            return f"Track '{title}' by {artist} not found.", []
        album = track.get("album_name", "Unknown")
        return (
            f"'{title}' by {artist} is from the album '{album}'.",
            [
                DialogueAct(
                    intent=_INTENT_QUERY_TRACK,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("title", title),
                        SlotValueAnnotation("album", album),
                        SlotValueAnnotation("query_type", "album"),
                    ],
                )
            ],
        )

    def query_track_playlists(self, artist: str, title: str) -> tuple[str, list[DialogueAct]]:
        track = check_exist.song_exists(artist, title)
        if not track:
            return f"Track '{title}' by {artist} not found.", []
        track_uri = track.get("_id") or track.get("track_uri")
        count = check_exist.get_track_playlist_count(track_uri)
        return (
            f"'{title}' by {artist} appears in {count} playlists.",
            [
                DialogueAct(
                    intent=_INTENT_QUERY_TRACK,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("title", title),
                        SlotValueAnnotation("playlist_count", str(count)),
                        SlotValueAnnotation("query_type", "playlists"),
                    ],
                )
            ],
        )

    def query_track_artist(self, title: str, limit: int = 20) -> tuple[str, list[DialogueAct]]:
        tracks = check_exist.who_sings(title, limit=limit)
        if not tracks:
            return f"Track '{title}' not found.", []
        items = [
            f"{t.get('track_name', title)} – {t.get('artist_name', 'Unknown')}" for t in tracks
        ]
        html = "<ul>\n" + "\n".join([f"<li>{i}</li>" for i in items]) + "\n</ul>"
        return html, [
            DialogueAct(
                intent=_INTENT_QUERY_TRACK,
                annotations=[
                    SlotValueAnnotation("title", title),
                    SlotValueAnnotation("query_type", "artist"),
                ],
            )
        ]

    def query_track_duration(self, artist: str, title: str) -> tuple[str, list[DialogueAct]]:
        track = check_exist.song_exists(artist, title)
        if not track:
            return f"Track '{title}' by {artist} not found.", []
        duration_ms = int(track.get("duration_ms", 0))
        minutes = duration_ms // 60000
        seconds = (duration_ms % 60000) // 1000
        return (
            f"'{title}' by {artist} is {minutes}:{seconds:02d} long.",
            [
                DialogueAct(
                    intent=_INTENT_QUERY_TRACK,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("title", title),
                        SlotValueAnnotation("duration", f"{minutes}:{seconds:02d}"),
                        SlotValueAnnotation("query_type", "duration"),
                    ],
                )
            ],
        )

    def query_artist_albums(self, artist: str) -> tuple[str, list[DialogueAct]]:
        albums = check_exist.get_artist_albums(artist)
        if not albums:
            return f"No albums found for {artist}.", []
        show = albums[:20]
        html = "<ol>\n" + "\n".join([f"<li>{a}</li>" for a in show]) + "\n</ol>"
        more = f"\n(Showing {len(show)} of {len(albums)} albums)" if len(albums) > 20 else ""
        return (
            f"{artist} has {len(albums)} album(s):\n{html}{more}",
            [
                DialogueAct(
                    intent=_INTENT_QUERY_ARTIST,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("album_count", str(len(albums))),
                        SlotValueAnnotation("query_type", "albums"),
                    ],
                )
            ],
        )

    def query_artist_track_count(self, artist: str) -> tuple[str, list[DialogueAct]]:
        count = check_exist.get_artist_track_count(artist)
        if count == 0:
            return f"No tracks found for {artist}.", []
        return (
            f"{artist} has {count} tracks in the database.",
            [
                DialogueAct(
                    intent=_INTENT_QUERY_ARTIST,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("track_count", str(count)),
                        SlotValueAnnotation("query_type", "track_count"),
                    ],
                )
            ],
        )

    def query_artist_in_playlist(self, artist: str) -> tuple[str, list[DialogueAct]]:
        playlist = self._playlists[self._current_playlist]
        songs = [s for s in playlist if s["artist"].lower() == artist.lower()]
        if not songs:
            return f"No {artist} tracks in '{self._current_playlist}'.", []
        html = "<ul>\n" + "\n".join([f"<li>{s['title']}</li>" for s in songs]) + "\n</ul>"
        return (
            f"{artist} has {len(songs)} track(s) in '{self._current_playlist}':\n{html}",
            [
                DialogueAct(
                    intent=_INTENT_QUERY_ARTIST,
                    annotations=[
                        SlotValueAnnotation("artist", artist),
                        SlotValueAnnotation("track_count", str(len(songs))),
                        SlotValueAnnotation("playlist", self._current_playlist),
                        SlotValueAnnotation("query_type", "in_playlist"),
                    ],
                )
            ],
        )

    def most_freq_artist_in_album(self, album_name: str) -> tuple[str, list[DialogueAct]]:
        result = check_exist.most_frequent_artist_in_album(album_name)
        if not result:
            return f"Could not find a compilation album matching '{album_name}'.", []
        artist = result[0].get("_id", "Unknown")
        count = result[0].get("count", 0)
        return (
            f"The most frequent artist in compilation albums is {artist} ({count} tracks).",
            [DialogueAct(intent=_INTENT_ALBUM_QUERY, annotations=[SlotValueAnnotation("album", album_name)])],
        )

    def playlist_stats(self) -> tuple[str, list[DialogueAct]]:
        playlist = self._playlists[self._current_playlist]
        if not playlist:
            return f"Playlist '{self._current_playlist}' is empty.", []

        total_tracks = len(playlist)
        total_duration_ms = sum(int(s.get("duration_ms", 0)) for s in playlist)
        total_seconds = total_duration_ms // 1000
        minutes = total_seconds // 60
        seconds = total_seconds % 60

        artists: dict[str, int] = {}
        for s in playlist:
            artists[s["artist"]] = artists.get(s["artist"], 0) + 1
        top_artist = max(artists, key=artists.get) if artists else "N/A"

        html = (
            f"<strong>Playlist stats: '{self._current_playlist}'</strong><br>"
            f"Total tracks: {total_tracks}<br>"
            f"Total duration: {minutes}m {seconds}s<br>"
            f"Unique artists: {len(artists)}<br>"
            f"Top artist: {top_artist}<br>"
        )
        return (
            html,
            [
                DialogueAct(
                    intent=_INTENT_PLAYLIST_STATS,
                    annotations=[
                        SlotValueAnnotation("playlist", self._current_playlist),
                        SlotValueAnnotation("total_tracks", str(total_tracks)),
                        SlotValueAnnotation("top_artist", top_artist),
                    ],
                )
            ],
        )

    # ----------------------------
    # Command routing
    # ----------------------------

    def _handle_slash_command(self, cmd: str) -> tuple[str, list[DialogueAct], bool]:
        parts = cmd.split(maxsplit=1)
        keyword = parts[0]
        arg_text = parts[1].strip() if len(parts) > 1 else ""

        if keyword == "/quit":
            return "", [], True

        if keyword == "/help":
            return self._help(), [DialogueAct(intent=_INTENT_HELP)], False

        if keyword == "/info":
            return self._info(), [DialogueAct(intent=_INTENT_INFO)], False

        if keyword == "/options":
            options = ["/help", "/add Artist : Title", "/add Title", "/view_playlist", "/stats"]
            return (
                "Options:\n<ol>\n" + "\n".join([f"<li>{o}</li>" for o in options]) + "\n</ol>",
                [DialogueAct(intent=_INTENT_OPTIONS)],
                False,
            )

        if keyword == "/add":
            artist, title = self._parse_artist_title(arg_text)
            if not title and arg_text:
                return self.add_song("", arg_text)
            return self.add_song(artist, title)

        if keyword == "/choose":
            if not arg_text.isdigit():
                return "Use /choose N (for example /choose 1).", [], False
            return (*self.choose_song(int(arg_text)), False)

        if keyword == "/remove":
            artist, title = self._parse_artist_title(arg_text)
            return (*self.remove_song(artist, title), False)

        if keyword == "/view_playlist":
            name = arg_text if arg_text else None
            return (*self.view_playlist(name), False)

        if keyword == "/clear_playlist":
            return (*self.clear_playlist(), False)

        if keyword == "/create_playlist":
            response, acts = self.create_playlist(arg_text)
            list_msg, _ = self.list_playlists()
            return response + "\n" + list_msg, acts, False

        if keyword == "/switch_playlist":
            return (*self.switch_playlist(arg_text), False)

        if keyword == "/delete_playlist":
            return (*self.delete_playlist(arg_text), False)

        if keyword == "/list_playlists":
            return (*self.list_playlists(), False)

        if keyword == "/stats":
            return (*self.playlist_stats(), False)

        # R4
        if keyword == "/recommend":
            return (*self.recommend(k=5), False)

        if keyword == "/add_reco":
            return (*self.add_recommendations(arg_text), False)

        if keyword == "/generate_playlist":
            return (*self.generate_playlist_from_description(arg_text), False)

        # R7
        if keyword == "/lyrics_search":
            return (*self.lyrics_search(arg_text), False)

        if keyword == "/song_insight":
            artist, title = self._parse_artist_title(arg_text)
            return (*self.song_insight(artist, title, personalized=False), False)

        if keyword == "/song_insight_personal":
            artist, title = self._parse_artist_title(arg_text)
            return (*self.song_insight(artist, title, personalized=True), False)

        if keyword == "/artist_news":
            return (*self.artist_news(arg_text), False)

        if keyword == "/memory":
            return (*self.memory_query(arg_text), False)

        if keyword == "/album_top_artist":
            if not arg_text:
                return "Use /album_top_artist Album Name", [], False
            return (*self.most_freq_artist_in_album(arg_text), False)

        if keyword == "/query_track_album":
            artist, title = self._parse_artist_title(arg_text)
            return (*self.query_track_album(artist, title), False)

        if keyword == "/query_track_playlists":
            artist, title = self._parse_artist_title(arg_text)
            return (*self.query_track_playlists(artist, title), False)

        if keyword == "/query_track_artist":
            title, limit = self._parse_title_and_limit(arg_text, default_limit=20)
            return (*self.query_track_artist(title, limit), False)

        if keyword == "/query_track_duration":
            artist, title = self._parse_artist_title(arg_text)
            return (*self.query_track_duration(artist, title), False)

        if keyword == "/query_artist_albums":
            return (*self.query_artist_albums(arg_text), False)

        if keyword == "/query_artist_count":
            return (*self.query_artist_track_count(arg_text), False)

        if keyword == "/query_artist_in_playlist":
            return (*self.query_artist_in_playlist(arg_text), False)

        return "Unknown command. Use /help.", [], False

    def memory_query(self, query: str) -> tuple[str, list[DialogueAct]]:
        q = (query or "").strip()
        try:
            if not q:
                rows = memory_db.recent_actions(self._user_id, limit=10)
                if not rows:
                    return "No memory yet.", []
                html = "<strong>Recent actions</strong><br><ul>\n"
                for r in rows:
                    html += f"<li>{r.get('action')} {r.get('song_title','')} {r.get('artist_name','')}</li>\n"
                html += "</ul>"
                return html, []

            title, artist = parse_title_by_artist(q)
            rows = memory_db.search_actions(
                self._user_id,
                song_title=title or q,
                artist_name=artist or q,
                limit=10,
            )
            if not rows:
                return "No matching past actions found.", []

            html = "<strong>Memory matches</strong><br><ul>\n"
            for r in rows:
                html += f"<li>{r.get('action')} {r.get('song_title','')} by {r.get('artist_name','')}</li>\n"
            html += "</ul>"
            return html, []
        except Exception:
            return "Memory is unavailable (MongoDB not running).", []

    def _handle_natural_language(
        self, text: str, intent: str, entities: dict
    ) -> tuple[str, list[DialogueAct]]:
        # R5: Natural-language playlist manipulation (fast heuristics + fuzzy DB match)
        if intent == "add":
            title, artist = parse_title_by_artist(text)
            if not title:
                title = (entities.get("song_title") or "").strip()
                artist = (entities.get("artist_name") or "").strip()

            if not title:
                return "Tell me the song title, for example: add Creep by Radiohead.", []

            # Fuzzy match if no exact hit
            if artist:
                track = check_exist.song_exists(artist, title)
                if not track:
                    tracks = fuzzy_search.search_tracks_fuzzy(title, artist=artist, limit=5)
                    if tracks:
                        self._pending_choices = [self._track_doc_to_song(d) for d in tracks]
                        return (
                            "I found multiple matches. Reply with /choose N:\n<ol>\n"
                            + "\n".join([f"<li>{d['track_name']} by {d['artist_name']}</li>" for d in tracks])
                            + "\n</ol>",
                            [],
                        )
                return self.add_song(artist, title)

            # Title only: reuse command disambiguation flow
            return self.add_song("", title)

        if intent == "remove":
            title, artist = parse_title_by_artist(text)
            if not title or not artist:
                return "Remove needs both title and artist, like: remove Creep by Radiohead.", []
            return self.remove_song(artist, title)

        if intent == "play":
            artist = (entities.get("artist_name") or "").strip()
            title = (entities.get("song_title") or "").strip()
            if not title:
                return "Use /query_track_artist Title or /add Title", []
            if artist:
                track = check_exist.song_exists(artist, title)
            else:
                matches = check_exist.find_by_title(title, limit=1)
                track = matches[0] if matches else None
            if not track:
                return f"I could not find '{title}' in the database.", []
            self._current_track = {
                "song_title": track.get("track_name", title),
                "artist_name": track.get("artist_name", artist),
                "track_id": str(track.get("_id") or track.get("track_uri") or ""),
            }
            return (
                f"Playing '{self._current_track['song_title']}' by {self._current_track['artist_name']}.",
                [
                    DialogueAct(
                        intent=_INTENT_PLAY,
                        annotations=[
                            SlotValueAnnotation("artist", self._current_track["artist_name"]),
                            SlotValueAnnotation("title", self._current_track["song_title"]),
                        ],
                    )
                ],
            )

        # R5.2: Natural language selection of recommendations
        if self._pending_recommendations and any(w in text.lower() for w in ["add", "take", "select", "first", "all"]):
            return self.add_recommendations(text)

        # R5.4: Natural language QA (heuristics)
        t = text.lower()
        m = re.search(r"what album is (.+?) by (.+?) from", t)
        if m:
            title = m.group(1).strip()
            artist = m.group(2).strip()
            return self.query_track_album(artist, title)
        m = re.search(r"how popular is (.+?) by (.+)", t)
        if m:
            title = m.group(1).strip()
            artist = m.group(2).strip()
            return self.query_track_playlists(artist, title)
        m = re.search(r"who sings (.+)", t)
        if m:
            title = m.group(1).strip()
            return self.query_track_artist(title, limit=10)
        m = re.search(r"how long is (.+?) by (.+)", t)
        if m:
            title = m.group(1).strip()
            artist = m.group(2).strip()
            return self.query_track_duration(artist, title)

        # R5.5: recommend command in natural language
        if "recommend" in t:
            return self.recommend(k=5)

        return "Use /help to see available commands.", []

    # ----------------------------
    # Helpers
    # ----------------------------

    def _send(self, text: str, acts: list[DialogueAct]) -> None:
        self._dialogue_connector.register_agent_utterance(
            AnnotatedUtterance(
                text,
                participant=DialogueParticipant.AGENT,
                dialogue_acts=acts,
            )
        )

    def _parse_artist_title(self, text: str) -> tuple[str, str]:
        # expected: Artist : Title
        m = re.match(r"^\s*([^:]+)\s*:\s*(.+)\s*$", text or "")
        if not m:
            return "", ""
        return m.group(1).strip(), m.group(2).strip()

    def _parse_title_and_limit(self, text: str, default_limit: int = 20) -> tuple[str, int]:
        text = (text or "").strip()
        if not text:
            return "", default_limit
        parts = text.split()
        if len(parts) > 1 and parts[-1].isdigit():
            return " ".join(parts[:-1]).strip(), int(parts[-1])
        return text, default_limit

    def _track_doc_to_song(self, doc: dict[str, Any]) -> dict[str, Any]:
        return {
            "artist": doc.get("artist_name", "Unknown"),
            "title": doc.get("track_name", "Unknown"),
            "album": doc.get("album_name", ""),
            "duration_ms": int(doc.get("duration_ms", 0) or 0),
            "track_uri": doc.get("_id") or doc.get("track_uri", ""),
        }

    def _similarity(self, track_doc: dict[str, Any], playlist: list[dict[str, Any]]) -> float:
        if not playlist:
            return 0.0

        playlist_artists = {t.get("artist") for t in playlist}
        playlist_albums = {t.get("album") for t in playlist}
        playlist_durations = [int(t.get("duration_ms", 0)) for t in playlist if t.get("duration_ms")]

        score = 0.0
        if track_doc.get("artist_name") in playlist_artists:
            score += 0.6
        if track_doc.get("album_name") in playlist_albums:
            score += 0.25
        if playlist_durations:
            avg = sum(playlist_durations) / len(playlist_durations)
            dur = float(track_doc.get("duration_ms", 0) or 0)
            if avg > 0:
                diff = abs(dur - avg) / avg
                if diff < 0.15:
                    score += 0.15
        return score

    def _help(self) -> str:
        return """Commands:<br><br>
<strong>Playlists</strong><br>
• Add: <code>/add Artist : Title</code><br>
• Add (title only): <code>/add Title</code> then <code>/choose N</code><br>
• Remove: <code>/remove Artist : Title</code><br>
• View: <code>/view_playlist</code> or <code>/view_playlist Name</code><br>
• Clear: <code>/clear_playlist</code><br>
• Create: <code>/create_playlist Name</code><br>
• Switch: <code>/switch_playlist Name</code><br>
• Delete: <code>/delete_playlist Name</code><br>
• List: <code>/list_playlists</code><br><br>
<strong>Questions (DB-backed)</strong><br>
• Track album: <code>/query_track_album Artist : Title</code><br>
• Track popularity: <code>/query_track_playlists Artist : Title</code><br>
• Who sings: <code>/query_track_artist Title [limit]</code><br>
• Track duration: <code>/query_track_duration Artist : Title</code><br>
• Artist albums: <code>/query_artist_albums Artist</code><br>
• Artist track count: <code>/query_artist_count Artist</code><br>
• Artist in playlist: <code>/query_artist_in_playlist Artist</code><br><br>
<strong>Stats</strong><br>
• Playlist stats: <code>/stats</code><br>
• Compilation query: <code>/album_top_artist Album Name</code><br>
<br><strong>Recommendations (R4)</strong><br>
• Recommend: <code>/recommend</code><br>
• Add recommended: <code>/add_reco 1 3</code> or <code>/add_reco all</code><br>
• Generate playlist: <code>/generate_playlist sad love songs</code><br>
<br><strong>Extras (R7)</strong><br>
• Lyrics search: <code>/lyrics_search partial lyrics</code><br>
• Song insight: <code>/song_insight Artist : Title</code><br>
• Personalized insight: <code>/song_insight_personal Artist : Title</code><br>
• Artist news: <code>/artist_news Artist</code><br>
• Memory: <code>/memory</code> or <code>/memory query</code><br>
"""

    def _info(self) -> str:
        return """<h3>About MusicCRS</h3>
<p>Command-based music assistant using the Spotify Million Playlist Dataset.</p>
<p>Use <code>/help</code> to see commands.</p>
"""


if __name__ == "__main__":
    platform = FlaskSocketPlatform(MusicCRS)

    try:
        from api_endpoints import register_api_routes

        register_api_routes(platform.app)
        print("MusicCRS API endpoints registered successfully")
    except Exception as e:
        print(f"Warning: Could not register API endpoints: {e}")

    # Newer Flask-SocketIO versions block Werkzeug by default.
    platform.socketio.run(
        platform.app,
        host="127.0.0.1",
        port=5000,
        allow_unsafe_werkzeug=True,
    )
