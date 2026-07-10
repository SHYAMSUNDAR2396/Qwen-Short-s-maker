"""Central configuration: model IDs, the cheap-draft vs expensive-final split,
pricing (for the budget ledger), and run mode.

Pricing figures are Singapore/International list rates captured early-mid 2026
from the design analysis. CONFIRM live rates + model IDs in the Model Studio
console before relying on the budget numbers.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum

from dotenv import load_dotenv

load_dotenv()


def _flag(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip() not in ("", "0", "false", "False")


MOCK = _flag("SHOWRUNNER_MOCK", "1")

DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
)
DASHSCOPE_REST_BASE = os.getenv(
    "DASHSCOPE_REST_BASE", "https://dashscope-intl.aliyuncs.com/api/v1"
)

NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
B2_BUCKET = os.getenv("B2_BUCKET", "")
B2_REGION = os.getenv("B2_REGION", "us-west-004")

EPISODE_BUDGET_USD = float(os.getenv("EPISODE_BUDGET_USD", "10"))
# 6-8 clips × 5s — the optimised demo episode format.
MAX_CLIPS = int(os.getenv("MAX_CLIPS", "8"))
CRITIC_SCORE_THRESHOLD = float(os.getenv("CRITIC_SCORE_THRESHOLD", "8.0"))
MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "10"))  # 0 = unlimited

# --- Trend Scout ---------------------------------------------------------
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")
TREND_CACHE_TTL_HOURS = int(os.getenv("TREND_CACHE_TTL_HOURS", "24"))

# --- Trend Scout video frame analysis ------------------------------------
# Number of keyframes to extract from each trending video for VL analysis.
VIDEO_ANALYSIS_FRAMES = int(os.getenv("VIDEO_ANALYSIS_FRAMES", "6"))
# Duration in seconds to download from the start of each video.
VIDEO_ANALYSIS_DURATION_S = int(os.getenv("VIDEO_ANALYSIS_DURATION_S", "30"))


class Tier(str, Enum):
    """Per-stage quality tier. DRAFT is cheap and disposable; FINAL is paid for
    only after the critic loop approves."""

    DRAFT = "draft"
    FINAL = "final"


# --- Text / reasoning models (OpenAI-compatible chat) ---------------------
TEXT_MODELS = {
    Tier.DRAFT: "qwen-2.5-72b-instruct",   # cheap drafts, routing, prompt-expansion
    Tier.FINAL: "qwen-2.5-72b-instruct",    # workhorse for scene writing + critique
}
# Reserved for the final story-bible pass / hardest narrative reasoning:
TEXT_MODEL_MAX = "llama-3.1-405b-instruct"
VL_MODEL = "nemotron-nano-omni-vision"       # storyboard/identity QA on keyframes & clips

# --- Image (keyframes / storyboards) -------------------------------------
IMAGE_MODEL = "qwen-image"          # locked character reference
IMAGE_EDIT_MODEL = "flux.1-kontext-dev"  # fallback if qwen-image-edit not on NIM

# --- Video (the expensive stage) -----------------------------------------
# NIM bills per second of *successfully* generated video (pay-for-success).
VIDEO_MODELS = {
    Tier.DRAFT: "ltx-2-i2v",  # draft workhorse
    Tier.FINAL: "ltx-2-i2v",        # final
}
# Async Wan GPU jobs intermittently fail server-side ("Internal server error");
# a retry usually succeeds. Pay-for-success means failed tasks are not charged,
# so retrying is free. Content-moderation blocks are NOT retried (see wan.py).
WAN_MAX_RETRIES = int(os.getenv("WAN_MAX_RETRIES", "3"))
WAN_RETRY_BACKOFF_S = float(os.getenv("WAN_RETRY_BACKOFF_S", "10"))

# --- Music / SFX ----------------------------------------------------------
# Background music is mixed under the voiceover in the Editor. Drop royalty-free
# tracks named by genre into MUSIC_DIR (e.g. assets/music/revenge.mp3); if none
# match, a soft synthesized bed is generated so the feature always works.
ADD_MUSIC = os.getenv("SHOWRUNNER_MUSIC", "1") != "0"
MUSIC_DIR = os.getenv("MUSIC_DIR", "assets/music")
MUSIC_VOLUME = float(os.getenv("MUSIC_VOLUME", "0.16"))

# --- TTS ------------------------------------------------------------------
TTS_MODEL = "fugatto"   # falls back to local Piper in tts.py if unavailable
# cosyvoice-v3 uses its own voice roster (NOT the v2 "*_v2" names). "longanyang"
# is a valid v3 voice; v2 names like "longxiaochun" are rejected with error 418.
TTS_VOICE = "longanyang"
# CosyVoice is WebSocket-only (no HTTP REST); the dashscope SDK handles the WS.
# Derive the SDK's websocket endpoint from the REST region.
DASHSCOPE_WS_URL = (
    "wss://dashscope-intl.aliyuncs.com/api-ws/v1/inference"
    if "dashscope-intl" in DASHSCOPE_REST_BASE
    else "wss://dashscope.aliyuncs.com/api-ws/v1/inference"
)

# --- Resolution presets (9:16 vertical) ----------------------------------
SIZE_480P = "720*1280"   # Wan "size" param; 480p-class vertical draft
SIZE_1080P = "1080*1920"

# --- Pricing table (USD) for the budget ledger ----------------------------
# video: USD per second; text: USD per 1M tokens (in, out); image: per image.
PRICES = {
    "ltx-2-i2v": {"720p": 0.08, "1080p": 0.12},
    "qwen-2.5-72b-instruct": {"in": 0.0, "out": 0.0},   # free tier
    "llama-3.1-405b-instruct": {"in": 0.0, "out": 0.0},
    "qwen-image": {"image": 0.02},
    "flux.1-kontext-dev": {"image": 0.02},
    "nemotron-nano-omni-vision": {"in": 0.0, "out": 0.0},
    "fugatto": {"per_10k_chars": 0.0},
}


# All clips use the same resolution split:
#   DRAFT pass  → 480p  (wan2.2-i2v-flash, ~$0.60 for 8×5s) — iterate freely
#   FINAL pass  → 1080p (wan2.6-i2v + R2V,  ~$6.00 for 8×5s) — once, after human approval
# No per-shot bulk/hero distinction: the 6-8 clip count makes full-1080p finals
# affordable ($6 flat), so all finals are native 1080p.
DRAFT_SIZE = SIZE_480P
FINAL_SIZE = SIZE_1080P


def text_model(tier: Tier) -> str:
    return TEXT_MODELS[tier]


def video_model(tier: Tier) -> str:
    return VIDEO_MODELS[tier]
