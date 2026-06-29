"""CosyVoice / Qwen3-TTS voiceover client. Billed per input character.

A dedicated TTS track (vs Wan native audio) gives more alignment control and
supports the keyframe-anchored silent-video path (silent video is cheaper).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import httpx

from .. import config
from ..budget import BudgetLedger
from . import _mockmedia


class TTSClient:
    def __init__(self, ledger: Optional[BudgetLedger] = None, out_dir: str = "out"):
        self.ledger = ledger
        self.out_dir = Path(out_dir)

    def speak(
        self,
        text: str,
        *,
        shot_index: int,
        seconds: int = 5,
        model: str = config.TTS_MODEL,
        voice: str = "longxiaochun",   # CosyVoice default voice
    ) -> str:
        """Synthesise text to speech. Returns local/OSS path to the audio file."""
        path = self.out_dir / "audio" / f"shot_{shot_index:02d}.wav"
        if config.MOCK:
            _mockmedia.make_audio(path, seconds)
        else:
            self._real_speak(text, path, model, voice)
        if self.ledger and text:
            self.ledger.charge_tts(model, len(text))
        return str(path)

    def _real_speak(self, text: str, path: Path, model: str, voice: str) -> None:
        """CosyVoice streaming synthesis via DashScope REST API."""
        api_key = config.DASHSCOPE_API_KEY
        base = config.DASHSCOPE_REST_BASE

        body = {
            "model": model,
            "input": {"text": text},
            "parameters": {
                "voice": voice,
                "format": "wav",
                "sample_rate": 24000,
            },
        }
        resp = httpx.post(
            f"{base}/services/aigc/text2audio/tts/call",
            json=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        audio_url = data["output"]["audio"]["url"]

        path.parent.mkdir(parents=True, exist_ok=True)
        audio_resp = httpx.get(audio_url, timeout=60)
        audio_resp.raise_for_status()
        path.write_bytes(audio_resp.content)
