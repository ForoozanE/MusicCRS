from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup


DEFAULT_SOURCE = "billboard"
DEFAULT_URL = "https://www.billboard.com/c/music/music-news/"


@dataclass
class NewsItem:
    title: str
    url: str
    timestamp: float


def fetch_billboard_music_news(limit: int = 30) -> list[NewsItem]:
    """
    Fetches recent items from Billboard's music news listing.
    """
    res = requests.get(
        DEFAULT_URL,
        timeout=8,
        headers={
            "User-Agent": "Mozilla/5.0 (MusicCRS; DAT640) requests",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    items: list[NewsItem] = []
    for a in soup.select("a.c-title__link"):
        title = " ".join((a.get_text() or "").split())
        href = a.get("href") or ""
        if not title or not href:
            continue
        if href.startswith("/"):
            href = "https://www.billboard.com" + href
        items.append(NewsItem(title=title, url=href, timestamp=time.time()))
        if len(items) >= int(limit):
            break

    # Fallback selectors (site changes often)
    if not items:
        for a in soup.find_all("a"):
            href = a.get("href") or ""
            title = " ".join((a.get_text() or "").split())
            if "/music/" in href and len(title) > 20:
                if href.startswith("/"):
                    href = "https://www.billboard.com" + href
                items.append(NewsItem(title=title, url=href, timestamp=time.time()))
                if len(items) >= int(limit):
                    break

    return items


def save_cache(path: str, items: list[NewsItem]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([item.__dict__ for item in items], f, ensure_ascii=False, indent=2)


def load_cache(path: str, max_age_seconds: int = 3600) -> list[NewsItem]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not data:
            return []
        now = time.time()
        newest = max(float(row.get("timestamp", 0.0)) for row in data)
        if now - newest > max_age_seconds:
            return []
        return [NewsItem(**row) for row in data]
    except Exception:
        return []


def filter_news_for_artist(items: list[NewsItem], artist: str, limit: int = 5) -> list[NewsItem]:
    a = (artist or "").strip().lower()
    if not a:
        return []
    out = [it for it in items if a in it.title.lower()]
    return out[: int(limit)]

