"""Qwen-Image (locked character reference) + Qwen-Image-Edit (per-shot keyframes).

Identity is decided here, in cheap image space, BEFORE any video spend.
Art-Director generates 5 candidate references, Qwen-VL picks the best,
then Qwen-Image-Edit places the locked character into each shot's pose/scene.
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path
from typing import Optional

import httpx

from .. import config
from ..budget import BudgetLedger
from . import _mockmedia


class QwenImageClient:
    def __init__(self, ledger: Optional[BudgetLedger] = None, out_dir: str = "out"):
        self.ledger = ledger
        self.out_dir = Path(out_dir)

    # ── Character reference generation ──────────────────────────────────────

    def generate_reference(self, character: str, prompt: str, idx: int = 0) -> str:
        """Qwen-Image: create one locked character reference image."""
        path = self.out_dir / "refs" / f"{_slug(character)}_{idx:02d}.png"
        if config.MOCK:
            _mockmedia.make_keyframe(path, f"REF {character}", config.SIZE_1080P.replace("*", "x"), idx)
        else:
            self._real_generate(config.IMAGE_MODEL, prompt, path)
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
        if config.MOCK:
            _mockmedia.make_keyframe(path, f"KF {shot_index}", size.replace("*", "x"), shot_index)
        else:
            self._real_edit(ref_image, scene_prompt, path, size)
        if self.ledger:
            self.ledger.charge_image(config.IMAGE_EDIT_MODEL)
        return str(path)

    # ── Real DashScope calls ──────────────────────────────────────────────────

    def _real_generate(self, model: str, prompt: str, path: Path) -> None:
        """POST to DashScope image synthesis (async task -> poll -> download)."""
        api_key = config.DASHSCOPE_API_KEY
        base = config.DASHSCOPE_REST_BASE
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",
        }
        body = {
            "model": model,
            "input": {"prompt": prompt},
            "parameters": {"size": config.SIZE_1080P, "n": 1},
        }
        resp = httpx.post(
            f"{base}/services/aigc/text2image/image-synthesis",
            json=body, headers=headers, timeout=30,
        )
        _raise_for_status(resp)
        task_id = resp.json()["output"]["task_id"]
        img_url = _poll_image_task(base, task_id, headers)
        _download(img_url, path)

    def _real_edit(self, ref_image: str, prompt: str, path: Path, size: str) -> None:
        """Qwen-Image-Edit — identity-preserving image edit.

        qwen-image-edit is served by the multimodal-generation endpoint with a
        messages-based body and returns synchronously (no async task/poll).
        """
        api_key = config.DASHSCOPE_API_KEY
        base = config.DASHSCOPE_REST_BASE
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": config.IMAGE_EDIT_MODEL,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"image": _to_base64_or_url(ref_image)},
                            {"text": prompt},
                        ],
                    }
                ]
            },
            "parameters": {"size": size, "n": 1},
        }
        resp = httpx.post(
            f"{base}/services/aigc/multimodal-generation/generation",
            json=body, headers=headers, timeout=120,
        )
        _raise_for_status(resp)
        img_url = _extract_image_url(resp.json())
        _download(img_url, path)


# ── Helpers ──────────────────────────────────────────────────────────────────

def _slug(name: str) -> str:
    return name.lower().replace(" ", "_")


def _raise_for_status(resp: httpx.Response) -> None:
    """Like resp.raise_for_status(), but includes DashScope's error body so a
    400/4xx surfaces the actual `code`/`message` instead of a bare status."""
    if resp.is_error:
        raise RuntimeError(
            f"DashScope {resp.status_code} for {resp.request.url}: {resp.text}"
        )


def _extract_image_url(data: dict) -> str:
    """Pull the generated image URL from a multimodal-generation response."""
    try:
        content = data["output"]["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as e:
        raise RuntimeError(f"Unexpected qwen-image-edit response: {data}") from e
    for item in content:
        if isinstance(item, dict) and item.get("image"):
            return item["image"]
    raise RuntimeError(f"No image in qwen-image-edit response: {data}")


def _poll_image_task(base: str, task_id: str, headers: dict, timeout: int = 120) -> str:
    for _ in range(timeout // 5):
        time.sleep(5)
        r = httpx.get(f"{base}/tasks/{task_id}", headers=headers, timeout=15)
        _raise_for_status(r)
        data = r.json()["output"]
        status = data.get("task_status", "")
        if status == "SUCCEEDED":
            return data["results"][0]["url"]
        if status in ("FAILED", "CANCELED"):
            raise RuntimeError(f"Image task {task_id} {status}: {data.get('message')}")
    raise TimeoutError(f"Image task {task_id} timed out")


def _download(url: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    r = httpx.get(url, timeout=60)
    _raise_for_status(r)
    path.write_bytes(r.content)


def _to_base64_or_url(path_or_url: str) -> str:
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    data = Path(path_or_url).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode()
