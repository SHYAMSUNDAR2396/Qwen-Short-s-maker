"""Helpers to synthesize real, playable placeholder media in MOCK mode.

Uses Pillow to generate labelled keyframe PNGs, and ffmpeg (via lavfi color
source) for video clips. This avoids the drawtext filter which requires
libfreetype and may not be compiled into the local ffmpeg build.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

_RGB = [
    (65, 105, 225),   # royalblue
    (205, 92,  92),   # indianred
    (46,  139, 87),   # seagreen
    (218, 165, 32),   # goldenrod
    (128, 0,   128),  # purple
    (0,   128, 128),  # teal
]

_HEX = ["0x4169E1", "0xCD5C5C", "0x2E8B57", "0xDAA520", "0x800080", "0x008080"]


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH; install it (brew install ffmpeg)")
    return exe


def make_keyframe(path: str | Path, label: str, size: str = "1080x1920", idx: int = 0) -> str:
    """Generate a colored placeholder keyframe PNG with a label using Pillow."""
    from PIL import Image, ImageDraw, ImageFont

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in size.replace("*", "x").split("x"))
    r, g, b = _RGB[idx % len(_RGB)]
    img = Image.new("RGB", (w, h), color=(r, g, b))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 48)
    except Exception:
        font = ImageFont.load_default()
    text = label[:48]
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((w - tw) / 2, (h - th) / 2), text, fill=(255, 255, 255), font=font)
    img.save(str(path))
    return str(path)


def make_clip(path: str | Path, label: str, seconds: int, size: str = "720x1280",
              idx: int = 0) -> str:
    """Generate a solid-color placeholder video clip without drawtext."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    color_hex = _HEX[idx % len(_HEX)]
    w, h = size.replace("*", "x").split("x")
    subprocess.run(
        [_ffmpeg(), "-y", "-f", "lavfi",
         "-i", f"color=c={color_hex}:s={w}x{h}:d={seconds}:r=24",
         "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True,
    )
    return str(path)


def make_audio(path: str | Path, seconds: int) -> str:
    """Generate a short silent audio track for a TTS line."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [_ffmpeg(), "-y", "-f", "lavfi", "-i",
         f"anullsrc=r=24000:cl=mono", "-t", str(seconds), str(path)],
        check=True, capture_output=True,
    )
    return str(path)
