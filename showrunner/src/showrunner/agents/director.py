"""Director agent — converts the narration script into a tight JSON shot list.

Each shot has a type, camera move, duration, action, and narration line.
All shots default to 5s (Wan integer-second clips). The Director runs BEFORE
any image or video spend; the shot list is cheap to revise.
"""
from __future__ import annotations

import json

from ..budget import BudgetLedger
from .. import config
from ..clients.qwen import QwenClient
from ..state import Shot, ShowState

DIRECTOR_SYSTEM = """You are a visual director for a Chinese short-drama (duanju).
You receive a narration script and produce a precise shot list. Be cinematic,
economical, and visual. Output is always valid JSON."""

SHOT_LIST_PROMPT = """Genre: {genre}
Logline: {logline}
Character: {character}

Narration script:
{script}

Produce a shot list with exactly {n_shots} shots covering the full script.
Each shot must be 5 seconds. Return JSON:
{{
  "shots": [
    {{
      "index": 0,
      "shot_type": "wide|medium|close-up",
      "camera": "e.g. slow push-in, static, pan right",
      "action": "what the character does visually (max 15 words)",
      "narration": "the narration line for this shot"
    }},
    ...
  ]
}}
Constraints:
- shot_type distribution: start wide or medium, use close-up for emotional peaks.
- camera moves: simple single motion per shot (Wan handles one motion well).
- action: describe only what is visible; no sound references.
- narration: copy the corresponding narration line from the script."""


def run(state: ShowState, ledger: BudgetLedger) -> ShowState:
    """Director agent node. Produces or revises the JSON shot list."""
    qwen = QwenClient(ledger)
    n = config.MAX_CLIPS
    char_name = state.character.name if state.character else "Protagonist"
    char_desc = state.character.description if state.character else ""

    raw = qwen.chat(
        SHOT_LIST_PROMPT.format(
            genre=state.genre,
            logline=state.logline,
            character=f"{char_name}: {char_desc}",
            script=state.script,
            n_shots=n,
        ),
        model=config.text_model(config.Tier.FINAL),   # qwen-plus — workhorse
        system=DIRECTOR_SYSTEM,
        json_mode=True,
    )
    data = json.loads(raw) if isinstance(raw, str) else raw

    shots_raw: list[dict] = data.get("shots", [])
    # Clamp to MAX_CLIPS; ensure required fields
    shots: list[Shot] = []
    for i, s in enumerate(shots_raw[:n]):
        shots.append(Shot(
            index=i,
            shot_type=s.get("shot_type", "medium"),
            camera=s.get("camera", "static"),
            duration_s=5,
            action=s.get("action", ""),
            narration=s.get("narration", ""),
        ))
    # If Writer produced fewer lines, pad with a closing wide shot
    while len(shots) < n:
        shots.append(Shot(
            index=len(shots),
            shot_type="wide",
            camera="static",
            duration_s=5,
            action="character stands alone",
            narration="",
        ))

    return state.model_copy(update={"shots": shots})
