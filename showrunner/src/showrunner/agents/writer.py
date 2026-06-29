"""Writer agent — the story layer.

qwen-flash for cheap draft iterations; qwen3-max for the single final pass.
Produces: genre, logline, character bible, full narration script, and a rough
episode beat structure that the Director will turn into a shot list.

1-character monologue/narration style: one protagonist, voiceover carries
the story. No multi-character dialogue to track.
"""
from __future__ import annotations

import json

from ..budget import BudgetLedger
from .. import config
from ..clients.qwen import QwenClient
from ..state import Character, ShowState

WRITER_SYSTEM = """You are a master writer specialising in Chinese short-drama
(duanju) — vertical 9:16 format, 30-40 seconds, cliffhanger ending.
The episode features ONE protagonist whose internal monologue/narration
drives the story. Output is always valid JSON."""

DRAFT_PROMPT = """Brief: {brief}

Write a first-draft duanju episode concept. Pick the genre and narrative angle
that will make the strongest visual story. Return JSON with exactly these keys:
{{
  "genre": "...",
  "logline": "one sentence, max 20 words",
  "character_name": "...",
  "character_description": "visual appearance in detail (hair, outfit, expression)",
  "character_voice_style": "e.g. calm and determined",
  "episode_beats": ["beat 1", "beat 2", ..., "beat 5"],
  "narration_lines": ["line for shot 1", ..., "line for shot {n_shots}"]
}}
narration_lines must have exactly {n_shots} items."""

FINAL_PROMPT = """Brief: {brief}

Previous draft concept:
{draft}

Critic notes (if any):
{critic_notes}

Rewrite the episode concept for maximum story quality and emotional impact.
Keep it sharp, cinematic, and visually driven. Return the same JSON schema."""


def run(state: ShowState, ledger: BudgetLedger) -> ShowState:
    """Writer agent node. Runs cheap drafts then one qwen3-max final pass."""
    qwen = QwenClient(ledger)
    n = config.MAX_CLIPS
    critic_notes = state.critic.notes if state.critic else ""

    if state.revision == 0:
        # First pass: cheap draft
        raw = qwen.chat(
            DRAFT_PROMPT.format(brief=state.brief, n_shots=n),
            model=config.text_model(config.Tier.DRAFT),
            system=WRITER_SYSTEM,
            json_mode=True,
        )
    else:
        # Revision: final-quality rewrite using previous script + critic notes
        draft_summary = json.dumps({
            "genre": state.genre,
            "logline": state.logline,
            "character": state.character.description if state.character else "",
            "script": state.script,
        }, ensure_ascii=False)
        raw = qwen.chat(
            FINAL_PROMPT.format(
                brief=state.brief, draft=draft_summary, critic_notes=critic_notes
            ),
            model=config.TEXT_MODEL_MAX,
            system=WRITER_SYSTEM,
            json_mode=True,
        )

    data = json.loads(raw) if isinstance(raw, str) else raw

    # Clamp narration lines to MAX_CLIPS
    lines: list[str] = data.get("narration_lines", [])
    lines = (lines + [""] * n)[:n]

    state = state.model_copy(update={
        "genre": data.get("genre", state.genre),
        "logline": data.get("logline", state.logline),
        "script": "\n".join(lines),
        "character": Character(
            name=data.get("character_name", "Protagonist"),
            description=data.get("character_description", ""),
            voice_style=data.get("character_voice_style", "calm, determined"),
            ref_image=state.character.ref_image if state.character else None,
        ),
        "character_bible": (
            f"Name: {data.get('character_name', 'Protagonist')}\n"
            f"Appearance: {data.get('character_description', '')}\n"
            f"Voice: {data.get('character_voice_style', '')}"
        ),
    })
    return state
