"""FastAPI front end — submit a brief, poll status, approve keyframes.

Endpoints:
  POST /run            {"brief": "..."} → {"run_id": "..."}
  GET  /run/{id}       → ShowState JSON (current pipeline state)
  GET  /run/{id}/keyframes  → list of keyframe URLs for human review
  POST /run/{id}/approve    → resume pipeline after human gate
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..graph import build_graph, run_pipeline, _OUT_DIR
from ..state import ShowState
from ..agents import trend_scout

app = FastAPI(title="AI Showrunner", version="0.1.0")

# In-memory run registry (replace with DB in production).
_runs: dict[str, dict[str, Any]] = {}
_graph = build_graph()


class RunRequest(BaseModel):
    brief: str


class ApproveRequest(BaseModel):
    approved: bool = True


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
