"""CosyVoice voiceover client. Billed per input character.

CosyVoice is a WebSocket-only service on DashScope (no synchronous HTTP REST —
an HTTP POST returns "url error"). We use the official `dashscope` SDK, whose
`tts_v2.SpeechSynthesizer.call(text)` manages the WebSocket and returns the full
audio as bytes synchronously.

Note: cosyvoice-v3 has its own voice roster; v2 names like "longxiaochun" are
rejected with engine error 418. Use v3 voices such as "longanyang".
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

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
        voice: str = config.TTS_VOICE,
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
        """CosyVoice synthesis via the dashscope SDK (WebSocket under the hood)."""
        import dashscope
        from dashscope.audio.tts_v2 import AudioFormat, SpeechSynthesizer

        dashscope.api_key = config.DASHSCOPE_API_KEY
        dashscope.base_websocket_api_url = config.DASHSCOPE_WS_URL

        synth = SpeechSynthesizer(
            model=model,
            voice=voice,
            format=AudioFormat.WAV_24000HZ_MONO_16BIT,
        )
        audio = synth.call(text)
        if not audio:
            raise RuntimeError(
                f"CosyVoice returned no audio for voice={voice!r} model={model!r} "
                f"(request_id={synth.get_last_request_id()}). "
                "Check the voice is valid for this model version."
            )

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
