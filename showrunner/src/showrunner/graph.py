"""LangGraph DAG — the AI Showrunner pipeline.

Node order (cheap zone → human gate → expensive zone):
  writer → director → art_director → critic
      └──(fail)──────────────────────────┘  (revision loop, unlimited)
  critic(pass) → [HUMAN INTERRUPT] → video_draft → video_final
               → voiceover → editor → END

PostgresSaver checkpointing: run resumes from last completed node after crash.
Human interrupt: graph pauses after art_director, before video spend.
  Resume via: graph.invoke(None, config={"configurable": {"thread_id": ...}})
"""
from __future__ import annotations

from typing import Any

from langgraph.graph import END, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from . import config
from .agents import art_director, critic, director, editor, video, voiceover, writer
from .budget import BudgetLedger, sync_to_state
from .state import ShowState

# Shared out_dir for all agents in a run (overridable via config)
_OUT_DIR = "out"


def _make_ledger(state: ShowState) -> BudgetLedger:
    """Create a ledger seeded with the run's cumulative spend so the budget
    guard checks the TOTAL across all prior nodes (not just this node), and
    sync_to_state writes back the new cumulative total."""
    ledger = BudgetLedger()
    if state.spent_usd > 0:
        # Seed prior spend as a single baseline entry.
        ledger.charge("prior_nodes", state.spent_usd)
    return ledger


# ── Node functions ────────────────────────────────────────────────────────────

def node_writer(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = writer.run(state, ledger)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_director(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = director.run(state, ledger)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_art_director(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = art_director.run(state, ledger, out_dir=_OUT_DIR)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_critic(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = critic.run(state, ledger)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_human_gate(state: ShowState) -> dict:
    # This node is declared as an interrupt point in build_graph().
    # When the graph resumes after human approval, human_approved is set True.
    return {"human_approved": True}


def node_video_draft(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = video.run_draft(state, ledger, out_dir=_OUT_DIR)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_video_final(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = video.run_final(state, ledger, out_dir=_OUT_DIR)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_voiceover(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = voiceover.run(state, ledger, out_dir=_OUT_DIR)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


def node_editor(state: ShowState) -> dict:
    ledger = _make_ledger(state)
    new_state = editor.run(state, ledger, out_dir=_OUT_DIR)
    new_state = sync_to_state(new_state, ledger)
    return new_state.model_dump()


# ── Routing ───────────────────────────────────────────────────────────────────

def route_critic(state: ShowState) -> str:
    """After critic: loop back if failed, continue if halted or passed."""
    if state.halted:
        return "halt"
    if critic.should_retry(state):
        return "revise"
    return "approve"


def route_video(state: ShowState) -> str:
    """After video_draft: continue to final or halt on budget exceeded."""
    if state.halted:
        return "halt"
    return "continue"


# ── Graph builder ─────────────────────────────────────────────────────────────

def build_graph(checkpointer=None):
    """Build and compile the LangGraph StateGraph.

    Pass a MemorySaver (dev) or PostgresSaver (prod) as checkpointer.
    """
    g = StateGraph(ShowState)

    g.add_node("writer", node_writer)
    g.add_node("director", node_director)
    g.add_node("art_director", node_art_director)
    g.add_node("critic", node_critic)
    g.add_node("human_gate", node_human_gate)
    g.add_node("video_draft", node_video_draft)
    g.add_node("video_final", node_video_final)
    g.add_node("voiceover", node_voiceover)
    g.add_node("editor", node_editor)

    # Linear cheap-zone edges
    g.set_entry_point("writer")
    g.add_edge("writer", "director")
    g.add_edge("director", "art_director")
    g.add_edge("art_director", "critic")

    # Critic loop: fail → back to writer; pass → human gate
    g.add_conditional_edges(
        "critic",
        route_critic,
        {"revise": "writer", "approve": "human_gate", "halt": END},
    )

    # Human interrupt then expensive zone
    g.add_edge("human_gate", "video_draft")
    g.add_conditional_edges(
        "video_draft",
        route_video,
        {"continue": "video_final", "halt": END},
    )
    g.add_edge("video_final", "voiceover")
    g.add_edge("voiceover", "editor")
    g.add_edge("editor", END)

    cp = checkpointer or MemorySaver()
    return g.compile(
        checkpointer=cp,
        interrupt_before=["human_gate"],  # pause here for keyframe review
    )


def run_pipeline(
    brief: str,
    thread_id: str = "default",
    out_dir: str = "out",
    auto_approve: bool = False,
) -> ShowState:
    """Convenience wrapper: run the full pipeline from a brief string.

    In production, call build_graph() with a PostgresSaver checkpointer.
    The pipeline pauses at the human_gate interrupt before any video spend:
      - auto_approve=False (default): returns at the gate (human_approved=False);
        resume with graph.invoke(None, config=cfg).
      - auto_approve=True: resumes automatically through the expensive zone.
    """
    global _OUT_DIR
    _OUT_DIR = out_dir

    graph = build_graph()
    cfg: dict[str, Any] = {"configurable": {"thread_id": thread_id}}
    initial = ShowState(brief=brief)

    result = graph.invoke(initial.model_dump(), config=cfg)
    state = ShowState(**result)

    if auto_approve and not state.halted and not state.final_video:
        # Resume past the human_gate interrupt (None = LangGraph resume).
        result = graph.invoke(None, config=cfg)
        state = ShowState(**result)

    return state
