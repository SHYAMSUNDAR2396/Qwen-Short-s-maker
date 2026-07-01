"""Series planner — turns a novel excerpt or one-line idea into a series plan:
a shared cast (character library) + N episode briefs with cliffhangers.

Runs in cheap text space (qwen-plus). Mock mode returns a deterministic plan so
the whole Studio works with zero spend / no keys.
"""
from __future__ import annotations

import json

from .. import config
from ..budget import BudgetLedger
from ..clients.qwen import QwenClient
from .models import CharacterProfile, EpisodePlan, Series

PLANNER_SYSTEM = """You are a showrunner adapting source material into a vertical
short-drama (duanju) SERIES. You design a small constant cast and break the story
into punchy 30-40s episodes, each ending on a cliffhanger. Output is valid JSON."""

PLANNER_PROMPT = """Source ({kind}):
{source}

Design a {n_eps}-episode short-drama series. Return JSON:
{{
  "title": "...",
  "genre": "...",
  "logline": "one sentence",
  "characters": [
    {{"name": "...", "role": "protagonist|antagonist|supporting",
      "description": "detailed visual appearance (hair, outfit, expression)",
      "voice_style": "e.g. calm and determined"}}
  ],
  "episodes": [
    {{"title": "...", "synopsis": "2-3 sentences",
      "brief": "a director-ready brief for this episode's Writer agent",
      "cliffhanger": "the hook that pulls viewers into the next episode"}}
  ]
}}
Rules: 1-3 characters, reused every episode. Exactly {n_eps} episodes. The
protagonist drives the story. Each brief must be self-contained but consistent
with the shared cast and the running plot."""


def plan_series(source: str, *, n_episodes: int = 3, source_kind: str = "idea",
                ledger: BudgetLedger | None = None) -> Series:
    """Plan a whole series from a novel excerpt or idea."""
    ledger = ledger or BudgetLedger()
    qwen = QwenClient(ledger)

    raw = qwen.chat(
        PLANNER_PROMPT.format(kind=source_kind, source=source[:6000], n_eps=n_episodes),
        model=config.text_model(config.Tier.FINAL),
        system=PLANNER_SYSTEM,
        json_mode=True,
    )
    data = json.loads(raw) if isinstance(raw, str) else raw

    characters = [
        CharacterProfile(
            name=c.get("name", "Protagonist"),
            description=c.get("description", ""),
            role=c.get("role", "supporting"),
            voice_style=c.get("voice_style", "calm, determined"),
        )
        for c in data.get("characters", [])
    ] or [CharacterProfile(name="Protagonist", description="", role="protagonist")]

    episodes = [
        EpisodePlan(
            index=i,
            title=e.get("title", f"Episode {i + 1}"),
            brief=e.get("brief", ""),
            synopsis=e.get("synopsis", ""),
            cliffhanger=e.get("cliffhanger", ""),
        )
        for i, e in enumerate(data.get("episodes", [])[:n_episodes])
    ]
    # Pad if the model returned fewer episodes than requested.
    while len(episodes) < n_episodes:
        i = len(episodes)
        episodes.append(EpisodePlan(index=i, title=f"Episode {i + 1}",
                                    brief=data.get("logline", source[:200])))

    return Series(
        title=data.get("title", "Untitled Series"),
        logline=data.get("logline", ""),
        genre=data.get("genre", ""),
        source_kind=source_kind,
        source_excerpt=source[:500],
        characters=characters,
        episodes=episodes,
    )
