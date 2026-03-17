from __future__ import annotations

import uuid

from flask import Flask, jsonify, request


app = Flask(__name__)

SESSIONS: dict[str, list[str]] = {}


@app.post("/reset")
def reset():
    sid = str(uuid.uuid4())
    SESSIONS[sid] = []
    return jsonify({"session_id": sid})


@app.post("/message")
def message():
    data = request.get_json(force=True) or {}
    sid = str(data.get("session_id") or "")
    text = str(data.get("text") or "")
    if not sid or sid not in SESSIONS:
        return jsonify({"error": "invalid session_id"}), 400
    SESSIONS[sid].append(text)

    # Minimal mock behavior: end after 2 turns
    done = len(SESSIONS[sid]) >= 2
    return jsonify({"text": f"mock received: {text}", "done": done})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055)

