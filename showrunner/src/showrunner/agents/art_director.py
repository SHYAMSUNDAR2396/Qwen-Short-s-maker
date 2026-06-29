"""Art-Director agent — locks character identity, then generates per-shot keyframes.

Step 1: Generate 5 candidate reference images → Qwen-VL picks the best.
Step 2: Qwen-Image-Edit places the locked character into each shot's scene.
Step 3: Qwen-VL scores each keyframe (identity match vs reference, 0-10).
        Any keyframe scoring < 7 is regenerated (up to 2 retries).

Everything runs in image space BEFORE any video spend.
"""
from __future__ import annotations

from ..budget import BudgetLedger
from .. import config
from ..clients.qwen import QwenClient
from ..clients.qwen_image import QwenImageClient
from ..state import Shot, ShowState

REF_SELECT_PROMPT = (
    "This is a candidate reference image for a character described as: {desc}. "
    "Score how well this image matches the description on visual fidelity, "
    "distinctiveness, and cinematic quality (0-10). "
    "Reply as JSON {{match, score, notes}}."
)

KF_CHECK_PROMPT = (
    "Compare this keyframe image to the character reference. "
    "The character should be: {desc}. "
    "Score visual identity match (0-10) — same face/outfit/style? "
    "Reply as JSON {{match, score, notes}}."
)


def run(state: ShowState, ledger: BudgetLedger, out_dir: str = "out") -> ShowState:
    """Art-Director agent node."""
    img = QwenImageClient(ledger, out_dir=out_dir)
    qwen = QwenClient(ledger)
    char = state.character
    if not char:
        return state

    # ── Step 1: Generate 5 ref candidates, VL picks best ────────────────────
    if not char.ref_image:
        candidates = img.generate_reference_candidates(
            char.name,
            f"{char.name}: {char.description}",
            n=5,
        )
        best_ref, best_score = candidates[0], -1.0
        for c in candidates:
            result = qwen.vl_check(
                c, REF_SELECT_PROMPT.format(desc=char.description)
            )
            score = float(result.get("score", 0))
            if score > best_score:
                best_ref, best_score = c, score

        char = char.model_copy(update={
            "ref_image": best_ref,
            "ref_candidates": candidates,
        })
        state = state.model_copy(update={"character": char})

    # ── Step 2+3: Keyframe per shot with VL QA ───────────────────────────────
    updated_shots: list[Shot] = []
    for shot in state.shots:
        kf = _make_keyframe_with_qa(
            img, qwen, shot, char, out_dir=out_dir
        )
        updated_shots.append(kf)

    return state.model_copy(update={"shots": updated_shots, "character": char})


def _make_keyframe_with_qa(
    img: QwenImageClient,
    qwen: QwenClient,
    shot: Shot,
    char,
    out_dir: str,
    max_retries: int = 2,
) -> Shot:
    """Generate a keyframe for one shot; retry if VL score < 7."""
    ref = char.ref_image
    scene_prompt = (
        f"{char.name} ({char.description}), {shot.shot_type} shot, "
        f"{shot.camera} camera, {shot.action}"
    )
    for attempt in range(max_retries + 1):
        kf = img.edit_keyframe(
            ref, scene_prompt,
            shot_index=shot.index,
            size=config.FINAL_SIZE,   # always generate keyframes at 1080p
        )
        result = qwen.vl_check(kf, KF_CHECK_PROMPT.format(desc=char.description))
        score = float(result.get("score", 0))
        if score >= 7.0 or attempt == max_retries:
            return shot.model_copy(update={"keyframe": kf, "vl_score": score})
        # Score too low — retry with a more explicit prompt
        scene_prompt = (
            f"IMPORTANT: preserve exact face/outfit of {char.name}: {char.description}. "
            + scene_prompt
        )
    return shot  # unreachable but mypy-safe
