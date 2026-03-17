from __future__ import annotations

import os
import time
from dataclasses import dataclass

import requests


@dataclass
class SimulatorConfig:
    base_url: str
    timeout_seconds: float = 8.0


class SimulatorClient:
    """
    Generic simulator client.

    Expected API (configurable by env vars / wrapper if needed):
      POST {base_url}/reset -> { "session_id": "..." }
      POST {base_url}/message {session_id, text} -> { "text": "...", "done": bool }
    """

    def __init__(self, cfg: SimulatorConfig):
        self.cfg = cfg

    def reset(self) -> str:
        url = f"{self.cfg.base_url.rstrip('/')}/reset"
        r = requests.post(url, json={}, timeout=self.cfg.timeout_seconds)
        r.raise_for_status()
        data = r.json()
        return str(data.get("session_id", ""))

    def message(self, session_id: str, text: str) -> dict:
        url = f"{self.cfg.base_url.rstrip('/')}/message"
        r = requests.post(
            url,
            json={"session_id": session_id, "text": text},
            timeout=self.cfg.timeout_seconds,
        )
        r.raise_for_status()
        return r.json()


def run_demo_conversation() -> None:
    """
    R6.1 + R6.2 quick demo: 2+ turns with command-based interaction.
    """
    base = os.getenv("SIMULATOR_URL", "").strip()
    if not base:
        raise SystemExit("Set SIMULATOR_URL first.")

    client = SimulatorClient(SimulatorConfig(base_url=base))
    session = client.reset()
    print("session:", session)

    turns = ["/create_playlist demo", "/add Radiohead : Creep", "/recommend", "/add_reco 1"]
    for t in turns:
        out = client.message(session, t)
        print("user:", t)
        print("sim:", out)
        if out.get("done"):
            break
        time.sleep(0.2)


if __name__ == "__main__":
    run_demo_conversation()

