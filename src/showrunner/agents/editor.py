"""Editor agent — stitches final clips into the deliverable MP4.

ffmpeg/MoviePy worker (assembly glue, not core Qwen generation):
  1. Normalize all clips to 1080×1920 @ 24fps h264
  2. Concatenate in shot order
  3. Burn SRT subtitles (drawtext fallback to subs filter)
  4. Mux per-shot TTS audio tracks into a single combined track
  5. Output final 9:16 1080p MP4
"""
from __future__ import annotations

from pathlib import Path

from .. import config
from ..budget import BudgetLedger
from ..assembly import compose, music, subtitles
from ..state import ShowState


def run(
    state: ShowState,
    ledger: BudgetLedger,
    out_dir: str = "out",
) -> ShowState:
    """Editor agent node. Produces the final MP4."""
    out = Path(out_dir)

    # Collect final clips and build subtitle + audio lists
    clips: list[str] = []
    sub_lines: list[tuple[str, float]] = []
    audio_files: list[tuple[str, float]] = []   # (path, offset_seconds)
    offset = 0.0

    for shot in state.shots:
        clip_path = shot.clip  # final 1080p clip
        if not clip_path:
            continue
        clips.append(clip_path)
        sub_lines.append((shot.narration, float(shot.duration_s)))
        if shot.audio:
            audio_files.append((shot.audio, offset))
        offset += shot.duration_s

    if not clips:
        return state.model_copy(update={
            "halted": True,
            "halt_reason": "Editor: no final clips to stitch",
        })

    srt_path = subtitles.build_srt(sub_lines, out / "episode.srt")

    # Concat individual TTS files into one combined audio track
    combined_audio: str | None = None
    if audio_files:
        combined_audio = str(compose.concat_audio(audio_files, out / "audio_combined.wav"))

    # Underlay background music, ducked beneath the voiceover. Best-effort:
    # any failure (no ffmpeg filter, bad music dir) falls back to voice-only
    # rather than blocking the episode.
    if combined_audio and config.ADD_MUSIC:
        try:
            combined_audio = music.mix_music(
                combined_audio, out / "audio_scored.wav",
                genre=state.genre, duration_s=float(offset),
            )
        except Exception as e:
            print(f"  [editor] music mix skipped: {e}")

    final = compose.stitch(
        clips,
        out / "episode.mp4",
        srt=srt_path,
        audio=combined_audio,
        size="1080x1920",
        work_dir=str(out / "_work"),
    )

    return state.model_copy(update={"final_video": final})
