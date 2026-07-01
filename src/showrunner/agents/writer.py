"""Writer agent — the story layer.

qwen-flash for cheap draft iterations; qwen3-max for the single final pass.
Applies the A-to-Z script-writing method: idea → 3-act outline → scene-by-scene
writing with CRAFT RULES enforced at the prompt level.

Produces: genre, logline, central_conflict, stakes, hook, character bible (with
motivation/goal/flaw/arc), visual_motif, act_structure, and the full 8-line
narration script.

1-character monologue/narration style: one protagonist, voiceover carries the
story. No multi-character dialogue to track.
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
drives the story. Output is always valid JSON.

CRAFT RULES (non-negotiable):
1. THREE-ACT STRUCTURE: shots 0-1 = Setup (hook + world), shots 2-5 =
   Confrontation (escalating stakes), shots 6-7 = Resolution (turn + cliffhanger).
2. HOOK FIRST: Shot 0 must grab in under 3 seconds — a visual shock, a
   burning question, or a statement that demands an answer.
3. CLIFFHANGER LAST: The final shot MUST end unresolved. The viewer must
   feel compelled to watch the next episode. Never resolve the central conflict.
4. SHOW DON'T TELL: Imply emotion through concrete imagery and action.
   FORBIDDEN: "I felt devastated", "I was angry", "I couldn't believe it".
   REQUIRED: "Her hands don't shake. They never do." / "The letter sits unread."
5. RISING STAKES: Each shot must raise the stakes or reveal new information.
   No filler beats. Every line serves the central conflict.
6. VISUAL MOTIF: Establish one recurring image early (shot 0 or 1), use it
   again in the climax or final shot as a callback.
7. ECONOMY: Each narration line ≤ 14 words. Present tense. One emotional
   turn per shot."""

DRAFT_PROMPT = """Brief: {brief}

Apply the 4-step script method:
1. IDEA: Pick the genre and central dramatic question that makes the strongest story.
2. OUTLINE: Map the 3-act structure across {n_shots} shots before writing.
3. WRITE: Compose narration lines shot by shot, following CRAFT RULES.
4. CHECK: Verify shot 0 hooks, stakes rise, final shot cliffhangs.

Return JSON with exactly these keys:
{{
  "genre": "...",
  "logline": "one sentence, max 20 words",
  "central_conflict": "the single dramatic question driving the episode",
  "stakes": "what the protagonist loses if they fail (concrete, not abstract)",
  "hook": "the exact first line / visual of shot 0 that grabs in 3 seconds",
  "visual_motif": "one recurring image or symbol (e.g. a red envelope, a cracked mirror)",
  "act_structure": {{"setup": [0, 1], "confrontation": [2, 3, 4, 5], "resolution": [6, 7]}},
  "character_name": "...",
  "character_description": "visual appearance in detail (hair, outfit, expression, posture)",
  "character_motivation": "the deep internal drive behind all their actions",
  "character_goal": "what they want to achieve in this episode specifically",
  "character_flaw": "the wound or weakness that creates the central conflict",
  "character_arc": "start-state → end-state (even if unresolved at cliffhanger)",
  "character_voice_style": "e.g. cold and precise, warmly desperate",
  "narration_lines": ["line for shot 0", ..., "line for shot {n_shots_minus_1}"]
}}
narration_lines must have exactly {n_shots} items.
Apply all CRAFT RULES from the system prompt."""

FINAL_PROMPT = """Brief: {brief}

Previous draft concept:
{draft}

Critic notes (specific weaknesses to fix):
{critic_notes}

Rewrite the episode concept addressing the critic's notes. Apply all 4 steps
and all CRAFT RULES. Prioritise: stronger hook, cleaner subtext, harder
cliffhanger. Return the same JSON schema."""


def run(state: ShowState, ledger: BudgetLedger) -> ShowState:
    """Writer agent node. Cheap flash draft on revision 0; qwen3-max on revisions."""
    qwen = QwenClient(ledger)
    n = config.MAX_CLIPS
    critic_notes = state.critic.notes if state.critic else ""

    if state.revision == 0:
        raw = qwen.chat(
            DRAFT_PROMPT.format(
                brief=state.brief,
                n_shots=n,
                n_shots_minus_1=n - 1,
            ),
            model=config.text_model(config.Tier.DRAFT),
            system=WRITER_SYSTEM,
            json_mode=True,
        )
    else:
        draft_summary = json.dumps({
            "genre": state.genre,
            "logline": state.logline,
            "central_conflict": state.central_conflict,
            "hook": state.hook,
            "character": state.character.description if state.character else "",
            "script": state.script,
        }, ensure_ascii=False)
        raw = qwen.chat(
            FINAL_PROMPT.format(
                brief=state.brief,
                draft=draft_summary,
                critic_notes=critic_notes,
            ),
            model=config.TEXT_MODEL_MAX,
            system=WRITER_SYSTEM,
            json_mode=True,
        )

    data = json.loads(raw) if isinstance(raw, str) else raw

    lines: list[str] = data.get("narration_lines", [])
    lines = (lines + [""] * n)[:n]

    # Series/library episodes seed a fixed cast: when a character is already set,
    # keep its identity (name/appearance/ref) constant across every episode and
    # only write the episode-specific script. Single episodes generate the cast.
    if state.character is not None:
        char = state.character
    else:
        char = Character(
            name=data.get("character_name", "Protagonist"),
            description=data.get("character_description", ""),
            voice_style=data.get("character_voice_style", "calm, determined"),
            motivation=data.get("character_motivation", ""),
            goal=data.get("character_goal", ""),
            flaw=data.get("character_flaw", ""),
            arc=data.get("character_arc", ""),
            ref_image=None,
        )

    state = state.model_copy(update={
        "genre": data.get("genre", state.genre),
        "logline": data.get("logline", state.logline),
        "central_conflict": data.get("central_conflict", state.central_conflict),
        "stakes": data.get("stakes", state.stakes),
        "hook": data.get("hook", state.hook),
        "visual_motif": data.get("visual_motif", state.visual_motif),
        "act_structure": data.get("act_structure", state.act_structure),
        "script": "\n".join(lines),
        "character": char,
        "character_bible": (
            f"Name: {char.name}\n"
            f"Appearance: {char.description}\n"
            f"Voice: {char.voice_style}\n"
            f"Motivation: {char.motivation}\n"
            f"Goal: {char.goal}\n"
            f"Flaw: {char.flaw}\n"
            f"Arc: {char.arc}"
        ),
    })
    return state
