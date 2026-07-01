"""Voiceover agent — CosyVoice TTS per narration line.

One audio file per shot, aligned to clip duration. Billed per input character
($0.13/10k chars for cosyvoice-v3-flash — pennies per line).
"""
from __future__ import annotations

from ..budget import BudgetLedger
from .. import config
from ..clients.tts import TTSClient
from ..state import Shot, ShowState


def run(state: ShowState, ledger: BudgetLedger, out_dir: str = "out") -> ShowState:
    """Voiceover agent node. Synthesises narration for all shots."""
    tts = TTSClient(ledger, out_dir=out_dir)
    char = state.character
    voice = config.TTS_VOICE  # cosyvoice-v3 voice; swap for voice cloning later

    updated_shots: list[Shot] = []
    for shot in state.shots:
        if not shot.narration.strip():
            updated_shots.append(shot)
            continue
        audio = tts.speak(
            shot.narration,
            shot_index=shot.index,
            seconds=shot.duration_s,
            voice=voice,
        )
        updated_shots.append(shot.model_copy(update={"audio": audio}))

    return state.model_copy(update={"shots": updated_shots})
