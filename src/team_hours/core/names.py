"""Matching a written name to the team list.

Exact names and saved aliases match outright. Otherwise the name's words are
matched against each member's words (first name only, "Awwab Riaz",
initials such as "M. Awwab", small typos such as "Zubiar"), with a
whole-name similarity check as a fallback.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .models import Member

_TITLES = frozenset({"mr", "mrs", "ms", "miss", "dr", "sir", "bhai", "sahab", "sahib", "sb", "ji"})
AMBIGUITY_MARGIN = 0.05
TOKEN_SIMILARITY = 0.8
NAME_SIMILARITY = 0.8


def normalise_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\([^)]*\)", " ", s).lower()
    s = re.sub(r"[^a-z\s]", " ", s)
    return " ".join(t for t in s.split() if t not in _TITLES)


def clean_written_name(text: str) -> str:
    """Tidy a Name value: drop brackets, trailing punctuation and filler words."""
    s = re.sub(r"\([^)]*\)", " ", text)
    s = re.sub(r"^\s*(?:is|-)\s+", "", s, flags=re.I)
    s = re.sub(r"[\s,.;:!|-]+$", "", s)
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class NameMatch:
    kind: str  # exact | alias | partial | fuzzy | ambiguous | unknown | inactive
    member: str | None = None
    candidates: list[str] = field(default_factory=list)
    score: float = 0.0

    @property
    def confident(self) -> bool:
        return self.kind in ("exact", "alias", "partial", "fuzzy")


def _token_score(written: str, known: str) -> float:
    if written == known:
        return 1.0
    if len(written) == 1:
        return 0.6 if known.startswith(written) else 0.0
    if len(written) >= 4 and len(known) >= 4:
        ratio = SequenceMatcher(None, written, known).ratio()
        if ratio >= TOKEN_SIMILARITY:
            return ratio
    return 0.0


def _words_score(written: list[str], known: list[str]) -> float | None:
    used: set[int] = set()
    total = 0.0
    has_word = False
    for w in written:
        best_i, best = None, 0.0
        for i, k in enumerate(known):
            if i in used:
                continue
            s = _token_score(w, k)
            if s > best:
                best_i, best = i, s
        if best_i is None:
            return None
        used.add(best_i)
        total += best
        has_word = has_word or len(w) > 1
    if not has_word:
        return None
    return 0.7 + 0.15 * (total / len(written)) + 0.1 * (len(used) / len(known))


def _score(written: str, known: str) -> tuple[float, str]:
    if written == known:
        return 1.0, "exact"
    best, kind = 0.0, "unknown"
    words = _words_score(written.split(), known.split())
    if words is not None:
        best, kind = words, "partial"
    ratio = SequenceMatcher(None, written, known).ratio()
    if ratio >= NAME_SIMILARITY and ratio * 0.9 > best:
        best, kind = ratio * 0.9, "fuzzy"
    return best, kind


def _best_matches(written: str, members: list[Member]) -> list[tuple[float, str, Member]]:
    results = []
    for member in members:
        best = (0.0, "unknown")
        for i, known in enumerate((member.name, *member.aliases)):
            score, kind = _score(written, normalise_name(known))
            if kind == "exact" and i > 0:
                kind = "alias"
            if score > best[0]:
                best = (score, kind)
        if best[0] > 0:
            results.append((best[0], best[1], member))
    results.sort(key=lambda r: -r[0])
    return results


def match_name(text: str, roster: list[Member]) -> NameMatch:
    written = normalise_name(text)
    if not written:
        return NameMatch("unknown")
    active = [m for m in roster if m.active]
    results = _best_matches(written, active)
    if not results:
        inactive = _best_matches(written, [m for m in roster if not m.active])
        if inactive and inactive[0][1] in ("exact", "alias"):
            return NameMatch("inactive", inactive[0][2].name, [inactive[0][2].name], inactive[0][0])
        return NameMatch("unknown")

    score, kind, member = results[0]
    if kind in ("exact", "alias"):
        return NameMatch(kind, member.name, [member.name], score)
    close = [m.name for s, _, m in results if score - s < AMBIGUITY_MARGIN]
    if len(close) > 1:
        return NameMatch("ambiguous", None, close, score)
    return NameMatch(kind, member.name, [member.name], score)
