from __future__ import annotations

import re
import unicodedata


def normalize_text(s: str) -> str:
    """
    Normalize user-provided strings for fuzzy matching:
    - lowercase
    - strip accents
    - remove punctuation (keep letters/numbers/spaces)
    - collapse whitespace
    """
    s = (s or "").strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9\s]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_artist_title(text: str) -> tuple[str, str]:
    m = re.match(r"^\s*([^:]+)\s*:\s*(.+)\s*$", text or "")
    if not m:
        return "", ""
    return m.group(1).strip(), m.group(2).strip()


def parse_title_by_artist(text: str) -> tuple[str, str]:
    """
    Try parse patterns like:
      - "Creep by Radiohead"
      - "'Creepin (with ...)' by Metro Boomin"
    Returns (title, artist) or ("","").
    """
    t = (text or "").strip()
    m = re.search(r"(.+?)\s+by\s+(.+)$", t, flags=re.IGNORECASE)
    if not m:
        return "", ""
    title = m.group(1).strip().strip("\"'“”‘’")
    artist = m.group(2).strip().strip("\"'“”‘’")
    return title, artist


def parse_indices(text: str, max_n: int) -> list[int]:
    """
    Parse selections like:
      - "1 3 5"
      - "1,2,4"
      - "first two"
      - "add all"
    Returns 1-based indices within [1, max_n].
    """
    t = (text or "").lower()
    if "all" in t:
        return list(range(1, max_n + 1))

    nums = re.findall(r"\b\d+\b", t)
    if nums:
        out = []
        for n in nums:
            i = int(n)
            if 1 <= i <= max_n and i not in out:
                out.append(i)
        return out

    if "first" in t and "two" in t and max_n >= 2:
        return [1, 2]
    if "first" in t and "three" in t and max_n >= 3:
        return [1, 2, 3]
    if "first" in t and max_n >= 1:
        return [1]

    return []


def parse_reco_selection(text: str, max_n: int) -> list[int]:
    """
    More robust selection parser for recommendations.
    Supports:
      - "add all"
      - "add 1 2"
      - "add the first two"
      - "add all except 3"
      - "add all except the one by Metallica"  (handled by caller via filtering)
    Returns 1-based indices.
    """
    t = (text or "").lower()
    if "all" in t:
        chosen = set(range(1, max_n + 1))
        except_nums = re.findall(r"\bexcept\s+(\d+)\b", t)
        for n in except_nums:
            i = int(n)
            if 1 <= i <= max_n:
                chosen.discard(i)
        return sorted(chosen)

    return parse_indices(text, max_n=max_n)

