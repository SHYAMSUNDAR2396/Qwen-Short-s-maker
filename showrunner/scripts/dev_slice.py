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


def main() -> str:
    OUT.mkdir(exist_ok=True)
    ledger = BudgetLedger(cap_usd=10.0)
    img = QwenImageClient(ledger, out_dir=str(OUT))
    wan = WanClient(ledger, out_dir=str(OUT))
    tts = TTSClient(ledger, out_dir=str(OUT))

    print(f"[slice] mode={'MOCK (no spend)' if config.MOCK else 'LIVE'}")

    # ── 1. Lock character reference ──────────────────────────────────────────
    name, desc = CHARACTER
    ref = img.generate_reference(name, f"{name}: {desc}", idx=0)
    print(f"[ref  ] {ref}")

    # ── 2-3. Keyframes + draft clips ─────────────────────────────────────────
    draft_clips: list[str] = []
    for s in SHOTS:
        kf = img.edit_keyframe(ref, f"{name}, {s['action']}, {s['type']} shot",
                               shot_index=s["i"], size=config.FINAL_SIZE)
        ledger.guard(0.015 * 5)  # guard before each video call
        draft = wan.animate(kf, f"{s['action']}, {s['camera']}",
                            shot_index=s["i"], seconds=5,
                            model=config.video_model(config.Tier.DRAFT),
                            size=config.DRAFT_SIZE)
        draft_clips.append(draft)
        print(f"[draft] shot {s['i']} → {draft}")

    # ── 4. Final clips at 1080p + R2V ref ────────────────────────────────────
    final_clips: list[str] = []
    sub_lines: list[tuple[str, float]] = []
    audio_files: list[tuple[str, float]] = []
    offset = 0.0

    for idx, s in enumerate(SHOTS):
        kf = OUT / "keyframes" / f"shot_{s['i']:02d}.png"
        ledger.guard(0.15 * 5)  # guard before each final video call
        clip = wan.animate(str(kf), f"{s['action']}, {s['camera']}",
                           shot_index=s["i"], seconds=5,
                           model=config.video_model(config.Tier.FINAL),
                           size=config.FINAL_SIZE,
                           ref_image=ref)
        audio = tts.speak(s["narration"], shot_index=s["i"], seconds=5)
        final_clips.append(clip)
        sub_lines.append((s["narration"], 5.0))
        audio_files.append((audio, offset))
        offset += 5.0
        print(f"[final] shot {s['i']} → {clip}")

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
