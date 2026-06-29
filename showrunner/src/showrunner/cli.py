"""CLI entry point — run the full pipeline from the command line.

  SHOWRUNNER_MOCK=1 python -m showrunner.cli --brief "a revenge story"
  python -m showrunner.cli --brief "..." --out out/my_episode --auto-approve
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
    """Entry point for the pyproject.toml [scripts] shortcut."""
    main()


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Showrunner pipeline")
    parser.add_argument("--brief", required=True, help="Episode topic/brief")
    parser.add_argument("--out", default="out", help="Output directory")
    parser.add_argument("--thread", default="default", help="Run/thread ID")
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Skip human gate (automatically approve keyframes)",
    )
    parser.add_argument("--dump-state", action="store_true",
                        help="Print final ShowState JSON")
    args = parser.parse_args()

    # Patch out_dir into the graph module
    import showrunner.graph as gmod
    gmod._OUT_DIR = args.out
    Path(args.out).mkdir(parents=True, exist_ok=True)

    graph = build_graph()
    cfg = {"configurable": {"thread_id": args.thread}}
    initial = ShowState(brief=args.brief)

    print(f"[showrunner] mode={'MOCK' if config.MOCK else 'LIVE'}  brief={args.brief!r}")
    print("[showrunner] Phase 1: cheap zone (writer → director → art_director → critic)")

    # First invoke — runs up to human_gate interrupt
    result = graph.invoke(initial.model_dump(), config=cfg)
    state = ShowState(**result)

    if state.halted:
        print(f"[showrunner] HALTED: {state.halt_reason}")
        sys.exit(1)

    # Human gate
    if not args.auto_approve:
        _print_keyframe_review(state)
        ans = input("\nApprove keyframes and proceed to video generation? [y/N] ").strip().lower()
        if ans != "y":
            print("[showrunner] Aborted by user.")
            sys.exit(0)
    else:
        print("[showrunner] --auto-approve: skipping human review")

    print("[showrunner] Phase 2: expensive zone (video → voiceover → editor)")
    result = graph.invoke({"human_approved": True}, config=cfg)
    state = ShowState(**result)

    if state.halted:
        print(f"[showrunner] HALTED: {state.halt_reason}")
        sys.exit(1)

    print(f"\n[showrunner] DONE → {state.final_video}")
    print(f"[showrunner] spent: ${state.spent_usd:.4f}")

    if args.dump_state:
        print(json.dumps(state.model_dump(), indent=2, ensure_ascii=False))


def _print_keyframe_review(state: ShowState) -> None:
    print(f"\n{'='*60}")
    print(f"  HUMAN REVIEW — {len(state.shots)} keyframes")
    print(f"  Logline: {state.logline}")
    print(f"{'='*60}")
    for s in state.shots:
        print(f"  Shot {s.index:02d} [{s.shot_type}] {s.action}")
        print(f"    narration: {s.narration!r}")
        print(f"    keyframe:  {s.keyframe}  (VL score: {s.vl_score:.1f})")
    print(f"{'='*60}")
