"""End-to-end mock slice: brief → ShowState with final_video set."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import os, tempfile
os.environ["SHOWRUNNER_MOCK"] = "1"


def test_pipeline_pauses_at_human_gate():
    """Without approval, the graph pauses at the human gate before video spend."""
    import showrunner.graph as gmod
    with tempfile.TemporaryDirectory() as tmp:
        gmod._OUT_DIR = tmp
        from showrunner.graph import run_pipeline
        state = run_pipeline(brief="a revenge story", thread_id="test-gate", out_dir=tmp)
        assert state.brief == "a revenge story"
        assert state.logline or state.genre        # writer ran
        assert len(state.shots) == 8               # director + art-director ran
        assert state.final_video is None           # paused before video
        assert all(s.clip is None for s in state.shots)  # no video spend yet


def test_pipeline_auto_approve_produces_mp4():
    """With auto_approve, the full pipeline runs and writes a real MP4."""
    import os
    import showrunner.graph as gmod
    with tempfile.TemporaryDirectory() as tmp:
        gmod._OUT_DIR = tmp
        from showrunner.graph import run_pipeline
        state = run_pipeline(brief="a revenge story", thread_id="test-full",
                             out_dir=tmp, auto_approve=True)
        assert state.final_video is not None
        assert os.path.exists(state.final_video)
        assert all(s.clip for s in state.shots)    # every shot animated
        assert 0 < state.spent_usd < 10.0          # within budget cap, accumulated


def test_writer_agent():
    from showrunner.agents import writer
    from showrunner.budget import BudgetLedger
    from showrunner.state import ShowState

    state = ShowState(brief="a betrayal story set in modern Shanghai")
    ledger = BudgetLedger()
    result = writer.run(state, ledger)
    assert result.logline
    assert result.character is not None
    assert result.character.name
    assert result.script


def test_director_agent():
    from showrunner.agents import director, writer
    from showrunner.budget import BudgetLedger
    from showrunner.state import ShowState

    state = ShowState(brief="a revenge story")
    ledger = BudgetLedger()
    state = writer.run(state, ledger)
    state = director.run(state, ledger)
    assert len(state.shots) == 8
    for s in state.shots:
        assert s.shot_type in ("wide", "medium", "close-up")
        assert s.duration_s == 5
