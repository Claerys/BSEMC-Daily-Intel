"""Deterministic entity matching over text (docs/04-research-pipeline.md, section 3).

- Text and aliases are folded the same way (curly quotes, dots, dashes, spacing), with a map back
  to original offsets, so a mention's span points into the stored document text.
- Case-insensitive aliases match on the lowercased fold; case-sensitive ones (tickers, "US",
  "Apple") on the original-case fold.
- Overlaps resolve to the longest span, so "Samsung Electronics" beats "Samsung" and
  "Exxaro Tiles" beats "Exxaro".
- An alias with context words counts only if one of them appears somewhere in the document.
"""

import re
import unicodedata
from dataclasses import dataclass

_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "})


def fold(text: str, lower: bool) -> tuple[str, list[int]]:
    """Return the folded text and, for each folded char, its index in the original."""
    out: list[str] = []
    idx: list[int] = []
    prev_space = True
    for i, ch in enumerate(unicodedata.normalize("NFC", text).translate(_QUOTES)):
        if ch == ".":
            continue  # "Dr. Reddy's" == "Dr Reddy's"; "U.S." == "US"
        if ch.isspace():
            if prev_space:
                continue
            ch, prev_space = " ", True
        else:
            prev_space = False
        if lower:
            ch = ch.lower()
        for c in ch:  # lower() can expand one char into two
            out.append(c)
            idx.append(i)
    return "".join(out), idx


def fold_alias(alias: str, lower: bool) -> str:
    return fold(alias, lower)[0].strip()


def _is_wordy(s: str) -> bool:
    """Latin-script aliases need word boundaries; CJK and Hangul ones match inside words."""
    return all(ord(c) < 0x2E80 for c in s)


@dataclass(frozen=True)
class AliasSpec:
    entity_id: int
    alias: str
    case_sensitive: bool = False
    requires_context: tuple[str, ...] | None = None
    alias_type: str = "name"


@dataclass(frozen=True)
class Match:
    entity_id: int
    start: int
    end: int
    surface: str
    confidence: float
    alias: str


class Matcher:
    def __init__(self, aliases: list[AliasSpec]) -> None:
        self._by_key: dict[tuple[bool, str], list[AliasSpec]] = {}
        for a in aliases:
            key = (a.case_sensitive, fold_alias(a.alias, lower=not a.case_sensitive))
            if key[1]:
                self._by_key.setdefault(key, []).append(a)
        self._ci = self._compile([k for (cs, k) in self._by_key if not cs], flags=0)
        self._cs = self._compile([k for (cs, k) in self._by_key if cs], flags=0)

    @staticmethod
    def _compile(keys: list[str], flags: int) -> re.Pattern[str] | None:
        if not keys:
            return None
        parts = []
        for k in sorted(set(keys), key=len, reverse=True):  # longest alternative first
            esc = re.escape(k)
            parts.append(rf"(?<!\w){esc}(?!\w)" if _is_wordy(k) else esc)
        return re.compile("|".join(parts), flags)

    def find(self, text: str) -> list[Match]:
        if not text:
            return []
        lower_text = text.lower()
        candidates: list[Match] = []
        for cs, pattern in ((False, self._ci), (True, self._cs)):
            if pattern is None:
                continue
            folded, idx = fold(text, lower=not cs)
            for m in pattern.finditer(folded):
                start, end = idx[m.start()], idx[m.end() - 1] + 1
                for spec in self._by_key.get((cs, m.group(0)), []):
                    if spec.requires_context is not None and spec.requires_context:
                        if not any(w.lower() in lower_text for w in spec.requires_context):
                            continue
                    conf = 0.95 if spec.requires_context is None and spec.alias_type == "name" else 0.8
                    candidates.append(Match(spec.entity_id, start, end, text[start:end], conf, spec.alias))
        return _longest_non_overlapping(candidates)


def _longest_non_overlapping(cands: list[Match]) -> list[Match]:
    chosen: list[Match] = []
    for c in sorted(cands, key=lambda m: (-(m.end - m.start), m.start)):
        if all(c.end <= o.start or c.start >= o.end or (c.start, c.end) == (o.start, o.end) for o in chosen):
            if not any((c.start, c.end, c.entity_id) == (o.start, o.end, o.entity_id) for o in chosen):
                chosen.append(c)
    return sorted(chosen, key=lambda m: m.start)
