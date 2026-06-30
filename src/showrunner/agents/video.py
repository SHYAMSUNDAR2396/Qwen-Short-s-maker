"""Video-gen agent — animates approved keyframes into clips.

Two-pass strategy (all 8 clips, same resolution path):
  Draft pass:  wan2.2-i2v-flash @480p  — $0.015/s × 8×5s = ~$0.60 total
               Qwen-VL reviews all draft clips for drift; flags bad shots.
  Final pass:  wan2.6-i2v        @1080p — $0.15/s  × 8×5s = ~$6.00 total
               + R2V reference conditioning on every clip for identity lock.

Only runs AFTER critic gate passes + human approves keyframes.
Budget is guarded before each call (pay-for-success means failed calls = $0).
"""
from __future__ import annotations

from ..budget import BudgetLedger, BudgetExceeded
from .. import config
from ..clients.wan import WanClient
from ..clients.qwen import QwenClient
from ..state import Shot, ShowState

DRIFT_CHECK_PROMPT = (
    "This is a draft video clip frame. The character should look like: {desc}. "
    "Does the character's face/outfit remain consistent throughout? "
    "Score visual identity consistency (0-10). "
    "Reply as JSON {{match, score, notes}}."
)


def run_draft(state: ShowState, ledger: BudgetLedger, out_dir: str = "out") -> ShowState:
    """Draft pass: animate all shots at 480p. Qwen-VL reviews each clip."""
    wan = WanClient(ledger, out_dir=out_dir)
    qwen = QwenClient(ledger)
    char = state.character
    ref = char.ref_image if char else None

    updated_shots: list[Shot] = []
    for shot in state.shots:
        if not shot.keyframe:
            updated_shots.append(shot)
            continue

        est_cost = config.PRICES.get("wan2.2-i2v-flash", {}).get("480p", 0.015) * shot.duration_s
        try:
            ledger.guard(est_cost)
        except BudgetExceeded:
            state = state.model_copy(update={
                "halted": True,
                "halt_reason": f"Budget cap hit before draft clip for shot {shot.index}",
            })
            return state

        clip = wan.animate(
            shot.keyframe,
            _motion_prompt(shot),
            shot_index=shot.index,
            seconds=shot.duration_s,
            model=config.video_model(config.Tier.DRAFT),
            size=config.DRAFT_SIZE,
        )

        # VL drift check on the draft clip
        vl_result = {"score": 9.0}
        if char and not config.MOCK:
            vl_result = qwen.vl_check(
                clip, DRIFT_CHECK_PROMPT.format(desc=char.description)
            )

        updated_shots.append(shot.model_copy(update={
            "clip_draft": clip,
            "vl_score": float(vl_result.get("score", shot.vl_score)),
        }))

    return state.model_copy(update={
        "shots": updated_shots,
        "draft_clips_done": True,
    })


def run_final(state: ShowState, ledger: BudgetLedger, out_dir: str = "out") -> ShowState:
    """Final pass: animate all shots at native 1080p with R2V reference."""
    wan = WanClient(ledger, out_dir=out_dir)
    char = state.character
    ref = char.ref_image if char else None

    updated_shots: list[Shot] = []
    for shot in state.shots:
        if not shot.keyframe:
            updated_shots.append(shot)
            continue

        est_cost = config.PRICES.get("wan2.6-i2v", {}).get("1080p", 0.15) * shot.duration_s
        try:
            ledger.guard(est_cost)
        except BudgetExceeded:
            state = state.model_copy(update={
                "halted": True,
                "halt_reason": f"Budget cap hit before final clip for shot {shot.index}",
            })
            return state

        clip = wan.animate(
            shot.keyframe,
            _motion_prompt(shot),
            shot_index=shot.index,
            seconds=shot.duration_s,
            model=config.video_model(config.Tier.FINAL),
            size=config.FINAL_SIZE,
            ref_image=ref,   # R2V identity anchoring on every call
        )
        updated_shots.append(shot.model_copy(update={"clip": clip}))

    return state.model_copy(update={"shots": updated_shots})


def _motion_prompt(shot: Shot) -> str:
    return f"{shot.action}, {shot.camera} camera, {shot.shot_type} shot, cinematic"
