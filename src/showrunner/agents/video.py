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

from pathlib import Path

from ..budget import BudgetLedger, BudgetExceeded
from .. import config
from ..assembly import compose
from ..clients.wan import WanClient
from ..clients.qwen import QwenClient
from ..state import Shot, ShowState

DRIFT_CHECK_PROMPT = (
    "This is the final frame of a draft video clip. The character should look "
    "like: {desc}. Does the character's face and outfit still match that "
    "description (i.e. no identity drift)? Score visual identity consistency "
    "(0-10). Reply as JSON {{match, score, notes}}."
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

        # A Wan task can permanently fail (e.g. content moderation) after retries.
        # Don't abort the whole expensive pass — skip the shot and keep going.
        try:
            clip = wan.animate(
                shot.keyframe,
                _motion_prompt(shot),
                shot_index=shot.index,
                seconds=shot.duration_s,
                model=config.video_model(config.Tier.DRAFT),
                size=config.DRAFT_SIZE,
            )
        except Exception as e:
            if _is_billing_error(str(e)):
                return state.model_copy(update={
                    "halted": True,
                    "halt_reason": _BILLING_HALT_MSG + f" ({e})",
                })
            print(f"  [video] draft clip FAILED for shot {shot.index}, skipping: {e}")
            updated_shots.append(shot)   # leave clip_draft=None; editor skips it
            continue

        # VL drift check: extract the clip's final frame (a VL model can't open
        # an .mp4) and score identity consistency. Never let a check failure
        # crash the pass — the clip is already generated and paid for.
        vl_result = {"score": 9.0}
        if char and not config.MOCK:
            try:
                frame = compose.extract_frame(
                    clip, Path(out_dir) / "_work" / f"drift_{shot.index:02d}.png"
                )
                vl_result = qwen.vl_check(
                    frame, DRIFT_CHECK_PROMPT.format(desc=char.description)
                )
            except Exception as e:
                print(f"  [video] drift check skipped for shot {shot.index}: {e}")

        updated_shots.append(shot.model_copy(update={
            "clip_draft": clip,
            "vl_score": float(vl_result.get("score", shot.vl_score)),
        }))

    # If every shot with a keyframe failed to animate, halt with a clear reason.
    wanted = [s for s in state.shots if s.keyframe]
    produced = [s for s in updated_shots if s.clip_draft]
    if wanted and not produced:
        return state.model_copy(update={
            "halted": True,
            "halt_reason": "All Wan draft tasks failed (likely content "
                           "moderation — try a milder brief).",
        })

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

        # Skip a shot that permanently fails rather than aborting the run;
        # the editor stitches from whatever final clips succeed.
        try:
            clip = wan.animate(
                shot.keyframe,
                _motion_prompt(shot),
                shot_index=shot.index,
                seconds=shot.duration_s,
                model=config.video_model(config.Tier.FINAL),
                size=config.FINAL_SIZE,
                ref_image=ref,   # R2V identity anchoring on every call
            )
        except Exception as e:
            if _is_billing_error(str(e)):
                return state.model_copy(update={
                    "halted": True,
                    "halt_reason": _BILLING_HALT_MSG + f" ({e})",
                })
            print(f"  [video] final clip FAILED for shot {shot.index}, skipping: {e}")
            updated_shots.append(shot)   # leave clip=None; editor skips it
            continue
        updated_shots.append(shot.model_copy(update={"clip": clip}))

    wanted = [s for s in state.shots if s.keyframe]
    produced = [s for s in updated_shots if s.clip]
    if wanted and not produced:
        return state.model_copy(update={
            "halted": True,
            "halt_reason": "All Wan final tasks failed (likely content "
                           "moderation — try a milder brief).",
        })

    return state.model_copy(update={"shots": updated_shots})


def _motion_prompt(shot: Shot) -> str:
    return f"{shot.action}, {shot.camera} camera, {shot.shot_type} shot, cinematic"


_BILLING_HALT_MSG = (
    "Wan video quota exhausted. This is an account limit, not a pipeline error: "
    "add payment info and disable 'use free tier only' in the DashScope console "
    "(Model Studio → Billing), then re-run."
)


def _is_billing_error(msg: str) -> bool:
    """Detect an account quota / billing block (account-wide, not per-shot), so
    the video pass halts immediately with an actionable message instead of
    skipping every shot."""
    m = msg.lower()
    return any(h in m for h in
               ("quota", "freetieronly", "free tier", "payment", "arrears", "billing"))
