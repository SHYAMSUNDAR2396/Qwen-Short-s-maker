"""Series orchestrator — bridges a Series/EpisodePlan to the existing
single-episode LangGraph pipeline, without touching the graph itself.

Character constancy: the Art-Director already skips reference generation when
`character.ref_image` is set (agents/art_director.py), and the Writer already
preserves a seeded character instead of inventing one (agents/writer.py). So:
  - Episode 1: seed state.character = protagonist (no ref yet) -> Art-Director
    locks a reference image during that run.
  - After approval: copy the locked ref_image back onto the series protagonist.
  - Episode 2..N: seed state.character WITH that ref_image -> Art-Director
    reuses it -> same face/outfit every episode, for free.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..graph import build_graph
from ..state import Character, ShowState
from .models import EpisodePlan, Series, SeriesStore

_graphs: dict[str, Any] = {}  # one compiled graph, reused (stateless building)


def _graph():
    if "g" not in _graphs:
        _graphs["g"] = build_graph()
    return _graphs["g"]


def _episode_out_dir(store: SeriesStore, series: Series, ep: EpisodePlan) -> str:
    d = store.media_dir(series.id) / f"ep_{ep.index:02d}"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


def _seed_character(series: Series) -> Character | None:
    """Build the state.Character to seed this episode with: the protagonist's
    locked reference (if any) is carried over so identity stays constant."""
    prof = series.protagonist()
    if not prof:
        return None
    return Character(
        name=prof.name,
        description=prof.description,
        voice_style=prof.voice_style,
        ref_image=prof.ref_image,   # None on episode 1, locked afterwards
    )


def start_episode(store: SeriesStore, series: Series, ep: EpisodePlan) -> EpisodePlan:
    """Run an episode's cheap zone up to the human keyframe gate."""
    out_dir = _episode_out_dir(store, series, ep)
    import showrunner.graph as gmod
    gmod._OUT_DIR = out_dir

    ep.thread_id = ep.thread_id or f"{series.id}:{ep.id}"
    cfg = {"configurable": {"thread_id": ep.thread_id}}
    initial = ShowState(brief=ep.brief, character=_seed_character(series))

    result = _graph().invoke(initial.model_dump(), config=cfg)
    state = ShowState(**result)

    ep.spent_usd = state.spent_usd
    ep.keyframes = [
        {"shot": s.index, "shot_type": s.shot_type, "camera": s.camera,
         "action": s.action, "narration": s.narration,
         "keyframe": s.keyframe, "vl_score": s.vl_score}
        for s in state.shots
    ]
    if state.halted:
        ep.status = "halted"
        ep.halt_reason = state.halt_reason
    else:
        ep.status = "awaiting_approval"

    _sync_episode(series, ep)
    store.save(series)
    return ep


def approve_episode(store: SeriesStore, series: Series, ep: EpisodePlan) -> EpisodePlan:
    """Resume an episode past the human gate through video/voiceover/editor."""
    out_dir = _episode_out_dir(store, series, ep)
    import showrunner.graph as gmod
    gmod._OUT_DIR = out_dir

    cfg = {"configurable": {"thread_id": ep.thread_id}}
    # None = LangGraph resume-from-interrupt pattern (see graph.run_pipeline).
    result = _graph().invoke(None, config=cfg)
    state = ShowState(**result)

    ep.spent_usd = state.spent_usd
    ep.keyframes = [
        {"shot": s.index, "shot_type": s.shot_type, "camera": s.camera,
         "action": s.action, "narration": s.narration,
         "keyframe": s.keyframe, "vl_score": s.vl_score, "clip": s.clip}
        for s in state.shots
    ]

    if state.halted:
        ep.status = "halted"
        ep.halt_reason = state.halt_reason
    elif state.final_video:
        ep.status = "done"
        ep.final_video = state.final_video
        # Lock the protagonist's reference for every subsequent episode.
        if state.character and state.character.ref_image:
            prof = series.protagonist()
            if prof and not prof.ref_image:
                prof.ref_image = state.character.ref_image
    else:
        ep.status = "halted"
        ep.halt_reason = "Pipeline finished without producing a final video."

    _sync_episode(series, ep)
    store.save(series)
    return ep


def _sync_episode(series: Series, ep: EpisodePlan) -> None:
    for i, e in enumerate(series.episodes):
        if e.id == ep.id:
            series.episodes[i] = ep
            return
    series.episodes.append(ep)
