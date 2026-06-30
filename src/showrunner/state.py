"""Typed shared state for the LangGraph DAG.

The whole pipeline runs in cheap text/image space until the critic gate passes;
only then does `video_clips` get populated (the expensive stage).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Character(BaseModel):
    name: str
    description: str
    voice_style: str = "calm, determined"      # guides TTS voice design
    motivation: str = ""   # why the character acts — internal driver
    goal: str = ""         # what they want in this episode
    flaw: str = ""         # wound or weakness that creates conflict
    arc: str = ""          # start-state → end-state transformation
    # OSS URL / local path of the locked reference image (Qwen-Image output).
    ref_image: Optional[str] = None            # set after Art-Director VL pick
    ref_candidates: list[str] = Field(default_factory=list)  # 5 generated, VL picks best


class Shot(BaseModel):
    """One unit of the storyboard. All finals render at native 1080p (no tier
    split needed — 6-8 clips × $0.15/s = ~$6 flat, affordable in budget)."""

    index: int
    shot_type: str          # "wide" | "medium" | "close-up"
    camera: str             # e.g. "slow push-in"
    duration_s: int = 5     # Wan integer-second clips
    action: str             # what the character does visually
    narration: str = ""     # spoken narration line (drives TTS + subtitles)

    # Filled by later stages:
    keyframe_draft: Optional[str] = None   # draft keyframe from first Art-Dir pass
    keyframe: Optional[str] = None         # VL-approved final keyframe → OSS
    vl_score: float = 0.0                  # Qwen-VL identity match score (0-10)
    clip_draft: Optional[str] = None       # wan2.2-i2v-flash @480p draft clip
    clip: Optional[str] = None             # wan2.6-i2v @1080p final clip → OSS
    audio: Optional[str] = None            # CosyVoice TTS line → OSS


class CriticReport(BaseModel):
    passed: bool
    narrative_score: float = 0.0     # 0–10 overall story quality
    consistency_score: float = 0.0   # 0–10 (Qwen-VL identity/match)
    hook_score: float = 0.0          # 0–10 does shot 0 grab in 3s
    escalation_score: float = 0.0    # 0–10 do stakes rise across shots
    cliffhanger_score: float = 0.0   # 0–10 is the final shot unresolved
    subtext_score: float = 0.0       # 0–10 show-don't-tell vs exposition
    notes: str = ""
    revision: int = 0


class ShowState(BaseModel):
    """LangGraph shared state. Serializable for PostgresSaver checkpointing."""

    brief: str
    genre: str = ""                          # chosen by Writer agent
    logline: str = ""
    central_conflict: str = ""             # the single dramatic question driving the episode
    stakes: str = ""                       # what the protagonist loses if they fail
    hook: str = ""                         # the first-3-seconds grab (line or image)
    visual_motif: str = ""                 # recurring image/symbol seeded early, paid off at cliffhanger
    act_structure: dict = Field(default_factory=dict)  # {"setup":[0,1],"confrontation":[2,3,4,5],"resolution":[6,7]}
    character_bible: str = ""               # rich prose description for Art-Director
    character: Optional[Character] = None   # single protagonist (monologue style)
    shots: list[Shot] = Field(default_factory=list)
    script: str = ""                        # full narration script
    critic: Optional[CriticReport] = None
    revision: int = 0                       # critic-loop iteration counter
    human_approved: bool = False            # set True when human approves keyframes
    draft_clips_done: bool = False          # set True after 480p draft pass
    final_video: Optional[str] = None
    spent_usd: float = 0.0                  # running budget ledger
    halted: bool = False                    # tripped by budget guardrail
    halt_reason: str = ""
