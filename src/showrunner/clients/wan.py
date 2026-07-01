"""Wan image-to-video client — the expensive stage.

Wan bills per second of *successfully* generated video (pay-for-success: failed
tasks aren't charged), via async create-task -> poll.

Draft pass  → wan2.2-i2v-flash @480p  (~$0.015/s, all 8 clips = ~$0.60)
Final pass  → wan2.6-i2v        @1080p (~$0.15/s,  all 8 clips = ~$6.00) + R2V ref
"""
from __future__ import annotations

import base64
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
        """Animate via DashScope, retrying transient Wan failures.

        Wan async GPU jobs intermittently fail server-side; retrying usually
        succeeds and (pay-for-success) costs nothing. Content-moderation and
        other permanent failures are not retried."""
        last_err: Exception | None = None
        for attempt in range(1, config.WAN_MAX_RETRIES + 1):
            try:
                self._animate_once(keyframe, prompt, path, model, size, seconds)
                return
            except RuntimeError as e:
                last_err = e
                retryable = _is_retryable(str(e))
                if attempt < config.WAN_MAX_RETRIES and retryable:
                    wait = config.WAN_RETRY_BACKOFF_S * attempt
                    print(f"  [wan] shot clip attempt {attempt}/{config.WAN_MAX_RETRIES} "
                          f"failed ({e}); retrying in {wait:.0f}s")
                    time.sleep(wait)
                    continue
                raise
        # Unreachable (loop either returns or raises), but keep type-checkers happy.
        raise last_err if last_err else RuntimeError("Wan animate failed")

    def _animate_once(
        self, keyframe: str, prompt: str, path: Path, model: str,
        size: str, seconds: int
    ) -> None:
        """One create-task -> poll -> download attempt via DashScope REST API."""
        api_key = config.DASHSCOPE_API_KEY
        base = config.DASHSCOPE_REST_BASE
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",
        }

        # Wan i2v takes the first-frame image as `img_url` (base64 data URI or a
        # public URL — NOT a file:// path, which the remote service can't read).
        # Identity is anchored by this keyframe, which is itself derived from the
        # locked character reference via qwen-image-edit; the i2v endpoint has no
        # separate reference-image field, so `ref_image` is intentionally unused.
        body: dict = {
            "model": model,
            "input": {
                "img_url": _to_data_uri_or_url(keyframe),
                "prompt": prompt,
            },
            "parameters": {
                "resolution": _resolution(size),
                "duration": seconds,
            },
        }

        resp = httpx.post(
            f"{base}/services/aigc/video-generation/video-synthesis",
            json=body, headers=headers, timeout=30,
        )
        _raise_for_status(resp)
        task_id = resp.json()["output"]["task_id"]

        # Poll until SUCCEEDED or FAILED.
        for _ in range(120):
            time.sleep(5)
            poll = httpx.get(f"{base}/tasks/{task_id}", headers=headers, timeout=15)
            _raise_for_status(poll)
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
            _raise_for_status(r)
            path.write_bytes(r.read())


def _price_key(model: str, res: str) -> str:
    table = config.PRICES.get(model, {})
    if res in table:
        return res
    return next(iter(table), res)


def _raise_for_status(resp: httpx.Response) -> None:
    """Like resp.raise_for_status(), but includes DashScope's error body so a
    4xx surfaces the actual `code`/`message` instead of a bare status."""
    if resp.is_error:
        raise RuntimeError(
            f"DashScope {resp.status_code} for {resp.request.url}: {resp.text}"
        )


# Transient failures worth retrying vs permanent ones (moderation, bad input).
_RETRYABLE_HINTS = ("internal server error", "timeout", "timed out",
                    "throttl", "rate limit", "try again", "502", "503", "504")
_PERMANENT_HINTS = ("content", "policy", "risk", "sensitive", "moderat",
                    "invalid", "illegal", "not exist", "unsupported")


def _is_retryable(msg: str) -> bool:
    """Classify a Wan failure message. Permanent hints (content moderation,
    invalid input) win over retryable ones so we never loop on a hard block."""
    m = msg.lower()
    if any(h in m for h in _PERMANENT_HINTS):
        return False
    return any(h in m for h in _RETRYABLE_HINTS)


def _to_data_uri_or_url(path_or_url: str) -> str:
    """Return public URLs as-is; encode a local image path as a base64 data URI.

    DashScope's remote workers cannot read file:// paths, so local keyframes
    must be inlined as base64 (or uploaded to OSS and passed as an HTTP URL)."""
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    data = Path(path_or_url).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode()


def _resolution(size: str) -> str:
    """Map an internal size string (e.g. '720*1280', '1080*1920') to the Wan
    `resolution` parameter, whose only valid values are '720P' and '1080P'."""
    return "1080P" if ("1080" in size or "1920" in size) else "720P"
