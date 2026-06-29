"""Wan image-to-video client — the expensive stage.

Wan bills per second of *successfully* generated video (pay-for-success: failed
tasks aren't charged), via async create-task -> poll.

Draft pass  → wan2.2-i2v-flash @480p  (~$0.015/s, all 8 clips = ~$0.60)
Final pass  → wan2.6-i2v        @1080p (~$0.15/s,  all 8 clips = ~$6.00) + R2V ref
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

import httpx

from .. import config
from ..budget import BudgetLedger
from . import _mockmedia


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
            self._real_animate(keyframe, prompt, path, model, size, seconds, ref_image)

        if self.ledger:
            self.ledger.charge_video(model, _price_key(model, res), seconds)
        return str(path)

    def _real_animate(
        self, keyframe: str, prompt: str, path: Path, model: str,
        size: str, seconds: int, ref_image: Optional[str]
    ) -> None:
        """Async create-task -> poll -> download via DashScope REST API."""
        api_key = config.DASHSCOPE_API_KEY
        base = config.DASHSCOPE_REST_BASE
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",
        }

        # Build request body; include reference image for R2V when provided.
        body: dict = {
            "model": model,
            "input": {
                "image_url": _to_url(keyframe),
                "prompt": prompt,
            },
            "parameters": {
                "size": size,
                "duration": seconds,
            },
        }
        if ref_image:
            body["input"]["ref_image_url"] = _to_url(ref_image)

        resp = httpx.post(
            f"{base}/services/aigc/video-generation/video-synthesis",
            json=body, headers=headers, timeout=30,
        )
        resp.raise_for_status()
        task_id = resp.json()["output"]["task_id"]

        # Poll until SUCCEEDED or FAILED.
        for _ in range(120):
            time.sleep(5)
            poll = httpx.get(f"{base}/tasks/{task_id}", headers=headers, timeout=15)
            poll.raise_for_status()
            data = poll.json()["output"]
            status = data.get("task_status", "")
            if status == "SUCCEEDED":
                video_url = data["video_url"]
                break
            if status in ("FAILED", "CANCELED"):
                raise RuntimeError(f"Wan task {task_id} {status}: {data.get('message')}")
        else:
            raise TimeoutError(f"Wan task {task_id} timed out after 10 minutes")

        # Download the video to the local path.
        path.parent.mkdir(parents=True, exist_ok=True)
        with httpx.stream("GET", video_url, timeout=120) as r:
            r.raise_for_status()
            path.write_bytes(r.read())


def _price_key(model: str, res: str) -> str:
    table = config.PRICES.get(model, {})
    if res in table:
        return res
    return next(iter(table), res)


def _to_url(path_or_url: str) -> str:
    """Return as-is if already a URL; otherwise convert local path to file URI."""
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    return Path(path_or_url).resolve().as_uri()
