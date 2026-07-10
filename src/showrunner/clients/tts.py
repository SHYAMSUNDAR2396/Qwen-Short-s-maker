"""NVIDIA NIM audio voiceover client. Billed per input character."""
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
        """Synthesize via NVIDIA NIM audio."""
        from genblaze_nvidia import NvidiaAudioProvider
        from genblaze import Pipeline, Modality
        path.parent.mkdir(parents=True, exist_ok=True)
        result = (Pipeline("tts")
                  .step(NvidiaAudioProvider(), model=model, prompt=text,
                        modality=Modality.AUDIO, voice=voice)
                  .run(timeout=120))
        result.save(str(path), embed=False)
