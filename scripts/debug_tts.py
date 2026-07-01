"""Cheap standalone TTS probe — find the working DashScope TTS API.

Runs OUTSIDE the pipeline so you don't burn Wan/image credits while debugging.
It tries several candidate endpoints/payloads with a tiny input string and
prints the HTTP status + body for each, so we can see exactly which one works.

    SHOWRUNNER_MOCK=0 python scripts/debug_tts.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import httpx
from showrunner import config

API_KEY = config.DASHSCOPE_API_KEY
BASE = config.DASHSCOPE_REST_BASE          # .../api/v1
TEXT = "Three years. I remember every name."

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}


def _try(label: str, url: str, body: dict) -> None:
    print(f"\n=== {label} ===")
    print(f"POST {url}")
    try:
        r = httpx.post(url, json=body, headers=HEADERS, timeout=60)
        print(f"status: {r.status_code}")
        # Print a trimmed body so we can read the code/message.
        text = r.text
        print(f"body  : {text[:600]}")
        if r.status_code == 200:
            print(">>> SUCCESS — this is the working API")
    except Exception as e:
        print(f"error : {e}")


def main() -> None:
    if not API_KEY:
        print("DASHSCOPE_API_KEY not set. `export DASHSCOPE_API_KEY=sk-...`")
        sys.exit(2)
    print(f"Base: {BASE}")

    # Candidate A — current code path: text2audio/tts/call (CosyVoice)
    _try(
        "A cosyvoice-v3-flash @ text2audio/tts/call",
        f"{BASE}/services/aigc/text2audio/tts/call",
        {
            "model": "cosyvoice-v3-flash",
            "input": {"text": TEXT},
            "parameters": {"voice": "longxiaochun", "format": "wav", "sample_rate": 24000},
        },
    )

    # Candidate B — qwen-tts via multimodal-generation (well-documented, sync HTTP)
    _try(
        "B qwen-tts @ multimodal-generation (voice=Cherry)",
        f"{BASE}/services/aigc/multimodal-generation/generation",
        {
            "model": "qwen-tts",
            "input": {"text": TEXT, "voice": "Cherry"},
        },
    )

    # Candidate C — cosyvoice-v3-flash via multimodal-generation
    _try(
        "C cosyvoice-v3-flash @ multimodal-generation",
        f"{BASE}/services/aigc/multimodal-generation/generation",
        {
            "model": "cosyvoice-v3-flash",
            "input": {"text": TEXT, "voice": "longxiaochun"},
        },
    )

    print("\nDone. Whichever printed SUCCESS (status 200) is the API to wire in.")


if __name__ == "__main__":
    main()
