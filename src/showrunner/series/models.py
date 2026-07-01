"""Series data models + JSON persistence.

A Series is a novel/idea broken into episodes that share a constant cast
(the character library). Each character carries a locked reference image that
is reused across every episode so faces/outfits stay consistent — the same
mechanism the single-episode Art-Director already uses (it skips reference
generation when `ref_image` is already set).
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


def new_id(prefix: str = "s") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


class CharacterProfile(BaseModel):
    """A reusable cast member. Stored in the series' character library and
    seeded into each episode so identity stays locked across the series."""
    id: str = Field(default_factory=lambda: new_id("ch"))
    name: str
    description: str                       # visual appearance for keyframes
    role: str = ""                         # protagonist | antagonist | ...
    voice_style: str = "calm, determined"
    ref_image: Optional[str] = None        # locked reference (path/URL), reused


class EpisodePlan(BaseModel):
    """One episode in the series. `brief` feeds the existing Writer agent."""
    id: str = Field(default_factory=lambda: new_id("ep"))
    index: int
    title: str
    brief: str
    synopsis: str = ""
    cliffhanger: str = ""                  # sets up the next episode
    status: str = "planned"                # planned|generating|awaiting_approval|done|halted
    thread_id: str = ""                    # LangGraph checkpoint thread
    final_video: Optional[str] = None
    keyframes: list[dict] = Field(default_factory=list)
    spent_usd: float = 0.0
    halt_reason: str = ""


class Series(BaseModel):
    id: str = Field(default_factory=lambda: new_id("s"))
    title: str
    logline: str = ""
    genre: str = ""
    source_kind: str = "idea"              # "idea" | "novel"
    source_excerpt: str = ""               # first chunk of the source text
    characters: list[CharacterProfile] = Field(default_factory=list)
    episodes: list[EpisodePlan] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)

    # -- convenience ------------------------------------------------------
    def protagonist(self) -> Optional[CharacterProfile]:
        for c in self.characters:
            if c.role.lower().startswith("protagon"):
                return c
        return self.characters[0] if self.characters else None

    def episode(self, ep_id: str) -> Optional[EpisodePlan]:
        return next((e for e in self.episodes if e.id == ep_id), None)


class SeriesStore:
    """Flat JSON store: out/series/{id}/series.json. No DB needed for the demo."""

    def __init__(self, root: str = "out/series"):
        self.root = Path(root)

    def _path(self, sid: str) -> Path:
        return self.root / sid / "series.json"

    def media_dir(self, sid: str) -> Path:
        d = self.root / sid
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(self, series: Series) -> Series:
        p = self._path(series.id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(series.model_dump_json(indent=2))
        return series

    def load(self, sid: str) -> Optional[Series]:
        p = self._path(sid)
        if not p.exists():
            return None
        return Series(**json.loads(p.read_text()))

    def list(self) -> list[Series]:
        if not self.root.exists():
            return []
        out: list[Series] = []
        for d in sorted(self.root.iterdir(), reverse=True):
            f = d / "series.json"
            if f.exists():
                try:
                    out.append(Series(**json.loads(f.read_text())))
                except Exception:
                    continue
        return sorted(out, key=lambda s: s.created_at, reverse=True)
