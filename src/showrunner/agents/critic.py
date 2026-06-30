"""Critic / QA gate agent — the core cost-control mechanism.

Runs in cheap text/image space. Scores narrative craft across 6 dimensions:
- narrative_score: overall story quality
- consistency_score: visual identity match from Qwen-VL scores
- hook_score: does shot 0 grab in 3 seconds
- escalation_score: do stakes rise across shots
- cliffhanger_score: is the final shot genuinely unresolved
- subtext_score: show-don't-tell quality (no bald exposition)

Gate rule: ALL scores must reach threshold. Weak hook or flat ending forces
a rewrite even if the narrative average passes — these are the two most
critical moments in the duanju format.
"""
from __future__ import annotations

import json

from ..budget import BudgetLedger
from .. import config
from ..clients.qwen import QwenClient
from ..state import CriticReport, ShowState

CRITIC_SYSTEM = """You are a senior story editor and visual quality director for
Chinese short-drama (duanju). You evaluate scripts and storyboard keyframes
for narrative craft and visual consistency. You are rigorous — only pass
work that is genuinely strong. Output is always valid JSON."""

CRITIC_PROMPT = """Evaluate this episode for the Qwen Cloud AI Showrunner hackathon.

Genre: {genre}
Logline: {logline}
Central conflict: {central_conflict}
Stakes: {stakes}
Hook (shot 0 intent): {hook}
Visual motif: {visual_motif}

Script:
{script}

Shot list ({n_shots} shots):
{shot_list}

Keyframe VL scores (identity match, 0-10 each):
{vl_scores}

Score on SIX dimensions (0-10 each):

1. narrative_score: overall story quality, emotional impact, pacing, character arc.

2. consistency_score: average VL identity score adjusted for outliers.
   If any shot scored < 7 that should significantly lower this score.

3. hook_score: does shot 0 grab the viewer in under 3 seconds?
   10 = immediate visual/verbal shock that demands attention.
   5 = generic opening with no urgency.
   1 = exposition dump or slow setup.

4. escalation_score: do stakes visibly rise from shot 2 through shot 5?
   10 = each confrontation shot increases pressure or reveals new information.
   5 = some escalation but with flat patches.
   1 = stakes stay constant or decrease.

5. cliffhanger_score: is the final shot (shot {last_shot}) genuinely unresolved?
   10 = burning question left open, viewer must watch next episode.
   5 = partial resolution with one dangling thread.
   1 = conflict resolved, story complete — fails the duanju format.

6. subtext_score: does narration show-not-tell emotion?
   10 = all emotion implied through imagery/action; zero bald statements.
   5 = mix of subtext and on-the-nose lines.
   1 = heavy exposition ("I felt devastated", "I couldn't believe it").

Pass threshold: ALL six scores >= {threshold}.
CRITICAL GATE: if hook_score < {threshold} OR cliffhanger_score < {threshold},
passed MUST be false regardless of other scores.

Return JSON:
{{
  "narrative_score": <float>,
  "consistency_score": <float>,
  "hook_score": <float>,
  "escalation_score": <float>,
  "cliffhanger_score": <float>,
  "subtext_score": <float>,
  "passed": <bool>,
  "notes": "specific actionable feedback naming the weakest dimension(s), empty string if passed"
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
    last_shot = len(state.shots) - 1

    raw = qwen.chat(
        CRITIC_PROMPT.format(
            genre=state.genre,
            logline=state.logline,
            central_conflict=state.central_conflict or "(not specified)",
            stakes=state.stakes or "(not specified)",
            hook=state.hook or "(not specified)",
            visual_motif=state.visual_motif or "(not specified)",
            script=state.script,
            n_shots=len(state.shots),
            last_shot=last_shot,
            shot_list=shot_list_str,
            vl_scores=vl_scores_str,
            threshold=config.CRITIC_SCORE_THRESHOLD,
        ),
        model=config.text_model(config.Tier.FINAL),
        system=CRITIC_SYSTEM,
        json_mode=True,
    )
    data = json.loads(raw) if isinstance(raw, str) else raw

    hook_score = float(data.get("hook_score", 0))
    cliffhanger_score = float(data.get("cliffhanger_score", 0))
    threshold = config.CRITIC_SCORE_THRESHOLD

    # Enforce the critical gate: weak hook or flat ending overrides passed=True
    passed = bool(data.get("passed", False))
    if hook_score < threshold or cliffhanger_score < threshold:
        passed = False

    report = CriticReport(
        passed=passed,
        narrative_score=float(data.get("narrative_score", 0)),
        consistency_score=float(data.get("consistency_score", 0)),
        hook_score=hook_score,
        escalation_score=float(data.get("escalation_score", 0)),
        cliffhanger_score=cliffhanger_score,
        subtext_score=float(data.get("subtext_score", 0)),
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
        return False
    return True
