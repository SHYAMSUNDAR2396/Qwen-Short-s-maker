"""FastAPI front end — submit a brief, poll status, approve keyframes.

Single-episode endpoints:
  POST /run            {"brief": "..."} → {"run_id": "..."}
  GET  /run/{id}       → ShowState JSON (current pipeline state)
  GET  /run/{id}/keyframes  → list of keyframe URLs for human review
  POST /run/{id}/approve    → resume pipeline after human gate

Series (Drama Studio) endpoints:
  POST /api/series                              → plan a series (novel/idea)
  GET  /api/series                               → list series
  GET  /api/series/{sid}                         → series detail
  POST /api/series/{sid}/episodes/{eid}/generate → run to the keyframe gate
  POST /api/series/{sid}/episodes/{eid}/approve  → resume to final MP4
  GET  /api/media?path=...                       → serve a file under out/
  GET  /api/config                                → {"mock": bool}

Static Studio SPA is mounted at "/" (see bottom of file).
"""
from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import config
from ..graph import build_graph, run_pipeline, _OUT_DIR
from ..state import ShowState
from ..agents import trend_scout
from ..series.models import Series, SeriesStore
from ..series import orchestrator as series_orc
from ..series.planner import plan_series

app = FastAPI(title="AI Showrunner", version="0.1.0")

# In-memory run registry (replace with DB in production).
_runs: dict[str, dict[str, Any]] = {}
_graph = build_graph()

_series_store = SeriesStore()


class RunRequest(BaseModel):
    brief: str


class ApproveRequest(BaseModel):
    approved: bool = True


class SeriesRequest(BaseModel):
    source: str
    source_kind: str = "idea"       # "idea" | "novel"
    n_episodes: int = 3


class EpisodeApproveRequest(BaseModel):
    approved: bool = True


@app.get("/api/config")
def get_config() -> dict:
    return {"mock": config.MOCK}


@app.get("/trends/genres")
def get_genres() -> dict:
    """List all available genres for trend scouting."""
    return {"genres": list(trend_scout.list_genres().keys())}


@app.get("/trends/{genre}")
def get_trends(genre: str, refresh: bool = False) -> dict:
    """Fetch top-5 trending ideas for a genre (cached daily).

    Use ?refresh=true to force a fresh fetch bypassing the cache.
    """
    ideas = trend_scout.fetch(genre, n=5, force_refresh=refresh)
    return {
        "genre": genre,
        "count": len(ideas),
        "ideas": [
            {
                "index": i + 1,
                "title": idea.title,
                "source": idea.source,
                "description": idea.description,
                "view_count": idea.view_count,
                "url": idea.url,
                "brief": idea.as_brief(),
            }
            for i, idea in enumerate(ideas)
        ],
    }


@app.get("/trends")
def get_ai_shorts_trends() -> dict:
    """Convenience: top-5 trends for AI-generated shorts specifically."""
    return get_trends("AI Generated Shorts")


@app.post("/run", status_code=202)
def create_run(req: RunRequest) -> dict:
    run_id = str(uuid.uuid4())[:8]
    _runs[run_id] = {"status": "started", "brief": req.brief}

    cfg = {"configurable": {"thread_id": run_id}}
    initial = ShowState(brief=req.brief)

    # Run up to the human gate (graph pauses at interrupt_before=["human_gate"])
    result = _graph.invoke(initial.model_dump(), config=cfg)
    state = ShowState(**result)

    _runs[run_id] = {
        "status": "awaiting_approval" if not state.human_approved else "running",
        "state": state.model_dump(),
    }
    return {"run_id": run_id, "status": _runs[run_id]["status"]}


@app.get("/run/{run_id}")
def get_run(run_id: str) -> dict:
    if run_id not in _runs:
        raise HTTPException(404, "Run not found")
    return _runs[run_id]


@app.get("/run/{run_id}/keyframes")
def get_keyframes(run_id: str) -> dict:
    """Return paths/URLs to all generated keyframes for human review."""
    if run_id not in _runs:
        raise HTTPException(404, "Run not found")
    state = ShowState(**_runs[run_id]["state"])
    frames = [
        {"shot": s.index, "type": s.shot_type, "action": s.action,
         "narration": s.narration, "keyframe": s.keyframe, "vl_score": s.vl_score}
        for s in state.shots
    ]
    return {"run_id": run_id, "keyframes": frames}


@app.post("/run/{run_id}/approve")
def approve_run(run_id: str, req: ApproveRequest) -> dict:
    """Resume the pipeline after keyframe review."""
    if run_id not in _runs:
        raise HTTPException(404, "Run not found")
    if _runs[run_id].get("status") != "awaiting_approval":
        raise HTTPException(400, "Run is not awaiting approval")

    cfg = {"configurable": {"thread_id": run_id}}
    if not req.approved:
        _runs[run_id]["status"] = "rejected"
        return _runs[run_id]
    # Resume from the human_gate interrupt (None = LangGraph resume pattern).
    # The human_gate node sets human_approved=True itself.
    result = _graph.invoke(None, config=cfg)
    state = ShowState(**result)

    _runs[run_id] = {
        "status": "completed" if state.final_video else "halted",
        "state": state.model_dump(),
        "final_video": state.final_video,
    }
    return _runs[run_id]


# ── Series (Drama Studio) ───────────────────────────────────────────────────
# Generation is slow (video polling) so it runs in a background thread; the
# in-memory series/episode status is polled by the UI. Persisted via
# SeriesStore JSON so state survives a process restart between calls.

_episode_locks: dict[str, threading.Lock] = {}


def _lock_for(ep_key: str) -> threading.Lock:
    return _episode_locks.setdefault(ep_key, threading.Lock())


def _get_series_or_404(sid: str) -> Series:
    series = _series_store.load(sid)
    if not series:
        raise HTTPException(404, "Series not found")
    return series


def _get_episode_or_404(series: Series, eid: str):
    ep = series.episode(eid)
    if not ep:
        raise HTTPException(404, "Episode not found")
    return ep


@app.post("/api/series", status_code=201)
def create_series(req: SeriesRequest) -> dict:
    if not req.source.strip():
        raise HTTPException(400, "source must not be empty")
    series = plan_series(req.source, n_episodes=req.n_episodes, source_kind=req.source_kind)
    _series_store.save(series)
    return series.model_dump()


@app.get("/api/series")
def list_series() -> dict:
    return {"series": [s.model_dump() for s in _series_store.list()]}


@app.get("/api/series/{sid}")
def get_series(sid: str) -> dict:
    return _get_series_or_404(sid).model_dump()


def _run_generate(sid: str, eid: str) -> None:
    try:
        series = _get_series_or_404(sid)
        ep = _get_episode_or_404(series, eid)
        series_orc.start_episode(_series_store, series, ep)
    except Exception as e:
        series = _get_series_or_404(sid)
        ep = _get_episode_or_404(series, eid)
        ep.status = "halted"
        ep.halt_reason = str(e)
        series_orc._sync_episode(series, ep)
        _series_store.save(series)


@app.post("/api/series/{sid}/episodes/{eid}/generate", status_code=202)
def generate_episode(sid: str, eid: str) -> dict:
    series = _get_series_or_404(sid)
    ep = _get_episode_or_404(series, eid)
    if ep.status == "generating":
        return {"status": "generating"}
    lock = _lock_for(f"{sid}:{eid}")
    if lock.locked():
        return {"status": "generating"}

    # Flip status synchronously before returning, so a client that polls
    # immediately after this call never observes the stale pre-generate state.
    ep.status = "generating"
    series_orc._sync_episode(series, ep)
    _series_store.save(series)

    def _worker():
        with lock:
            _run_generate(sid, eid)

    threading.Thread(target=_worker, daemon=True).start()
    return {"status": "generating"}


def _run_approve(sid: str, eid: str) -> None:
    try:
        series = _get_series_or_404(sid)
        ep = _get_episode_or_404(series, eid)
        series_orc.approve_episode(_series_store, series, ep)
    except Exception as e:
        series = _get_series_or_404(sid)
        ep = _get_episode_or_404(series, eid)
        ep.status = "halted"
        ep.halt_reason = str(e)
        series_orc._sync_episode(series, ep)
        _series_store.save(series)


@app.post("/api/series/{sid}/episodes/{eid}/approve", status_code=202)
def approve_episode_endpoint(sid: str, eid: str, req: EpisodeApproveRequest) -> dict:
    series = _get_series_or_404(sid)
    ep = _get_episode_or_404(series, eid)
    if ep.status != "awaiting_approval":
        raise HTTPException(400, f"Episode is not awaiting approval (status={ep.status})")
    if not req.approved:
        ep.status = "planned"
        series_orc._sync_episode(series, ep)
        _series_store.save(series)
        return {"status": "planned"}

    lock = _lock_for(f"{sid}:{eid}")

    # Flip status synchronously before returning (see generate_episode).
    ep.status = "generating"
    series_orc._sync_episode(series, ep)
    _series_store.save(series)

    def _worker():
        with lock:
            _run_approve(sid, eid)

    threading.Thread(target=_worker, daemon=True).start()
    return {"status": "generating"}


@app.get("/api/media")
def get_media(path: str) -> FileResponse:
    """Serve a file from under out/ (keyframes, clips, final MP4s)."""
    out_root = Path("out").resolve()
    requested = (out_root / path).resolve()
    if out_root not in requested.parents and requested != out_root:
        raise HTTPException(403, "Path escapes the media root")
    if not requested.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(str(requested))


# ── Static Studio SPA ────────────────────────────────────────────────────────
_static_dir = Path(__file__).resolve().parent / "static"
if _static_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="studio")
