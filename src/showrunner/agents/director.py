"""Director agent — converts the narration script into a tight JSON shot list.

Each shot has a type, camera move, duration, action, and narration line.
All shots default to 5s (Wan integer-second clips). Act-aware: shot type
distribution follows the 3-act structure; the visual_motif appears in setup
and is paid off in the cliffhanger shot.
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
Central conflict: {central_conflict}
Stakes: {stakes}
Visual motif: {visual_motif}
Act structure: {act_structure}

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

Shot-type rules (follow the act structure strictly):
- ACT I SETUP (shots in "setup" list): wide or medium — establish world and character.
  Shot 0 must place the visual_motif somewhere in the frame.
- ACT II CONFRONTATION (shots in "confrontation" list): mix of medium and close-up
  as stakes escalate; close-ups at the emotional peaks.
- ACT III RESOLUTION (shots in "resolution" list): close-up for the turn moment;
  the FINAL shot must echo the visual_motif as a callback (same object/location,
  different emotional meaning).

Camera rules:
- One simple motion per shot (Wan handles one motion well).
- Confrontation shots: handheld or push-in to build tension.
- Final shot: slow pull-back or static hold for impact.

Action rules:
- Describe only what is visible; no sound references.
- Actions should reflect the character's arc (start: composed; confrontation:
  cracking; resolution: transformed).

Narration: copy the corresponding line from the script exactly."""


def run(state: ShowState, ledger: BudgetLedger) -> ShowState:
    """Director agent node. Produces or revises the JSON shot list."""
    qwen = QwenClient(ledger)
    n = config.MAX_CLIPS
    char_name = state.character.name if state.character else "Protagonist"
    char_desc = state.character.description if state.character else ""
    char_arc = state.character.arc if state.character else ""

    act_str = json.dumps(state.act_structure) if state.act_structure else '{"setup":[0,1],"confrontation":[2,3,4,5],"resolution":[6,7]}'

    raw = qwen.chat(
        SHOT_LIST_PROMPT.format(
            genre=state.genre,
            logline=state.logline,
            central_conflict=state.central_conflict or "protagonist faces a life-changing choice",
            stakes=state.stakes or "everything they've built",
            visual_motif=state.visual_motif or "a symbolic object",
            act_structure=act_str,
            character=f"{char_name}: {char_desc}" + (f" | Arc: {char_arc}" if char_arc else ""),
            script=state.script,
            n_shots=n,
        ),
        model=config.text_model(config.Tier.FINAL),
        system=DIRECTOR_SYSTEM,
        json_mode=True,
    )
    data = json.loads(raw) if isinstance(raw, str) else raw

    shots_raw: list[dict] = data.get("shots", [])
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
