## MusicCRS – Conversational Music Recommender System

This repository contains a conversational music recommender system built with:
- **Backend**: Python + [DialogueKit](https://github.com/iai-group/DialogueKit)
- **Frontend**: React + [ChatWidget](https://github.com/iai-group/ChatWidget)
- **Database**: MongoDB populated from the Spotify Million Playlist Dataset (MPD)

### What it supports
- **R2**: web chat UI + playlist management + direct playlist panel + playlist cover
- **R3**: MPD-backed database + disambiguation + QA + playlist stats + preview playback
- **R4**: recommendations + selection + explanation + playlist generation from description
- **R5**: natural-language shortcuts + fuzzy matching + NL selection of recommendations
- **R6**: simulator client + local mock simulator (for validation)
- **R7**: lyrics search + insights + artist news scraping + Mongo conversational memory

![Example](musiccrs_example.png)

## Backend (Conversational Agent)

The agent lives in `musiccrs/musiccrs.py` and assumes **Python 3.11**.

Install dependencies by running:

```bash
pip install -r requirements.txt
```

Then, start the server by running:

```bash
python musiccrs/musiccrs.py
```

The server will be running on `http://127.0.0.1:5000`.

## MongoDB (required)

Start MongoDB via Docker:

```bash
docker compose up -d
```

### Import MPD into MongoDB

Use `database/set_up.py` to import MPD slices into MongoDB.
After import, you should have at least these collections:
- `tracks`
- `playlists`

## Build the lyrics store

This project uses a **simulated lyrics store** (100–1000 tracks) for lyrics search and song insights.

```bash
python scripts/build_lyrics_store.py
```

This writes `data/lyrics_store.json` (ignored by git).


## Frontend

The [frontend](frontend/) is based on [ChatWidget](https://github.com/iai-group/ChatWidget).

**You are allowed to make any changes and customizations to the frontend.**

Install Node if you don't have it from [here](https://nodejs.org/en/download/).

Then install all necessary packages:

```bash
frontend/$ npm install
```

This should generate `node_modules` folder.

To run the app in the development mode, use the following command:

```bash
npm start
```

Open `http://localhost:3000` to view it in the browser.

## Repository structure

- **`musiccrs/`**: backend agent + helper modules
  - **`musiccrs/musiccrs.py`**: main DialogueKit agent (commands, NL shortcuts, R2–R7 features)
  - **`musiccrs/api_endpoints.py`**: REST endpoints used by the UI (track preview/info, health)
  - **`musiccrs/spotify_service.py`**: Spotify preview lookup (optional; env vars)
  - **`musiccrs/llm_client.py`**: optional LLM analysis (one call per turn max)
  - **`musiccrs/lyrics_index.py`**: inverted index + ranking for lyrics search (R7.1)
  - **`musiccrs/news_scraper.py`**: news scraping + caching (R7.3)
  - **`musiccrs/text_utils.py`**: normalization + parsing utilities (R5)
- **`database/`**: Mongo access and queries
  - **`database/set_up.py`**: MPD import into MongoDB (`tracks`, `playlists`)
  - **`database/check_exist.py`**: DB queries used by the agent (tracks/playlists)
  - **`database/recommend_db.py`**: co-occurrence recommendations + playlist sampling (R4)
  - **`database/fuzzy_search.py`**: fuzzy search for noisy inputs (R5)
  - **`database/memory_db.py`**: Mongo memory logging + retrieval (R7.4)
- **`frontend/`**: React UI (ChatWidget-based) + playlist panel (R2.3)
- **`scripts/`**:
  - **`scripts/build_lyrics_store.py`**: generate `data/lyrics_store.json` (R7.1/R7.2)
- **`simulation/`**:
  - **`simulation/simulator_client.py`**: simulator client runner (R6)
  - **`simulation/mock_simulator_server.py`**: local mock simulator (for testing)
- **`docker-compose.yml`**: local MongoDB service
- **`requirements.txt`**: backend dependencies

## Environment variables (optional)

### UiS LLM (optional, default OFF)

The system enforces **one LLM call per turn**. By default LLM is disabled.

Windows (PowerShell):

```powershell
$env:USE_LLM="1"
$env:OLLAMA_API_KEY="YOUR_TOKEN"
$env:LLM_TIMEOUT_SECONDS="5"
```

### Spotify previews (optional)

If you want real Spotify preview URLs:

Windows (PowerShell):

```powershell
$env:SPOTIFY_CLIENT_ID="..."
$env:SPOTIFY_CLIENT_SECRET="..."
```

If Spotify is not configured, the backend uses demo audio fallback for previews.

## Main commands

### R2/R3
- `/help`
- `/add Artist : Title`
- `/add Title` → `/choose N`
- `/remove Artist : Title`
- `/view_playlist` (or `/view_playlist Name`)
- `/clear_playlist`
- `/create_playlist Name`
- `/switch_playlist Name`
- `/delete_playlist Name`
- `/list_playlists`
- `/stats`
- `/query_track_album Artist : Title`
- `/query_track_playlists Artist : Title`
- `/query_track_artist Title [limit]`
- `/query_track_duration Artist : Title`
- `/query_artist_albums Artist`
- `/query_artist_count Artist`
- `/query_artist_in_playlist Artist`

### R4
- `/recommend`
- `/add_reco 1 2` or `/add_reco all` or `/add_reco all except 3`
- `/generate_playlist <description>`

### R7
- `/lyrics_search <partial lyrics>`
- `/song_insight Artist : Title`
- `/song_insight_personal Artist : Title`
- `/artist_news Artist`
- `/memory` or `/memory query`

## Simulator (R6)

### Mock simulator (local)

Terminal A:

```bash
python simulation/mock_simulator_server.py
```

Terminal B (PowerShell):

```powershell
$env:SIMULATOR_URL="http://127.0.0.1:5055"
python simulation/simulator_client.py
```


## Structuring responses

Use the `AnnotatedUtterance` class in Python to when sending responses from the agent.
Minimally, it contains the text of the message and specifies the sender:

```python
utterance = AnnotatedUtterance(
            "This is something the agent is saying",
            participant=DialogueParticipant.AGENT,
        )
```

There is a built-in dialogue act in DialogueKit for indicating that the chat is terminated:

```python
utterance = AnnotatedUtterance(
            "It was nice talking to you. Bye",
            dialogue_acts=[DialogueAct(intent=self.stop_intent)],
            participant=DialogueParticipant.AGENT,
        )
```

On the client side, annotated utterances are received as JSON dictionaries. E.g., the message with the stop intent is encoded as:

```json
{
  "sender": "MusicCRS",
  "message": {
    "text": "It was nice talking to you. Bye",
    "dialogue_acts": [
      {
        "intent": "EXIT",
        "annotations": []
      }
    ]
  }
}
```

You may introduce specific intents for certain functionality, which may require special handling on the frontend (or help the simulator interact automatically with your agent). In our example, we use a specific intent when presenting the user with a set of options to choose from. The specific options can also be marked up as annotations.

```python
utterance = AnnotatedUtterance(
                "Here are some options: [...]",
                participant=DialogueParticipant.AGENT,
                dialogue_acts=[
                    DialogueAct(
                        intent=_INTENT_OPTIONS,
                        annotations=[
                            SlotValueAnnotation("option", option) for option in options
                        ],
                    )
                ],
            )
```

Then, the specific options will also be passed on as annotations:

```json
{
  "sender": "MusicCRS",
  "message": {
    "text": "Here are some options: [...]",
    "dialogue_acts": [
      {
        "intent": "OPTIONS",
        "annotations": [
          {"slot": "option", "value": "Play some jazz music"},
          {"slot": "option", "value": "Recommend me some pop songs"},
          {"slot": "option", "value": "Create a workout playlist"}
        ]
      }
    ]
  }
}
```

Similarly, you may mark up certain entities in the text, such as artists or tracks as annotations, and display them differently (e.g., link them) in the chat.

```python
utterance = AnnotatedUtterance(
                "How about adding TRACK_NAME to the playlist?",
                participant=DialogueParticipant.AGENT,
                dialogue_acts=[
                    DialogueAct(
                        intent=_INTENT_RECOMMEND_TRACK,
                        annotations=[
                            SlotValueAnnotation(
                                "track",
                                value="https://api.spotify.com/v1/tracks/...",
                                start=17,
                                end=27,
                            )
                        ],
                ]
            )
```

## Using an LLM

You may utilize a large language model (LLM) for implementing the desired functionality.

All teams need to use the same LLM, [Llama-3.3-70B](https://ollama.com/library/llama3.3:70b), which is hosted on the Unix network at UiS on a dedicated GPU server. (For development, you may use a smaller Llama-3.x model hosted locally on your machine.)

  - To get access, first register at `https://openwebui.ux.uis.no`, using your student number and password for login
  - Once approved, generate an API token by going to `Settings` -> `Account` and generate a key

You can test the model using `curl` to send a prompt:

```bash
curl https://ollama.ux.uis.no/api/generate \
  -H "Authorization: Bearer YOUR_API_KEY_HERE" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "llama3.3:70b",
    "prompt": "What is the capital of Norway?",
    "stream": false
  }'
```

Use the ollama client library to generate text programmatically from Python:

```python
from ollama import Client

client = Client(
            host=host,
            headers={"Authorization": f"Bearer {YOUR_API_KEY_HERE}"},
        )
client = Client(host="http://ollama.ux.uis.no")

## Generate a single completion
response = client.generate(
    model="llama3.3:70b",
    prompt="What is the capital of Norway?",
    options={
      "stream": False,
      "temperature": 0.7,  # optional: controls randomness
      "max_tokens": 100, # optional: limits the length of the response
    }
)
print(response["text"])
```
