"""Subtitle generation + burn-in. Burned subtitles are critical for duanju.

Builds an SRT from the per-shot dialogue and clip durations (the timings are
known from the shot list, so no ASR is needed for our own generated dialogue;
whisper/ffsubsync remain an option for aligning to TTS audio later).
"""
from __future__ import annotations

from pathlib import Path


def _ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(lines: list[tuple[str, float]], path: str | Path) -> str:
    """lines = [(dialogue, duration_s), ...] in playback order."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out: list[str] = []
    t = 0.0
    for i, (text, dur) in enumerate(lines, start=1):
        if not text.strip():
            t += dur
            continue
        out.append(str(i))
        out.append(f"{_ts(t)} --> {_ts(t + dur)}")
        out.append(text.strip())
        out.append("")
        t += dur
    path.write_text("\n".join(out), encoding="utf-8")
    return str(path)
