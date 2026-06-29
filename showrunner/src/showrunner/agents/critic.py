"""Critic / QA gate agent — the core cost-control mechanism.

Runs in cheap text/image space. Scores narrative coherence + visual consistency.
Nothing reaches the video stage until this gate passes (score >= threshold).
On failure it returns a structured revision brief for Writer + Art-Director.

Unlimited revisions: each round costs ~$0.01-0.05 in text/VL tokens.
"""
from __future__ import annotations

import json

from ..budget import BudgetLedger
from .. import config
from ..clients.qwen import QwenClient
from ..state import CriticReport, ShowState

CRITIC_SYSTEM = """You are a senior story editor and visual quality director for
Chinese short-drama (duanju). You evaluate scripts and storyboard keyframes
for narrative quality and visual consistency. You are rigorous — only pass
work that is genuinely strong. Output is always valid JSON."""

CRITIC_PROMPT = """Evaluate this episode for the Qwen Cloud AI Showrunner hackathon.

Genre: {genre}
Logline: {logline}
Script:
{script}

Shot list ({n_shots} shots):
{shot_list}

Keyframe VL scores (identity match, 0-10 each):
{vl_scores}

Score on two dimensions (0-10 each):
1. narrative_score: story quality, emotional impact, cliffhanger strength,
   pacing across {n_shots} shots.
2. consistency_score: average VL identity score adjusted for any low outliers.
   If any shot scored < 7 that should lower this score significantly.

Pass threshold: both scores >= {threshold}.

Return JSON:
{{
  "narrative_score": <float>,
  "consistency_score": <float>,
  "passed": <bool>,
  "notes": "specific actionable feedback if failed, empty string if passed"
}}"""


def run(state: ShowState, ledger: BudgetLedger) -> ShowState:
    """Critic gate node. Returns updated state with critic report."""
    qwen = QwenClient(ledger)

    shot_list_str = "\n".join(
        f"  Shot {s.index}: {s.shot_type}, {s.camera}, action={s.action!r}, "
        f"narration={s.narration!r}"
        for s in state.shots
    )
    vl_scores_str = "\n".join(
        f"  Shot {s.index}: {s.vl_score:.1f}/10"
        for s in state.shots
    )

    raw = qwen.chat(
        CRITIC_PROMPT.format(
            genre=state.genre,
            logline=state.logline,
            script=state.script,
            n_shots=len(state.shots),
            shot_list=shot_list_str,
            vl_scores=vl_scores_str,
            threshold=config.CRITIC_SCORE_THRESHOLD,
        ),
        model=config.text_model(config.Tier.FINAL),   # qwen-plus
        system=CRITIC_SYSTEM,
        json_mode=True,
    )
    data = json.loads(raw) if isinstance(raw, str) else raw

    report = CriticReport(
        passed=bool(data.get("passed", False)),
        narrative_score=float(data.get("narrative_score", 0)),
        consistency_score=float(data.get("consistency_score", 0)),
        notes=data.get("notes", ""),
        revision=state.revision,
    )
    return state.model_copy(update={
        "critic": report,
        "revision": state.revision + 1,
    })


def should_retry(state: ShowState) -> bool:
    """True if the critic failed and we haven't hit the revision limit."""
    if not state.critic or state.critic.passed:
        return False
    if config.MAX_REVISIONS > 0 and state.revision >= config.MAX_REVISIONS:
        return False  # hard ceiling hit — let it through or halt
    return True
