
"""
Minimal text analysis helpers for MusicCRS.

Constraint: at most ONE LLM call per user turn. By default, LLM is OFF.
The agent primarily uses slash commands; this module only helps with optional
natural-language shortcuts and (optional) memory features.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "https://ollama.ux.uis.no")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.3:70b")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "")
USE_LLM_DEFAULT = os.getenv("USE_LLM", "0").lower() in {"1", "true", "yes"}
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "5"))


def classify_intent(text: str) -> Dict[str, Any]:
    t = (text or "").strip().lower()
    if t.startswith("/"):
        return {"intent": "unknown", "confidence": 0.9}
    if t.startswith("add ") or " add " in f" {t} ":
        return {"intent": "add", "confidence": 0.7}
    if t.startswith("remove ") or " remove " in f" {t} ":
        return {"intent": "remove", "confidence": 0.7}
    if t.startswith("play ") or " play " in f" {t} ":
        return {"intent": "play", "confidence": 0.7}
    return {"intent": "unknown", "confidence": 0.5}


def extract_entities(text: str) -> Dict[str, Any]:
    """
    Conservative entity extraction.
    - Does NOT try to guess the song title reliably.
    - Extracts simple mood/time hints and an optional artist mention.
    """
    raw = (text or "").strip()
    t = raw.lower()

    moods, themes = _extract_moods_and_themes(t)
    time_range = _extract_time_range(t)
    artist_name = _extract_artist_hint(raw)

    return {
        "song_title": None,
        "artist_name": artist_name,
        "moods": moods,
        "themes": themes,
        "keywords": [],
        "time_range": time_range,
    }


def generate_natural_reply(user_text: str, candidates: List[Dict]) -> Dict[str, Any]:
    if not candidates:
        return {
            "message": "I could not find any matching songs. Can you be more specific?",
            "needs_confirmation": False,
            "options": [],
        }

    if len(candidates) == 1:
        c = candidates[0]
        title = c.get("song_title", "Unknown")
        artist = c.get("artist_name", "Unknown")
        return {
            "message": f"Do you mean '{title}' by {artist}?",
            "needs_confirmation": True,
            "options": [],
        }

    lines: list[str] = []
    options: list[str] = []
    for i, c in enumerate(candidates, start=1):
        title = c.get("song_title", "Unknown")
        artist = c.get("artist_name", "Unknown")
        lines.append(f"{i}. {title} by {artist}")
        options.append(title)

    message = (
        "I found several matches:\n\n"
        + "\n".join(lines)
        + "\n\nWhich one do you mean?\n\nReply with the number or the song name."
    )
    return {"message": message, "needs_confirmation": True, "options": options}


def analyze_user_text(text: str, use_llm: bool | None = None) -> Dict[str, Any]:
    """
    One-shot analysis: returns intent + entities.
    If enabled, may use ONE LLM call to refine intent/entities.
    """
    use_llm_effective = USE_LLM_DEFAULT if use_llm is None else bool(use_llm)

    intent = classify_intent(text)
    entities = extract_entities(text)

    if not use_llm_effective or not OLLAMA_API_KEY:
        return {"intent": intent, "entities": entities, "used_llm": False}

    data = _call_llm_json(_build_prompt(text))
    if not isinstance(data, dict):
        return {"intent": intent, "entities": entities, "used_llm": True}

    llm_intent = data.get("intent")
    if llm_intent in {"play", "add", "remove", "unknown"}:
        intent = {
            "intent": llm_intent,
            "confidence": float(data.get("confidence", intent.get("confidence", 0.0))),
        }

    for key in ("song_title", "artist_name"):
        if data.get(key):
            entities[key] = str(data[key])

    for key in ("moods", "themes", "keywords"):
        if isinstance(data.get(key), list) and data[key]:
            entities[key] = [str(x) for x in data[key]]

    tr = data.get("time_range")
    if isinstance(tr, dict):
        entities["time_range"] = {
            "start": _safe_iso_date(tr.get("start")),
            "end": _safe_iso_date(tr.get("end")),
        }

    return {"intent": intent, "entities": entities, "used_llm": True}


def _extract_moods_and_themes(t: str) -> tuple[list[str], list[str]]:
    moods: list[str] = []
    themes: list[str] = []

    def has_any(words: list[str]) -> bool:
        return any(w in t for w in words)

    if has_any(["sad", "cry", "tears", "heartbroken", "depressed"]):
        moods.append("sad")
        themes.append("emotional")
    if has_any(["romantic", "love", "valentine", "kiss"]):
        moods.append("romantic")
        themes.append("romantic")
    if has_any(["happy", "joy", "cheerful", "smile"]):
        moods.append("happy")
        themes.append("upbeat")
    if has_any(["energetic", "party", "workout", "gym", "dance", "hype"]):
        moods.append("energetic")
        themes.append("energetic")
    if has_any(["relax", "relaxing", "calm", "chill", "sleep", "lofi", "peace"]):
        moods.append("relaxing")
        themes.append("relaxing")

    # keep unique order
    moods = list(dict.fromkeys(moods))
    themes = list(dict.fromkeys(themes))
    return moods, themes


def _extract_time_range(t: str) -> Dict[str, Optional[str]]:
    now = datetime.utcnow()

    if "yesterday" in t:
        d = now - timedelta(days=1)
        iso = d.date().isoformat()
        return {"start": iso, "end": iso}
    if "today" in t:
        iso = now.date().isoformat()
        return {"start": iso, "end": iso}
    if "last week" in t or "past week" in t:
        start = (now - timedelta(days=7)).date().isoformat()
        end = now.date().isoformat()
        return {"start": start, "end": end}
    if "last month" in t or "past month" in t:
        start = (now - timedelta(days=30)).date().isoformat()
        end = now.date().isoformat()
        return {"start": start, "end": end}

    return {"start": None, "end": None}


def _extract_artist_hint(raw_text: str) -> Optional[str]:
    m = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\s+song\b", raw_text)
    if m:
        return m.group(1).strip()
    return None


def _safe_iso_date(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if len(value) >= 10 and value[4] == "-" and value[7] == "-":
        return value[:10]
    return None


def _build_prompt(text: str) -> str:
    return f"""
Return ONLY JSON in this exact shape:
{{
  "intent": "play" | "add" | "remove" | "unknown",
  "confidence": 0.0 to 1.0,
  "song_title": "string or null",
  "artist_name": "string or null",
  "moods": ["optional", "mood", "words"],
  "themes": ["optional", "theme", "words"],
  "keywords": ["optional", "keywords"],
  "time_range": {{
    "start": "YYYY-MM-DD or null",
    "end": "YYYY-MM-DD or null"
  }}
}}

User: "{text}"
"""


def _call_llm_json(prompt: str) -> Any:
    if not OLLAMA_API_KEY:
        return {}

    url = f"{OLLAMA_HOST}/v1/chat/completions"
    headers = {"Authorization": f"Bearer {OLLAMA_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": "You are a JSON generator. Reply ONLY with JSON."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=LLM_TIMEOUT_SECONDS)
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
    except Exception:
        return {}

    return _parse_json(content)


def _parse_json(text: str) -> Any:
    if not text:
        return {}
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except Exception:
            return {}

    return {}