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


OLLAMA_HOST = "https://ollama.ux.uis.no"
OLLAMA_MODEL = "llama3.3:70b"
OLLAMA_API_KEY = "SET YOUR API KEY HERE"

_INTENT_OPTIONS = Intent("OPTIONS")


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

        self._playlist = []  # Stores the current playlist

    def welcome(self) -> None:
        """Sends the agent's welcome message."""
        utterance = AnnotatedUtterance(
            "Hello, I'm MusicCRS. What are you in the mood for?",
            participant=DialogueParticipant.AGENT,
        )
        self._dialogue_connector.register_agent_utterance(utterance)

    def goodbye(self) -> None:
        """Quits the conversation."""
        utterance = AnnotatedUtterance(
            "It was nice talking to you. Bye",
            dialogue_acts=[DialogueAct(intent=self.stop_intent)],
            participant=DialogueParticipant.AGENT,
        )
        self._dialogue_connector.register_agent_utterance(utterance)

    def receive_utterance(self, utterance: Utterance) -> None:
        """Gets called each time there is a new user utterance.

        For now the agent only understands specific command.

        Args:
            utterance: User utterance.
        """
        response = ""
        dialogue_acts = []
        if utterance.text.startswith("/info"):
            response = self._info()
        elif utterance.text.startswith("/ask_llm "):
            prompt = utterance.text[9:]
            response = self._ask_llm(prompt)
        elif utterance.text.startswith("/options"):
            options = [
                "Play some jazz music",
                "Recommend me some pop songs",
                "Create a workout playlist",
            ]
            response = self._options(options)
            dialogue_acts = [
                DialogueAct(
                    intent=_INTENT_OPTIONS,
                    annotations=[
                        SlotValueAnnotation("option", option) for option in options
                    ],
                )
            ]
        elif utterance.text.startswith("/add"):
            
            artist, title = self._extract_artist_title(utterance.text)
            track = check_exist.song_exists(artist, title)
            
            if track:
                self._playlist.append((artist, title))
                response = f"Added '{title}' by {artist} to your playlist."
            else:
                response = "Please provide the artist and title in the format: /add Artist : Title"
        elif utterance.text.startswith("/remove"):
            artist, title = self._extract_artist_title(utterance.text)
            track = (artist, title)
            
            if track in self._playlist:
                self._playlist.remove(track)
                response = f"Removed '{title}' by {artist} from your playlist."
            else:
                response = f"'{title}' by {artist} is not in your playlist."
        
        elif utterance.text.startswith("/view_playlist"):
            if self._playlist:
                playlist_str = "\n".join([f"{i+1}. '{title}' by {artist}" for i, (artist, title) in enumerate(self._playlist)])
                response = f"Your current playlist:\n{playlist_str}"
            else:
                response = "Your playlist is currently empty."
        elif utterance.text.startswith("/clear_playlist"):
            self._playlist.clear()
            response = "Cleared your playlist."
            
        elif utterance.text.startswith("/help"):
            response = self._help()
            
        elif utterance.text == "/quit":
            self.goodbye()
            return
        
        else:
            response = "I'm sorry, I don't understand that command."

        self._dialogue_connector.register_agent_utterance(
            AnnotatedUtterance(
                response,
                participant=DialogueParticipant.AGENT,
                dialogue_acts=dialogue_acts,
            )
        )

    # --- Response handlers ---

    def _info(self) -> str:
        """Gives information about the agent."""
        return "I am MusicCRS, a conversational recommender system for music."

    def _ask_llm(self, prompt: str) -> str:
        """Calls a large language model (LLM) with the given prompt.

        Args:
            prompt: Prompt to send to the LLM.

        Returns:
            Response from the LLM.
        """
        if not self._llm:
            return "The agent is not configured to use an LLM"

        llm_response = self._llm.generate(
            model=OLLAMA_MODEL,
            prompt=prompt,
            options={
                "stream": False,
                "temperature": 0.7,  # optional: controls randomness
                "max_tokens": 100,  # optional: limits the length of the response
            },
        )

        return f"LLM response: {llm_response['response']}"

    def _options(self, options: list[str]) -> str:
        """Presents options to the user."""
        return (
            "Here are some options:\n<ol>\n"
            + "\n".join([f"<li>{option}</li>" for option in options])
            + "</ol>\n"
        )
        
    def _extract_artist_title(self, command):
        """Extracts artist and title from a command string.

        Args:
            command: Command string containing artist and title.
        """
        pattern = r"^/(add|remove)\s+([^:]+)\s*:\s*(.+)$"

        match = re.match(pattern, command)
        if match:
            _, artist, title = match.groups()
            return artist.strip(), title.strip()
        else:
            return "", ""
        
    def _help(self):
        """Provides help information about available commands."""
        return (
            "Available commands:\n"
            "/info - Get information about the agent\n"
            "/ask_llm [prompt] - Ask a question to the LLM\n"
            "/options - Get a list of options\n"
            "/add Artist : Title - Add a song to your playlist\n"
            "/remove Artist : Title - Remove a song from your playlist\n"
            "/view_playlist - View your current playlist\n"
            "/clear_playlist - Clear your playlist\n"
            "/quit - Exit the conversation\n"
        )
        
        
if __name__ == "__main__":
    platform = FlaskSocketPlatform(MusicCRS)
    platform.start()
    platform.start()
    
