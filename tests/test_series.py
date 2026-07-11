"""Series layer — planner, store, and character-constancy across episodes."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import os
os.environ["SHOWRUNNER_MOCK"] = "1"


def test_plan_series_returns_cast_and_episodes():
    from showrunner.series.planner import plan_series

    series = plan_series("A disowned heir returns to reclaim her family empire.", n_episodes=3)
    assert series.title
    assert len(series.episodes) == 3
    assert len(series.characters) >= 1
    assert series.protagonist() is not None
    for ep in series.episodes:
        assert ep.brief


def test_series_store_round_trips():
    from showrunner.series.models import CharacterProfile, EpisodePlan, Series, SeriesStore

    with tempfile.TemporaryDirectory() as tmp:
        store = SeriesStore(tmp)
        series = Series(
            title="Test Series",
            characters=[CharacterProfile(name="Lin Wan", description="...", role="protagonist")],
            episodes=[EpisodePlan(index=0, title="Ep 1", brief="a brief")],
        )
        store.save(series)

        loaded = store.load(series.id)
        assert loaded is not None
        assert loaded.title == "Test Series"
        assert loaded.characters[0].name == "Lin Wan"

        listed = store.list()
        assert len(listed) == 1
        assert listed[0].id == series.id


def test_series_character_constant_across_episodes():
    """Episode 1 locks a reference image; episode 2 must be seeded with the
    SAME reference so the Art-Director reuses it instead of regenerating."""
    from showrunner.series.models import SeriesStore
    from showrunner.series.planner import plan_series
    from showrunner.series import orchestrator as orc

    with tempfile.TemporaryDirectory() as tmp:
        store = SeriesStore(tmp)
        series = plan_series("A disowned heir returns to reclaim her family empire.", n_episodes=2)
        store.save(series)

        ep0 = series.episodes[0]
        assert series.protagonist().ref_image is None

        ep0 = orc.start_episode(store, series, ep0)
        assert ep0.status == "awaiting_approval"
        assert len(ep0.keyframes) == 8

        ep0 = orc.approve_episode(store, series, ep0)
        assert ep0.status == "done"
        assert ep0.final_video
        ref_after_ep0 = series.protagonist().ref_image
        assert ref_after_ep0 is not None

        ep1 = series.episodes[1]
        ep1 = orc.start_episode(store, series, ep1)
        ep1 = orc.approve_episode(store, series, ep1)
        assert ep1.status == "done"

        ref_after_ep1 = series.protagonist().ref_image
        assert ref_after_ep1 == ref_after_ep0, "protagonist reference must stay constant across episodes"


def test_music_mix_falls_back_to_synth_bed(tmp_path):
    """mix_music must succeed even with no MUSIC_DIR configured (synth fallback)."""
    from showrunner.assembly import music
    from showrunner.clients import _mockmedia

    voice = tmp_path / "voice.wav"
    _mockmedia.make_audio(voice, seconds=2)

    out = music.mix_music(voice, tmp_path / "scored.wav", genre="revenge thriller", duration_s=2.0)
    assert Path(out).exists()
    assert Path(out).stat().st_size > 0
