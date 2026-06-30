"""Trend Scout agent — finds what's actually trending before writing a script.

Two signal sources, merged and ranked:
  1. YouTube Data API v3   — top trending videos per genre/category.
                             Free quota: 10,000 units/day (1 unit per video).
  2. Qwen web search       — searches for "trending AI shorts {genre}" to find
                             topics specific to AI-generated short content.

Video frame analysis (LIVE mode, yt-dlp required):
  For each YouTube result, downloads the first VIDEO_ANALYSIS_DURATION_S seconds
  (lowest resolution, audio stripped), extracts VIDEO_ANALYSIS_FRAMES keyframes
  via ffmpeg, and passes them to qwen-vl-max for a narrative arc description.
  This gives the Writer a far richer brief than the video title alone.
  Graceful degradation: any failure (download, VL error) returns "" silently.

Results are cached as a daily JSON file (configurable TTL) so a 24-hour run
window burns the YouTube quota and yt-dlp downloads only once.

Workflow:
  trend_scout.list_genres()          → dict {genre_name: category_id}
  trend_scout.fetch(genre)           → list[TrendingIdea]  (top 5)
  trend_scout.fetch_ai_shorts()      → list[TrendingIdea]  (AI-specific)

Each TrendingIdea.as_brief() can be passed directly as `brief` to the Writer.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import httpx

from .. import config

# ── YouTube video category IDs (v3 API) ──────────────────────────────────────
YOUTUBE_GENRES: dict[str, str] = {
    "Romance / CEO Drama":    "24",   # Entertainment
    "Revenge Thriller":       "24",   # Entertainment
    "Historical / Fantasy":   "1",    # Film & Animation
    "Comedy":                 "23",   # Comedy
    "Mystery / Suspense":     "24",   # Entertainment
    "Sci-Fi / AI":            "28",   # Science & Technology
    "Horror":                 "24",   # Entertainment
    "Action / Martial Arts":  "1",    # Film & Animation
    "People & Vlogs":         "22",   # People & Blogs
    "Music":                  "10",   # Music
    "AI Generated Shorts":    "28",   # Science & Technology (+ keyword filter)
}

# ── Errors ────────────────────────────────────────────────────────────────────

class TrendScoutConfigError(RuntimeError):
    """Raised in LIVE mode when required API keys for trend scouting are missing."""


def _require_keys() -> None:
    """Fail fast in LIVE mode if trend-scouting keys are absent."""
    if config.MOCK:
        return
    if not config.YOUTUBE_API_KEY and not config.DASHSCOPE_API_KEY:
        raise TrendScoutConfigError(
            "Trend Scout needs at least one of YOUTUBE_API_KEY or "
            "DASHSCOPE_API_KEY. Set it in .env, or run with --brief to skip "
            "trend scouting entirely."
        )


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class TrendingIdea:
    title: str
    source: str              # "youtube" | "qwen_search"
    genre: str
    description: str = ""
    view_count: int = 0
    url: str = ""
    tags: list[str] = field(default_factory=list)
    visual_narrative: str = ""  # Qwen-VL description of video frames (if analyzed)

    def as_brief(self) -> str:
        """Return a rich brief string for the Writer agent."""
        parts = [f"Genre: {self.genre}", f"Concept: {self.title}"]
        if self.visual_narrative:
            parts.append(f"Visual arc: {self.visual_narrative}")
        elif self.description:
            parts.append(f"Inspiration: {self.description[:200]}")
        return " | ".join(parts)

    def display(self, idx: int) -> str:
        views = f"  {self.view_count:,} views" if self.view_count else ""
        src = f"[{self.source}]"
        return f"  {idx}. {src} {self.title}{views}"


# ── Cache ─────────────────────────────────────────────────────────────────────

_CACHE_DIR = Path("out/.trend_cache")


def _cache_path(genre: str) -> Path:
    slug = genre.lower().replace(" ", "_").replace("/", "_")
    return _CACHE_DIR / f"{slug}.json"


def _cache_valid(path: Path) -> bool:
    if not path.exists():
        return False
    age_hours = (time.time() - path.stat().st_mtime) / 3600
    return age_hours < config.TREND_CACHE_TTL_HOURS


def _load_cache(genre: str) -> Optional[list[TrendingIdea]]:
    p = _cache_path(genre)
    if not _cache_valid(p):
        return None
    raw = json.loads(p.read_text())
    return [TrendingIdea(**item) for item in raw]


def _save_cache(genre: str, ideas: list[TrendingIdea]) -> None:
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p = _cache_path(genre)
    p.write_text(json.dumps([i.__dict__ for i in ideas], ensure_ascii=False, indent=2))


# ── Video frame analysis ──────────────────────────────────────────────────────

_VL_PROMPT = (
    "These {n} frames are from a trending short-drama video, one frame every 5 "
    "seconds, in chronological order. Describe in 3-4 sentences: the main "
    "character's appearance and emotional state at the start and end, the central "
    "conflict or dramatic question, the key turning point, and whether the final "
    "frame ends on a cliffhanger or resolved note."
)


def _analyze_video_frames(video_id: str) -> str:
    """Download first 30s of a YouTube video, extract frames, describe with VL.

    Returns a narrative arc description string, or "" on any failure.
    """
    if config.MOCK:
        return ""  # mocks supply visual_narrative directly in _mock_qwen_ideas

    try:
        from ..clients.qwen import QwenClient
        qwen = QwenClient()

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video_file = tmp_path / f"{video_id}.mp4"
            frame_pattern = str(tmp_path / f"{video_id}_frame_%d.jpg")

            # Step 1: download first N seconds at lowest resolution
            duration = config.VIDEO_ANALYSIS_DURATION_S
            url = f"https://www.youtube.com/watch?v={video_id}"
            result = subprocess.run(
                [
                    "yt-dlp",
                    "-f", "worst[ext=mp4]/worst",
                    "--download-sections", f"*0-{duration}",
                    "--no-playlist",
                    "-o", str(video_file),
                    "--quiet",
                    url,
                ],
                capture_output=True,
                timeout=60,
            )
            if result.returncode != 0 or not video_file.exists():
                return ""

            # Step 2: extract frames at regular intervals
            n_frames = config.VIDEO_ANALYSIS_FRAMES
            interval = duration / n_frames
            subprocess.run(
                [
                    "ffmpeg", "-i", str(video_file),
                    "-vf", f"fps=1/{interval:.1f}",
                    "-vframes", str(n_frames),
                    "-q:v", "3",
                    frame_pattern,
                    "-y", "-loglevel", "error",
                ],
                capture_output=True,
                timeout=30,
            )

            frame_files = sorted(tmp_path.glob(f"{video_id}_frame_*.jpg"))
            if not frame_files:
                return ""

            # Step 3: pass frames to Qwen-VL-Max
            image_paths = [str(f) for f in frame_files[:n_frames]]
            narrative = qwen.vl_multi(
                image_paths,
                _VL_PROMPT.format(n=len(image_paths)),
            )
            return narrative.strip()

    except Exception as e:
        print(f"  [trend] Video frame analysis failed for {video_id}: {e}")
        return ""


# ── YouTube fetcher ───────────────────────────────────────────────────────────

def _fetch_youtube(genre: str, n: int = 5) -> list[TrendingIdea]:
    """Fetch top trending YouTube videos for a genre category."""
    api_key = config.YOUTUBE_API_KEY
    if not api_key:
        return []

    category_id = YOUTUBE_GENRES.get(genre, "24")

    keyword_filters = {
        "AI Generated Shorts": "AI generated short film",
        "Revenge Thriller":    "revenge drama short",
        "Romance / CEO Drama": "CEO romance drama",
        "Sci-Fi / AI":         "AI science fiction short",
    }
    search_query = keyword_filters.get(genre, "")

    try:
        if search_query:
            ideas = _youtube_search(genre, search_query, api_key, n)
        else:
            params: dict = {
                "part": "snippet,statistics",
                "chart": "mostPopular",
                "videoCategoryId": category_id,
                "regionCode": "US",
                "maxResults": min(n * 2, 20),
                "key": api_key,
            }
            resp = httpx.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params=params, timeout=15,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])

            ideas = []
            for item in items[:n]:
                snippet = item.get("snippet", {})
                stats = item.get("statistics", {})
                ideas.append(TrendingIdea(
                    title=snippet.get("title", ""),
                    source="youtube",
                    genre=genre,
                    description=snippet.get("description", "")[:300],
                    view_count=int(stats.get("viewCount", 0)),
                    url=f"https://www.youtube.com/watch?v={item['id']}",
                    tags=snippet.get("tags", [])[:5],
                ))

        # Enrich top-N results with video frame analysis
        for idea in ideas[:n]:
            if idea.url and "watch?v=" in idea.url:
                video_id = idea.url.split("watch?v=")[-1].split("&")[0]
                print(f"  [trend] Analyzing frames for: {idea.title[:50]}")
                idea.visual_narrative = _analyze_video_frames(video_id)

        return ideas

    except Exception as e:
        print(f"  [trend] YouTube fetch failed: {e}")
        return []


def _youtube_search(genre: str, query: str, api_key: str, n: int) -> list[TrendingIdea]:
    """YouTube search API for keyword-filtered trends."""
    try:
        resp = httpx.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": query,
                "type": "video",
                "videoDuration": "short",
                "order": "viewCount",
                "maxResults": n,
                "key": api_key,
            },
            timeout=15,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        return [
            TrendingIdea(
                title=item["snippet"]["title"],
                source="youtube",
                genre=genre,
                description=item["snippet"].get("description", "")[:300],
                url=f"https://www.youtube.com/watch?v={item['id']['videoId']}",
            )
            for item in items
        ]
    except Exception as e:
        print(f"  [trend] YouTube search failed: {e}")
        return []


# ── Qwen web search fetcher ───────────────────────────────────────────────────

def _fetch_qwen_search(genre: str, n: int = 5) -> list[TrendingIdea]:
    """Use Qwen's built-in web search to find trending AI short-video ideas."""
    if config.MOCK:
        return _mock_qwen_ideas(genre, n)

    api_key = config.DASHSCOPE_API_KEY
    if not api_key:
        return []

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=config.DASHSCOPE_BASE_URL)

        resp = client.chat.completions.create(
            model="qwen-plus",
            messages=[{
                "role": "user",
                "content": (
                    f"Search for the top 5 trending topics for '{genre}' "
                    "AI-generated short videos right now. "
                    "For each, give: a punchy title/concept (max 15 words), "
                    "and a one-sentence description. "
                    "Reply as JSON: {{\"ideas\": [{{\"title\": \"...\", "
                    "\"description\": \"...\"}}]}}"
                ),
            }],
            extra_body={"enable_search": True},
        )
        raw = resp.choices[0].message.content or "{}"
        raw = raw.strip()
        if raw.startswith("```"):
            raw = "\n".join(raw.split("\n")[1:-1])
        data = json.loads(raw)
        return [
            TrendingIdea(
                title=item.get("title", ""),
                source="qwen_search",
                genre=genre,
                description=item.get("description", ""),
            )
            for item in data.get("ideas", [])[:n]
        ]
    except Exception as e:
        print(f"  [trend] Qwen search failed: {e}")
        return []


def _mock_qwen_ideas(genre: str, n: int) -> list[TrendingIdea]:
    """Deterministic mock ideas for MOCK=1 runs."""
    templates = [
        (
            "The Billionaire's Secret Identity",
            "A CEO hides a shocking past that changes everything.",
            "A poised man in a boardroom shifts from composure to quiet dread as a woman slides a folder across the table. By the final frame he stands alone at a window — the folder unopened — leaving his decision unresolved.",
        ),
        (
            "Revenge at the Gala",
            "A woman returns from exile to settle old scores in style.",
            "A woman in red enters a glittering ballroom, scanning faces. The middle frames show whispered confrontations and frozen smiles. The final frame: she raises a champagne glass — but her eyes are on something we can't see.",
        ),
        (
            "The AI That Fell in Love",
            "An artificial mind develops feelings it was never programmed for.",
            "A holographic figure moves through sterile lab corridors observing humans. In later frames it reaches toward a sleeping researcher. The last frame cuts to black as alarms flash — unresolved.",
        ),
        (
            "Last Message Before Midnight",
            "A cryptic text sets off a chain of unstoppable events.",
            "A woman stares at her phone in a darkened apartment. She walks out into rain, meets a stranger, hands over an envelope. The final frame: her phone screen shows 'Message Delivered' — but to whom is unclear.",
        ),
        (
            "She Was Never the Victim",
            "Everyone thought she lost — until the final twist.",
            "A woman sits at a hearing table, head bowed. Frame by frame her posture straightens as others speak. The last frame: she looks directly at camera with a half-smile — the outcome unspoken.",
        ),
    ]
    return [
        TrendingIdea(title=t, description=d, visual_narrative=v, source="qwen_search", genre=genre)
        for t, d, v in templates[:n]
    ]


# ── Public API ────────────────────────────────────────────────────────────────

def list_genres() -> dict[str, str]:
    """Return {genre_name: category_id} — all available genres."""
    return YOUTUBE_GENRES


def fetch(genre: str, n: int = 5, force_refresh: bool = False) -> list[TrendingIdea]:
    """Fetch top-N trending ideas for a genre. Uses daily cache.

    Raises TrendScoutConfigError in LIVE mode if no API keys are configured.
    """
    _require_keys()

    if not force_refresh:
        cached = _load_cache(genre)
        if cached:
            return cached[:n]

    print(f"  [trend] Fetching trends for '{genre}'...")

    yt_ideas = _fetch_youtube(genre, n=n)
    qw_ideas = _fetch_qwen_search(genre, n=n)

    # Merge: YouTube by view count first, then Qwen search, deduplicated by title
    seen: set[str] = set()
    merged: list[TrendingIdea] = []
    for idea in sorted(yt_ideas, key=lambda x: -x.view_count) + qw_ideas:
        key = idea.title.lower()[:40]
        if key not in seen:
            seen.add(key)
            merged.append(idea)

    results = merged[:n]
    if results:
        _save_cache(genre, results)
    return results


def fetch_ai_shorts(n: int = 5) -> list[TrendingIdea]:
    """Convenience: fetch trends specifically for AI-generated short content."""
    return fetch("AI Generated Shorts", n=n)
