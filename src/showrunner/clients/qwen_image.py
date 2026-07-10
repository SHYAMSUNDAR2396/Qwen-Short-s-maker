"""Qwen-Image (locked character reference) + Qwen-Image-Edit (per-shot keyframes).

Identity is decided here, in cheap image space, BEFORE any video spend.
Art-Director generates 5 candidate references, Qwen-VL picks the best,
then Qwen-Image-Edit places the locked character into each shot's pose/scene.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .. import config
from ..budget import BudgetLedger
from . import _genblaze, _mockmedia


class QwenImageClient:
    def __init__(self, ledger: Optional[BudgetLedger] = None, out_dir: str = "out"):
        self.ledger = ledger
        self.out_dir = Path(out_dir)

    # ── Character reference generation ──────────────────────────────────────

    def generate_reference(self, character: str, prompt: str, idx: int = 0) -> str:
        """Qwen-Image: create one locked character reference image."""
        path = self.out_dir / "refs" / f"{_slug(character)}_{idx:02d}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        if config.MOCK:
            _mockmedia.make_keyframe(path, f"REF {character}", config.SIZE_1080P.replace("*", "x"), idx)
        else:
            _genblaze.generate_image(prompt, out_path=str(path), model=config.IMAGE_MODEL)
        if self.ledger:
            self.ledger.charge_image(config.IMAGE_MODEL)
        return str(path)

    def generate_reference_candidates(
        self, character: str, prompt: str, n: int = 5
    ) -> list[str]:
        """Generate n candidate reference images; Art-Director picks the best."""
        return [self.generate_reference(character, prompt, idx=i) for i in range(n)]

    # ── Per-shot keyframe (identity-preserving) ──────────────────────────────

    def edit_keyframe(
        self, ref_image: str, scene_prompt: str, *, shot_index: int, size: str
    ) -> str:
        """Qwen-Image-Edit: place the locked character into a specific shot,
        preserving identity across frames."""
        path = self.out_dir / "keyframes" / f"shot_{shot_index:02d}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        if config.MOCK:
            _mockmedia.make_keyframe(path, f"KF {shot_index}", size.replace("*", "x"), shot_index)
        else:
            _genblaze.generate_image(
                scene_prompt, out_path=str(path), model=config.IMAGE_EDIT_MODEL, input_image=ref_image
            )
        if self.ledger:
            self.ledger.charge_image(config.IMAGE_EDIT_MODEL)
        return str(path)


# ── Helpers ──────────────────────────────────────────────────────────────────

def _slug(name: str) -> str:
    return name.lower().replace(" ", "_")
