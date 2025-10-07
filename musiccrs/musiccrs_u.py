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

# --- Config ---
OLLAMA_HOST = "https://ollama.ux.uis.no"
OLLAMA_MODEL = "llama3.3:70b"
OLLAMA_API_KEY = "SET YOUR API KEY HERE"

# --- Intents ---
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

    # --- Playlist Logic (reusable by both chat and UI) ---

    def add_song(self, artist: str, title: str):
        if not artist or not title:
            return "Please provide the artist and title in the format: /add Artist : Title", []

        track = check_exist.song_exists(artist, title)
        if track:
            self._playlists[self._current_playlist].append((artist, title))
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
        track = (artist, title)
        if track in playlist:
            playlist.remove(track)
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
            playlist_items = [f"'{title}' by {artist}" for artist, title in playlist]
            playlist_str = "<ol>\n" + "\n".join([f"<li>{item}</li>" for item in playlist_items]) + "\n</ol>"
            return (
                f"Playlist '{self._current_playlist}':\n{playlist_str}",
                [
                    DialogueAct(
                        intent=_INTENT_VIEW,
                        annotations=[SlotValueAnnotation("playlist", self._current_playlist)]
                        + [SlotValueAnnotation("track", f"{artist}:{title}") for artist, title in playlist],
                    )
                ]
            )
        else:
            # Return an empty DialogueAct list even if no tracks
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
            playlist_items = [f"'{title}' by {artist}" for artist, title in playlist]
            playlist_str = "<ol>\n" + "\n".join([f"<li>{item}</li>" for item in playlist_items]) + "\n</ol>"
            return f"Playlist '{name}':\n{playlist_str}", [
                DialogueAct(
                    intent=_INTENT_VIEW_NAME,
                    annotations=[SlotValueAnnotation("playlist", name)]
                    + [SlotValueAnnotation("track", f"{artist}:{title}") for artist, title in playlist],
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

    # --- Dialogue Flow ---

    def welcome(self) -> None:
        utterance = AnnotatedUtterance(
            "Hello, I'm MusicCRS. What are you in the mood for?",
            participant=DialogueParticipant.AGENT,
        )
        self._dialogue_connector.register_agent_utterance(utterance)

    def goodbye(self) -> None:
        utterance = AnnotatedUtterance(
            "It was nice talking to you. Bye",
            dialogue_acts=[DialogueAct(intent=self.stop_intent)],
            participant=DialogueParticipant.AGENT,
        )
        self._dialogue_connector.register_agent_utterance(utterance)

    def receive_utterance(self, utterance: Utterance) -> None:
        response, dialogue_acts = "I'm sorry, I don't understand that command.", []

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
            # Immediately list playlists so the UI can update dropdown reliably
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
            # Allow /view_playlist [name] to preview without switching
            name = cmd[len("/view_playlist "):].strip()
            response, dialogue_acts = self.view_playlist_by_name(name)

        elif cmd.startswith("/help"):
            response = self._help()
            dialogue_acts = [DialogueAct(intent=_INTENT_HELP)]

        elif cmd == "/quit":
            self.goodbye()
            return

        # Send back to connector
        self._dialogue_connector.register_agent_utterance(
            AnnotatedUtterance(
                response,
                participant=DialogueParticipant.AGENT,
                dialogue_acts=dialogue_acts,
            )
        )

    # --- Helper Methods ---

    def _info(self) -> str:
        return "I am MusicCRS, a conversational recommender system for music."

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
        commands = [
            "/info - Get information about the agent",
            "/ask_llm [prompt] - Ask a question to the LLM",
            "/options - Get a list of options",
            "/add Artist : Title - Add a song to your playlist",
            "/remove Artist : Title - Remove a song from your playlist",
            "/view_playlist - View your current playlist",
            "/clear_playlist - Clear your current playlist",
            "/create_playlist [name] - Create a new playlist",
            "/switch_playlist [name] - Switch to an existing playlist",
            "/delete_playlist [name] - Delete an existing playlist",
            "/list_playlists - List available playlists",
            "/quit - Exit the conversation",
        ]
        return "Here are the available commands:\n<ol>\n" + "\n".join(
            [f"<li>{cmd}</li>" for cmd in commands]
        ) + "\n</ol>"



if __name__ == "__main__":
    platform = FlaskSocketPlatform(MusicCRS)
    platform.start()
    # platform.start()
