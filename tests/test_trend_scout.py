"""Trend Scout: genre listing, mock fetch, cache, brief generation."""
import sys, os, json, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["SHOWRUNNER_MOCK"] = "1"

import pytest
from showrunner.agents import trend_scout
from showrunner.agents.trend_scout import TrendingIdea, TrendScoutConfigError


def test_list_genres_returns_dict():
    genres = trend_scout.list_genres()
    assert isinstance(genres, dict)
    assert len(genres) >= 8
    assert "Romance / CEO Drama" in genres
    assert "AI Generated Shorts" in genres


def test_fetch_returns_five_ideas_in_mock():
    ideas = trend_scout.fetch("Romance / CEO Drama", n=5)
    assert len(ideas) == 5
    for idea in ideas:
        assert idea.title
        assert idea.genre == "Romance / CEO Drama"
        assert idea.source in ("youtube", "qwen_search")


def test_fetch_ai_shorts_convenience():
    ideas = trend_scout.fetch_ai_shorts(n=3)
    assert 1 <= len(ideas) <= 5
    for idea in ideas:
        assert idea.title


def test_trending_idea_as_brief():
    idea = TrendingIdea(
        title="The CEO's Hidden Twin",
        source="youtube",
        genre="Romance / CEO Drama",
        description="A dramatic identity reveal changes everything.",
    )
    brief = idea.as_brief()
    assert "The CEO's Hidden Twin" in brief
    assert "Romance / CEO Drama" in brief
    assert "identity reveal" in brief


def test_trending_idea_display():
    idea = TrendingIdea(
        title="Revenge at Midnight",
        source="qwen_search",
        genre="Revenge Thriller",
        view_count=1_200_000,
    )
    line = idea.display(1)
    assert "1." in line
    assert "Revenge at Midnight" in line


def test_cache_saves_and_loads(tmp_path, monkeypatch):
    monkeypatch.setattr(trend_scout, "_CACHE_DIR", tmp_path)
    genre = "Test Genre"
    ideas = [
        TrendingIdea(title=f"Idea {i}", source="qwen_search", genre=genre)
        for i in range(3)
    ]
    trend_scout._save_cache(genre, ideas)
    loaded = trend_scout._load_cache(genre)
    assert loaded is not None
    assert len(loaded) == 3
    assert loaded[0].title == "Idea 0"


def test_require_keys_passes_in_mock():
    """MOCK mode is exempt from the key requirement."""
    from showrunner import config as cfg
    assert cfg.MOCK is True
    trend_scout._require_keys()  # should not raise


def test_require_keys_fails_live_without_keys(monkeypatch):
    """LIVE mode with no keys raises a clear config error."""
    from showrunner import config as cfg
    monkeypatch.setattr(cfg, "MOCK", False)
    monkeypatch.setattr(cfg, "YOUTUBE_API_KEY", "")
    monkeypatch.setattr(cfg, "DASHSCOPE_API_KEY", "")
    with pytest.raises(TrendScoutConfigError):
        trend_scout._require_keys()


def test_require_keys_passes_live_with_youtube_key(monkeypatch):
    """LIVE mode with a YouTube key is allowed."""
    from showrunner import config as cfg
    monkeypatch.setattr(cfg, "MOCK", False)
    monkeypatch.setattr(cfg, "YOUTUBE_API_KEY", "fake-key")
    monkeypatch.setattr(cfg, "DASHSCOPE_API_KEY", "")
    trend_scout._require_keys()  # should not raise


def test_as_brief_includes_visual_narrative():
    """as_brief() must use visual_narrative over description when present."""
    idea = TrendingIdea(
        title="She Was Never the Victim",
        source="qwen_search",
        genre="Revenge Thriller",
        description="Everyone thought she lost.",
        visual_narrative="A woman raises a champagne glass — eyes on something unseen.",
    )
    brief = idea.as_brief()
    assert "Visual arc:" in brief
    assert "champagne glass" in brief
    # description should NOT appear when visual_narrative is set
    assert "Everyone thought she lost" not in brief


def test_as_brief_falls_back_to_description_without_visual_narrative():
    """as_brief() falls back to description when visual_narrative is empty."""
    idea = TrendingIdea(
        title="The Billionaire's Twin",
        source="youtube",
        genre="Romance / CEO Drama",
        description="A dramatic identity reveal.",
        visual_narrative="",
    )
    brief = idea.as_brief()
    assert "Inspiration:" in brief
    assert "identity reveal" in brief
    assert "Visual arc:" not in brief


def test_mock_ideas_have_visual_narrative():
    """Mock ideas must include visual_narrative so as_brief exercises that path."""
    ideas = trend_scout._mock_qwen_ideas("Revenge Thriller", 5)
    assert all(idea.visual_narrative for idea in ideas), (
        "All mock ideas must have visual_narrative set"
    )


def test_cache_expires(tmp_path, monkeypatch):
    monkeypatch.setattr(trend_scout, "_CACHE_DIR", tmp_path)
    # Write a cache file then backdate its mtime to 25 hours ago
    genre = "Stale Genre"
    ideas = [TrendingIdea(title="old", source="qwen_search", genre=genre)]
    trend_scout._save_cache(genre, ideas)
    cache_file = trend_scout._cache_path(genre)
    old_time = time.time() - (25 * 3600)
    os.utime(cache_file, (old_time, old_time))
    assert trend_scout._load_cache(genre) is None   # expired
