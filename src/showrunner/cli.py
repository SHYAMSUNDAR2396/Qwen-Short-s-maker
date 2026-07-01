"""CLI entry point — run the full pipeline from the command line.

Without --brief: launches the Trend Scout flow:
  1. Show all YouTube genres → user picks one
  2. Fetch top 5 trending ideas for that genre (YouTube + Qwen search)
  3. User picks one, or enters their own idea
  4. Pipeline runs with the selected brief

With --brief: skips trend scouting and runs directly.

  # Mock mode — zero spend, auto-approve, no API keys needed
  SHOWRUNNER_MOCK=1 python -m showrunner.cli --auto-approve

  # Live, trend-scout enabled (needs YOUTUBE_API_KEY + DASHSCOPE_API_KEY)
  SHOWRUNNER_MOCK=0 python -m showrunner.cli

  # Live with explicit brief (skip trend scouting)
  SHOWRUNNER_MOCK=0 python -m showrunner.cli --brief "a CEO romance cliffhanger"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config
from .graph import build_graph
from .state import ShowState


def slice_main() -> None:
    main()


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Showrunner pipeline")
    parser.add_argument("--brief", default="", help="Episode brief (skip trend scouting if set)")
    parser.add_argument("--out", default="out", help="Output directory")
    parser.add_argument("--thread", default="default", help="Run/thread ID (for checkpointing)")
    parser.add_argument("--auto-approve", action="store_true",
                        help="Skip human keyframe review gate")
    parser.add_argument("--dump-state", action="store_true",
                        help="Print final ShowState JSON")
    args = parser.parse_args()

    Path(args.out).mkdir(parents=True, exist_ok=True)

    # ── Step 1: Get the brief (via trend scout or direct) ────────────────────
    brief = args.brief.strip()
    if not brief:
        brief = _trend_scout_flow()
        if not brief:
            print("[showrunner] No brief selected. Exiting.")
            sys.exit(0)

    # ── Step 2: Run the pipeline ─────────────────────────────────────────────
    import showrunner.graph as gmod
    gmod._OUT_DIR = args.out

    graph = build_graph()
    cfg = {"configurable": {"thread_id": args.thread}}
    initial = ShowState(brief=brief)

    print(f"\n[showrunner] mode={'MOCK' if config.MOCK else 'LIVE'}  brief={brief!r}")
    print("[showrunner] Phase 1: cheap zone (writer → director → art_director → critic)")

    result = graph.invoke(initial.model_dump(), config=cfg)
    state = ShowState(**result)

    if state.halted:
        print(f"[showrunner] HALTED: {state.halt_reason}")
        sys.exit(1)

    # ── Step 3: Human keyframe gate ──────────────────────────────────────────
    if not args.auto_approve:
        _print_keyframe_review(state)
        ans = input("\nApprove keyframes and proceed to video generation? [y/N] ").strip().lower()
        if ans != "y":
            print("[showrunner] Aborted by user.")
            sys.exit(0)
    else:
        print("[showrunner] --auto-approve: skipping human keyframe review")

    # ── Step 4: Expensive zone ───────────────────────────────────────────────
    # Resume from the human_gate interrupt with None (LangGraph resume pattern);
    # the human_gate node sets human_approved=True itself.
    print("[showrunner] Phase 2: expensive zone (video → voiceover → editor)")
    result = graph.invoke(None, config=cfg)
    state = ShowState(**result)

    if state.halted:
        print(f"[showrunner] HALTED: {state.halt_reason}")
        sys.exit(1)

    print(f"\n[showrunner] DONE → {state.final_video}")
    print(f"[showrunner] spent: ${state.spent_usd:.4f}")

    if args.dump_state:
        print(json.dumps(state.model_dump(), indent=2, ensure_ascii=False))


# ── Trend Scout interactive flow ─────────────────────────────────────────────

def _trend_scout_flow() -> str:
    """Interactive: genre → top 5 trends → brief selection. Returns the chosen brief."""
    from .agents import trend_scout
    from .agents.trend_scout import TrendScoutConfigError

    print("\n" + "=" * 62)
    print("  AI SHOWRUNNER — Trend Scout")
    print("=" * 62)
    print("  Fetches trending topics from YouTube + Qwen web search,")
    print("  cached daily so quota is used only once per 24 hours.")
    print("=" * 62)

    # Fail fast with a friendly message if keys are missing in LIVE mode.
    try:
        trend_scout._require_keys()
    except TrendScoutConfigError as e:
        print(f"\n  ⚠  {e}\n")
        sys.exit(2)

    # ── Genre selection ──────────────────────────────────────────────────────
    genres = list(trend_scout.list_genres().keys())
    print("\nSelect a genre:\n")
    for i, g in enumerate(genres, 1):
        print(f"  {i:2d}. {g}")
    print(f"  {len(genres)+1:2d}. All genres (AI-generated shorts focus)")
    print()

    while True:
        raw = input(f"Enter number [1-{len(genres)+1}]: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(genres) + 1:
            choice = int(raw)
            break
        print("  Invalid choice, try again.")

    if choice == len(genres) + 1:
        selected_genre = "AI Generated Shorts"
        print(f"\n  → All genres / AI shorts focus")
    else:
        selected_genre = genres[choice - 1]
        print(f"\n  → {selected_genre}")

    # ── Fetch top 5 trending ideas ────────────────────────────────────────────
    print()
    ideas = trend_scout.fetch(selected_genre, n=5)

    print(f"\nTop 5 trending ideas for '{selected_genre}':\n")
    for idea in ideas:
        print(idea.display(ideas.index(idea) + 1))
        if idea.description:
            print(f"     {idea.description[:120]}")
        print()

    print(f"   6. Enter my own idea")
    print()

    # ── Idea selection ────────────────────────────────────────────────────────
    while True:
        raw = input(f"Pick an idea [1-6]: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= 6:
            idea_choice = int(raw)
            break
        print("  Invalid choice, try again.")

    if idea_choice == 6:
        brief = input("\nEnter your idea: ").strip()
        if not brief:
            return ""
        print(f"\n  → Custom: {brief!r}")
        return brief
    else:
        selected = ideas[idea_choice - 1]
        brief = selected.as_brief()
        print(f"\n  → {selected.title!r}")
        print(f"     Brief: {brief}")
        return brief


# ── Keyframe review display ───────────────────────────────────────────────────

def _print_keyframe_review(state: ShowState) -> None:
    print(f"\n{'='*62}")
    print(f"  HUMAN REVIEW — {len(state.shots)} keyframes ready")
    print(f"  Genre:   {state.genre}")
    print(f"  Logline: {state.logline}")
    print(f"{'='*62}")
    for s in state.shots:
        score_bar = "█" * int(s.vl_score) + "░" * (10 - int(s.vl_score))
        print(f"  Shot {s.index:02d} [{s.shot_type:<8}] {s.action}")
        print(f"    narration : {s.narration!r}")
        print(f"    keyframe  : {s.keyframe}")
        print(f"    VL score  : {score_bar} {s.vl_score:.1f}/10")
        print()
    print(f"{'='*62}")


if __name__ == "__main__":
    main()
