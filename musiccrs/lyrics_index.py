from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

from .text_utils import normalize_text


def _tokenize(text: str) -> list[str]:
    t = normalize_text(text)
    return [w for w in t.split() if w]


@dataclass
class LyricsDoc:
    track_uri: str
    artist: str
    title: str
    lyrics: str


class InvertedIndex:
    """
    Simple inverted index + TF-IDF ranking.
    Stores lyrics for ~100-1000 tracks (configurable).
    """

    def __init__(self) -> None:
        self.docs: list[LyricsDoc] = []
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)  # term -> {doc_id: tf}
        self.df: dict[str, int] = defaultdict(int)

    def add_docs(self, docs: Iterable[LyricsDoc]) -> None:
        for d in docs:
            doc_id = len(self.docs)
            self.docs.append(d)
            tf_counter: dict[str, int] = defaultdict(int)
            for tok in _tokenize(d.lyrics):
                tf_counter[tok] += 1
            for tok, tf in tf_counter.items():
                self.postings[tok][doc_id] = tf
                self.df[tok] += 1

    def search(self, query: str, k: int = 10) -> list[dict]:
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        N = max(len(self.docs), 1)
        scores: dict[int, float] = defaultdict(float)
        for tok in q_tokens:
            df = self.df.get(tok, 0)
            if df == 0:
                continue
            idf = math.log((N + 1) / (df + 1)) + 1.0
            for doc_id, tf in self.postings[tok].items():
                scores[doc_id] += (1.0 + math.log(tf)) * idf

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[: int(k)]
        out = []
        for doc_id, score in ranked:
            d = self.docs[doc_id]
            out.append(
                {
                    "track_uri": d.track_uri,
                    "artist": d.artist,
                    "title": d.title,
                    "score": round(float(score), 4),
                }
            )
        return out


def load_lyrics_store(path: str) -> list[LyricsDoc]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    out: list[LyricsDoc] = []
    for row in data:
        out.append(
            LyricsDoc(
                track_uri=str(row.get("track_uri", "")),
                artist=str(row.get("artist", "")),
                title=str(row.get("title", "")),
                lyrics=str(row.get("lyrics", "")),
            )
        )
    return out


def synthetic_lyrics(artist: str, title: str) -> str:
    """
    Fallback lyric generator (so the index can be populated without external lyrics).
    """
    base = f"{title} {artist} "
    filler = "love night heart dream dance sky rain fire tears smile "
    return (base + filler) * 10

