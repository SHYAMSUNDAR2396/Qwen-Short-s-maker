"""Background music for episodes — ducked under the voiceover.

Two sources, in priority order:
  1. A genre-matched royalty-free track dropped into config.MUSIC_DIR
     (e.g. assets/music/revenge.mp3, assets/music/comedy.mp3).
  2. A synthesized ambient bed (ffmpeg lavfi sine pad) so the feature always
     works even with no music files shipped — no copyrighted audio required.

Failures are non-fatal: the Editor falls back to voice-only if anything here
raises, so a missing music dir/ffmpeg filter never blocks an episode.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .. import config


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found; install it (brew install ffmpeg)")
    return exe


def pick_music(genre: str) -> str | None:
    """Return a genre-matched track path from MUSIC_DIR, or None if absent."""
    music_dir = Path(config.MUSIC_DIR)
    if not music_dir.is_dir():
        return None
    slug = genre.lower().replace(" ", "_").replace("/", "_")
    for ext in ("mp3", "wav", "m4a"):
        candidate = music_dir / f"{slug}.{ext}"
        if candidate.exists():
            return str(candidate)
    # Fall back to any track in the dir so a genre miss still gets music.
    tracks = sorted(music_dir.glob("*.mp3")) + sorted(music_dir.glob("*.wav"))
    return str(tracks[0]) if tracks else None


def synth_bed(duration_s: float, out: str | Path) -> str:
    """Generate a soft, low ambient pad via ffmpeg lavfi — no external assets."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Two detuned sine layers + gentle tremolo, quiet and unobtrusive.
    filt = (
        "sine=frequency=110:duration={d}[a];"
        "sine=frequency=164.81:duration={d}[b];"
        "[a][b]amix=inputs=2:duration=longest,"
        "tremolo=f=0.15:d=0.3,volume=0.5"
    ).format(d=duration_s)
    subprocess.run(
        [_ffmpeg(), "-y", "-filter_complex", filt, "-t", str(duration_s), str(out)],
        check=True, capture_output=True,
    )
    return str(out)


def mix_music(
    voice_audio: str | Path,
    out: str | Path,
    *,
    genre: str = "",
    duration_s: float | None = None,
    volume: float = config.MUSIC_VOLUME,
) -> str:
    """Underlay music beneath the voice track. Returns the mixed audio path.

    Music is looped to cover the episode and ducked to `volume` so narration
    stays clearly audible. Raises on failure; callers should catch and fall
    back to voice-only (see editor.run)."""
    voice_audio = Path(voice_audio)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    if duration_s is None:
        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(voice_audio)],
            capture_output=True, text=True,
        )
        duration_s = float(probe.stdout.strip() or 5.0)

    music_path = pick_music(genre)
    work_bed = out.with_name(out.stem + "_bed.wav")
    if music_path:
        # Loop the track to at least cover the episode, then trim to length.
        subprocess.run(
            [_ffmpeg(), "-y", "-stream_loop", "-1", "-i", music_path,
             "-t", str(duration_s), "-ac", "2", "-ar", "24000", str(work_bed)],
            check=True, capture_output=True,
        )
    else:
        synth_bed(duration_s, work_bed)

    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(voice_audio), "-i", str(work_bed),
         "-filter_complex",
         f"[1:a]volume={volume}[music];[0:a][music]amix=inputs=2:duration=first:dropout_transition=0",
         "-ar", "24000", str(out)],
        check=True, capture_output=True,
    )
    return str(out)
