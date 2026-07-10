"""Wan image-to-video client — the expensive stage.

Wan bills per second of *successfully* generated video (pay-for-success: failed
tasks aren't charged), via async create-task -> poll.

Draft pass  → wan2.2-i2v-flash @480p  (~$0.015/s, all 8 clips = ~$0.60)
Final pass  → wan2.6-i2v        @1080p (~$0.15/s,  all 8 clips = ~$6.00) + R2V ref
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .. import config
from ..budget import BudgetLedger
from . import _genblaze, _mockmedia


class WanClient:
    def __init__(self, ledger: Optional[BudgetLedger] = None, out_dir: str = "out"):
        self.ledger = ledger
        self.out_dir = Path(out_dir)

    def animate(
        self,
        keyframe: str,
        prompt: str,
        *,
        shot_index: int,
        seconds: int,
        model: str,
        size: str,
        ref_image: Optional[str] = None,   # R2V reference for identity anchoring
    ) -> str:
        """Animate a keyframe into a clip. Returns the local/OSS path.

        Charges the ledger only on *success*, mirroring pay-for-success billing.
        """
        path = self.out_dir / "clips" / f"shot_{shot_index:02d}.mp4"
        res = "1080p" if ("1080" in size or "1920" in size) else "480p"

        if config.MOCK:
            _mockmedia.make_clip(path, f"S{shot_index} {res}", seconds,
                                 size.replace("*", "x"), shot_index)
        else:
            # Identity is anchored by the keyframe, which is itself derived
            # from the locked character reference via qwen-image-edit; the
            # NIM video step has no separate reference-image field, so
            # `ref_image` is intentionally unused.
            path.parent.mkdir(parents=True, exist_ok=True)
            _genblaze.animate(prompt, out_path=str(path), model=model,
                              keyframe=keyframe, seconds=seconds, size=size)

        if self.ledger:
            self.ledger.charge_video(model, _price_key(model, res), seconds)
        return str(path)


def _price_key(model: str, res: str) -> str:
    table = config.PRICES.get(model, {})
    if res in table:
        return res
    return next(iter(table), res)
