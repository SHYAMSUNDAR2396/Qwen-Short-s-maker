"""Phase 1 vertical slice — cheapest end-to-end integration proof.

Hardcoded 1-character monologue episode:
  1. Lock character ref (Qwen-Image ×1, no VL candidate loop for speed)
  2. Per-shot keyframes (Qwen-Image-Edit ×3)
  3. Draft clips: wan2.2-i2v-flash @480p ×3   (~$0.60 if live)
  4. Final clips: wan2.6-i2v @1080p ×3 + R2V  (~$6.00 if live)
  5. CosyVoice TTS per narration line
  6. ffmpeg stitch + burned subtitles → 9:16 1080p MP4

Runs in MOCK mode by default (no spend, no API keys needed):
    SHOWRUNNER_MOCK=1 python scripts/dev_slice.py

Live mode (requires DASHSCOPE_API_KEY):
    SHOWRUNNER_MOCK=0 python scripts/dev_slice.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from showrunner import config                          # noqa: E402
from showrunner.assembly import compose, subtitles     # noqa: E402
from showrunner.budget import BudgetLedger             # noqa: E402
from showrunner.clients.qwen_image import QwenImageClient  # noqa: E402
from showrunner.clients.tts import TTSClient           # noqa: E402
from showrunner.clients.wan import WanClient           # noqa: E402

OUT = ROOT / "out"

# One-character monologue: revenge drama, 3 shots (slice; full episode = 6-8)
CHARACTER = ("Lin Wan", "sharp-eyed young woman in a crimson qipao, jade earrings, determined expression")
SHOTS = [
    {"i": 0, "type": "wide",     "camera": "slow push-in",
     "action": "Lin Wan enters a grand gala hall",
     "narration": "So you thought I was gone for good."},
    {"i": 1, "type": "close-up", "camera": "static",
     "action": "she locks eyes with her betrayer across the room",
     "narration": "Three years. I remember every name."},
    {"i": 2, "type": "medium",   "camera": "slow pull-out",
     "action": "she sets a sealed folder on the table and turns away",
     "narration": "Now it's your turn to lose everything."},
]


def _done(path) -> bool:
    """True if an asset already exists on disk (non-empty) — reuse it, don't re-pay.
    Set FRESH=1 to force regeneration of everything."""
    import os
    if os.getenv("FRESH") == "1":
        return False
    p = Path(path)
    return p.exists() and p.stat().st_size > 0


def main() -> str:
    OUT.mkdir(exist_ok=True)
    ledger = BudgetLedger(cap_usd=10.0)
    img = QwenImageClient(ledger, out_dir=str(OUT))
    wan = WanClient(ledger, out_dir=str(OUT))
    tts = TTSClient(ledger, out_dir=str(OUT))

    mode = "MOCK (no spend)" if config.MOCK else "LIVE"
    import os
    resume = "" if os.getenv("FRESH") == "1" else "  [resume: reusing existing files]"
    print(f"[slice] mode={mode}{resume}")

    # ── 1. Lock character reference (reuse if present) ───────────────────────
    name, desc = CHARACTER
    ref_path = OUT / "refs" / f"lin_wan_00.png"
    if _done(ref_path):
        ref = str(ref_path)
        print(f"[ref  ] reuse {ref}")
    else:
        ref = img.generate_reference(name, f"{name}: {desc}", idx=0)
        print(f"[ref  ] {ref}")

    # ── 2. Keyframe → final clip → voiceover, per shot (each step resumable) ──
    # NOTE: the full pipeline also does a 480p draft pass for VL drift-checks;
    # the slice stitches only finals, so drafts are skipped here to save spend.
    final_clips: list[str] = []
    sub_lines: list[tuple[str, float]] = []
    audio_files: list[tuple[str, float]] = []
    offset = 0.0

    for s in SHOTS:
        kf_path = OUT / "keyframes" / f"shot_{s['i']:02d}.png"
        if _done(kf_path):
            kf = str(kf_path)
            print(f"[kf   ] reuse shot {s['i']} → {kf}")
        else:
            kf = img.edit_keyframe(ref, f"{name}, {s['action']}, {s['type']} shot",
                                   shot_index=s["i"], size=config.FINAL_SIZE)
            print(f"[kf   ] shot {s['i']} → {kf}")

        clip_path = OUT / "clips" / f"shot_{s['i']:02d}.mp4"
        if _done(clip_path):
            clip = str(clip_path)
            print(f"[final] reuse shot {s['i']} → {clip}")
        else:
            ledger.guard(0.15 * 5)  # guard before each final video call
            clip = wan.animate(kf, f"{s['action']}, {s['camera']}",
                               shot_index=s["i"], seconds=5,
                               model=config.video_model(config.Tier.FINAL),
                               size=config.FINAL_SIZE,
                               ref_image=ref)
            print(f"[final] shot {s['i']} → {clip}")

        audio_path = OUT / "audio" / f"shot_{s['i']:02d}.wav"
        if _done(audio_path):
            audio = str(audio_path)
        else:
            audio = tts.speak(s["narration"], shot_index=s["i"], seconds=5)

        final_clips.append(clip)
        sub_lines.append((s["narration"], 5.0))
        audio_files.append((audio, offset))
        offset += 5.0

    # ── 5-6. Stitch ──────────────────────────────────────────────────────────
    srt = subtitles.build_srt(sub_lines, OUT / "episode.srt")
    combined_audio = str(compose.concat_audio(audio_files, OUT / "audio_combined.wav"))
    final_mp4 = compose.stitch(final_clips, OUT / "episode.mp4",
                                srt=srt, audio=combined_audio,
                                size="1080x1920",
                                work_dir=str(OUT / "_work"))

    print(f"\n[done ] {final_mp4}")
    print("[budget]")
    print(ledger.summary())
    return final_mp4


if __name__ == "__main__":
    main()
