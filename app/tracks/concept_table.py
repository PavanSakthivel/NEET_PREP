"""Track C curated table of named reactions, tests and reagents (data/track_c/reactions.yaml).

The table is the trusted source for organic named-reaction and reagent recall. Each row is
anchored to an exact NCERT sentence; `scripts/verify_reactions.py` checks the sentence is on
the cited page. Lookups here are pure code (no LLM): exact alias match first, then fuzzy name
match with rapidfuzz, then reagent match.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator
from rapidfuzz import fuzz, process

TABLE_PATH = Path(__file__).resolve().parents[2] / "data" / "track_c" / "reactions.yaml"

Kind = Literal["reaction", "test", "reagent", "rule", "process"]


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter: str = Field(pattern=r"^[kl]e(ch|ph|bo)\d{3}$")
    quote: str = Field(min_length=20)
    page: int | None = None
    section: str | None = None


class Reaction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str
    aliases: list[str] = Field(default_factory=list)
    match_name: bool = True  # False: `name` is descriptive, only `aliases` are matched in text
    kind: Kind
    category: str = Field(pattern=r"^[a-z0-9_]+$")
    substrate: str
    reagents: list[str] = Field(min_length=1)
    cues: list[str] = Field(default_factory=list)
    # Text that rules an option out as this row's reagent, e.g. "peroxide" for Markovnikov
    # addition: "HBr + peroxide" contains HBr but gives the opposite product.
    excludes: list[str] = Field(default_factory=list)
    conditions: str = ""
    product: str
    key_points: list[str] = Field(default_factory=list)
    source: Source
    extra_sources: list[Source] = Field(default_factory=list)
    verified: bool = False

    @field_validator("aliases")
    @classmethod
    def _strip(cls, v: list[str]) -> list[str]:
        return [a.strip() for a in v if a.strip()]

    @field_validator("reagents")
    @classmethod
    def _balanced(cls, v: list[str]) -> list[str]:
        # "HX (HCl, HBr, HI)" split at its commas leaves "HX (HCl", which matches no option.
        for r in v:
            if r.count("(") != r.count(")"):
                raise ValueError(f"unbalanced brackets in reagent {r!r}; was it split at a comma?")
        return v

    @property
    def names(self) -> list[str]:
        """Names matched in question text."""
        return [self.name, *self.aliases] if self.match_name else list(self.aliases)

    def as_passage_text(self) -> str:
        """Plain-text rendering used as a numbered passage for the LLM and in answers."""
        lines = [
            f"{self.name}: {self.substrate} + {', '.join(self.reagents)}"
            + (f" ({self.conditions})" if self.conditions else "")
            + f" gives {self.product}.",
            f'NCERT: "{self.source.quote}"',
        ]
        lines += [f'NCERT: "{s.quote}"' for s in self.extra_sources]
        lines += [f"Key point: {k}" for k in self.key_points]
        return "\n".join(lines)


def squash(text: str) -> str:
    """Lowercase alphanumerics only. Makes quote matching immune to PDF line breaks,
    hyphenation, curly quotes and dash variants."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(ch for ch in text if ch.isalnum())


def name_key(text: str) -> str:
    """Canonical key for a reaction name or alias: case, accents, apostrophes, hyphens and
    generic words (reaction, test, reagent...) are ignored."""
    # Typographic apostrophes (common in PDF text) must become ASCII BEFORE the ASCII fold,
    # which would otherwise delete them and turn "Baeyer’s" into "baeyers".
    text = re.sub(r"[’‘`´ʼ′]", "'", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    # Possessives: Tollens' / Tollen's / Fehling's -> tollen, fehling (plain "Tollens" is
    # also an alias, and the fuzzy fallback covers the rest).
    text = re.sub(r"(\w)s?'s?(?!\w)", r"\1", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    words = [w for w in text.split() if w not in _GENERIC]
    return " ".join(words)


_GENERIC = {"reaction", "reactions", "reduction", "test", "reagent", "synthesis", "the", "s"}


class ReactionTable:
    def __init__(self, rows: list[Reaction]) -> None:
        ids = [r.id for r in rows]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"Duplicate reaction ids: {sorted(dupes)}")
        self.rows = rows
        self.by_id = {r.id: r for r in rows}
        self._keys: dict[str, str] = {}
        for r in rows:
            for n in r.names:
                key = name_key(n)
                if not key:
                    raise ValueError(f"{r.id}: alias {n!r} is empty after normalisation")
                if key in self._keys and self._keys[key] != r.id:
                    raise ValueError(
                        f"Alias {n!r} of {r.id} collides with {self._keys[key]} (key {key!r})"
                    )
                self._keys[key] = r.id

    def __len__(self) -> int:
        return len(self.rows)

    def get(self, reaction_id: str) -> Reaction:
        return self.by_id[reaction_id]

    def by_name(self, name: str, *, min_score: int = 90) -> Reaction | None:
        """Exact (normalised) alias match, else a fuzzy match at or above `min_score`."""
        key = name_key(name)
        if not key:
            return None
        if key in self._keys:
            return self.by_id[self._keys[key]]
        best = process.extractOne(key, list(self._keys), scorer=fuzz.ratio)
        if best and best[1] >= min_score:
            return self.by_id[self._keys[best[0]]]
        return None

    def mentioned_in(self, text: str, *, min_score: int = 92) -> list[Reaction]:
        """Rows whose name or alias appears in free text (question stem or options), in order
        of first mention. Exact normalised word runs first; if none, a fuzzy fallback catches
        misspellings of longer names ("Reimer Tieman", "Cannizaro"). A match inside a longer
        match is dropped, so "Gattermann-Koch" does not also report "Gattermann"."""
        words = name_key(text).split()
        spans: list[tuple[int, int, str]] = []
        for key, rid in self._keys.items():
            kw = key.split()
            n = len(kw)
            spans += [(i, i + n, rid) for i in range(len(words) - n + 1) if words[i : i + n] == kw]
        # Fuzzy pass for misspellings, only over words no exact match has claimed, so
        # "Compare Aldol and Reimer Tieman" finds both reactions.
        covered = {i for a, b, _ in spans for i in range(a, b)}
        found_ids = {rid for _, _, rid in spans}
        for key, rid in self._keys.items():
            if len(key) < 6 or rid in found_ids:  # short aliases (PCC, HVZ) must match exactly
                continue
            n = len(key.split())
            for i in range(len(words) - n + 1):
                if covered & set(range(i, i + n)):
                    continue
                if fuzz.ratio(key, " ".join(words[i : i + n])) >= min_score:
                    spans.append((i, i + n, rid))
                    break
        kept = [
            s
            for s in spans
            if not any(
                o[0] <= s[0] and o[1] >= s[1] and (o[1] - o[0]) > (s[1] - s[0]) for o in spans
            )
        ]
        out: dict[str, Reaction] = {}
        for _, _, rid in sorted(kept):
            out.setdefault(rid, self.by_id[rid])
        return list(out.values())

    def cue_matches(self, text: str, *, strong_only: bool = False) -> list[Reaction]:
        """Rows whose distinctive reagent cue (e.g. "Zn-Hg", "CrO2Cl2", "NaOH/I2") appears in
        the text as a whole token. Cues with a capital letter are matched case-sensitively, so
        the formula "NaI" does not match an ordinary word. `strong_only` keeps only formula-like
        cues (with a capital letter or digit): plain words such as "ozone" or "peroxide" also
        occur in biology and physics questions."""
        out: dict[str, Reaction] = {}
        for row in self.rows:
            for cue in row.cues:
                if strong_only and not is_strong_cue(cue):
                    continue
                if cue_regex(cue).search(text):
                    out.setdefault(row.id, row)
                    break
        return list(out.values())

    def same_category(self, row: Reaction) -> list[Reaction]:
        return [r for r in self.rows if r.category == row.category and r.id != row.id]


def is_strong_cue(cue: str) -> bool:
    return any(c.isupper() or c.isdigit() for c in cue)


@lru_cache(maxsize=512)
def cue_regex(cue: str) -> re.Pattern:
    flags = 0 if any(c.isupper() for c in cue) else re.IGNORECASE
    body = r"\s*".join(re.escape(part) for part in cue.split())
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])", flags)


@lru_cache(maxsize=4)
def load_table(path: str | Path = TABLE_PATH) -> ReactionTable:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    if not isinstance(raw, list):
        raise ValueError(f"{path}: expected a list of reactions")
    return ReactionTable([Reaction.model_validate(r) for r in raw])
