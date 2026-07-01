"""ffmpeg-based video assembly: per-clip upscale, concat, audio mux, subtitle
burn. Pure orchestration/assembly glue (kept off the Qwen-API core path).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found; install it (brew install ffmpeg)")
    return exe


def _has_libass() -> bool:
    """Check if this ffmpeg build supports the subtitles= filter (needs libass)."""
    try:
        result = subprocess.run(
            [_ffmpeg(), "-filters"], capture_output=True, text=True
        )
        return " subtitles " in result.stdout
    except Exception:
        return False


def upscale_clip(src: str | Path, dst: str | Path, target: str = "1080x1920") -> str:
    """Upscale a 480p bulk clip to 1080p with lanczos. Interpolative (no new
    detail) but ~free vs native 1080p generation — used for non-hero shots."""
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    w, h = target.replace("*", "x").split("x")
    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(src),
         "-vf", f"scale={w}:{h}:flags=lanczos", "-pix_fmt", "yuv420p", str(dst)],
        check=True, capture_output=True,
    )
    return str(dst)


def extract_frame(clip: str | Path, dst: str | Path, at_seconds: float | None = None) -> str:
    """Extract a single frame from a video clip to a PNG for VL inspection.

    Defaults to a frame near the end of the clip, where identity drift is worst.
    A VL model cannot open an .mp4 as an image, so drift checks must run on a
    frame, not the clip itself."""
    clip, dst = Path(clip), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if at_seconds is None:
        # 0.2s before end-of-file — the last rendered frame.
        seek = ["-sseof", "-0.2"]
    else:
        seek = ["-ss", str(at_seconds)]
    subprocess.run(
        [_ffmpeg(), "-y", *seek, "-i", str(clip),
         "-frames:v", "1", "-q:v", "2", str(dst)],
        check=True, capture_output=True,
    )
    return str(dst)


def _normalize(src: Path, dst: Path, size: str = "1080x1920") -> None:
    """Re-encode a clip to a common size/fps/codec so concat is seamless."""
    w, h = size.replace("*", "x").split("x")
    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(src),
         "-vf", f"scale={w}:{h}:flags=lanczos,setsar=1,fps=24",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(dst)],
        check=True, capture_output=True,
    )


def concat_audio(
    audio_files: list[tuple[str, float]],
    out_path: str | Path,
) -> str:
    """Concatenate per-shot audio into one combined WAV at correct offsets
    using ffmpeg filter_complex adelay + amix."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not audio_files:
        return str(out_path)

    # Build ffmpeg filter: each input delayed to its start offset
    cmd = [_ffmpeg(), "-y"]
    for path, _ in audio_files:
        cmd += ["-i", str(path)]

    delays = [f"[{i}]adelay={int(off * 1000)}|{int(off * 1000)}[a{i}]"
              for i, (_, off) in enumerate(audio_files)]
    mix_inputs = "".join(f"[a{i}]" for i in range(len(audio_files)))
    filter_str = ";".join(delays) + f";{mix_inputs}amix=inputs={len(audio_files)}:dropout_transition=0[out]"

    cmd += ["-filter_complex", filter_str, "-map", "[out]", str(out_path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return str(out_path)


def stitch(
    clips: list[str],
    out_path: str | Path,
    *,
    srt: str | None = None,
    audio: str | None = None,
    size: str = "1080x1920",
    work_dir: str | Path = "out/_work",
) -> str:
    """Concatenate clips (normalized to a common format), optionally burn an SRT
    and mux an audio track. Returns the final MP4 path."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)

    norm: list[Path] = []
    for i, c in enumerate(clips):
        n = work / f"norm_{i:02d}.mp4"
        _normalize(Path(c), n, size)
        norm.append(n)

    concat_list = work / "concat.txt"
    # ffmpeg concat format: single-quote paths, escape embedded apostrophes as '\''
    def _ffmpeg_esc(path: Path) -> str:
        return str(path.resolve()).replace("'", "'\\''")

    concat_list.write_text("".join(f"file '{_ffmpeg_esc(p)}'\n" for p in norm))

    stitched = work / "stitched.mp4"
    subprocess.run(
        [_ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c", "copy", str(stitched)],
        check=True, capture_output=True,
    )

    cmd = [_ffmpeg(), "-y", "-i", str(stitched)]
    if audio:
        cmd += ["-i", str(audio)]
    if srt:
        cmd += ["-i", str(srt)]

    n_inputs = 1 + (1 if audio else 0) + (1 if srt else 0)
    srt_idx = (1 if audio else 0) + 1 if srt else None

    if srt and _has_libass():
        # Burn subtitles into the video stream (requires libass).
        srt_esc = str(Path(srt).resolve()).replace("'", "'\\''")
        vf = (f"subtitles='{srt_esc}'"
              ":force_style='Fontsize=16,PrimaryColour=&H00FFFFFF,"
              "Outline=1,Shadow=1,Alignment=2,MarginV=60'")
        cmd += ["-vf", vf]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        if audio:
            cmd += ["-c:a", "aac", "-shortest", "-map", "0:v:0", "-map", "1:a:0"]
        else:
            cmd += ["-map", "0:v:0"]
    else:
        # Soft subtitle fallback: embed SRT as a mov_text track.
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        cmd += ["-map", "0:v:0"]
        if audio:
            cmd += ["-c:a", "aac", "-shortest", "-map", "1:a:0"]
        if srt and srt_idx is not None:
            cmd += [f"-map", f"{srt_idx}:s:0", "-c:s", "mov_text"]

    cmd += [str(out_path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return str(out_path)
