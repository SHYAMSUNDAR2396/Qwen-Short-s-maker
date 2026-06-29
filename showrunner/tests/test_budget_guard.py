"""Budget guardrail: run must halt before video when ledger exceeds cap."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import os
os.environ["SHOWRUNNER_MOCK"] = "1"

import pytest
from showrunner.budget import BudgetExceeded, BudgetLedger
from showrunner import config as cfg


def test_guard_allows_within_cap():
    ledger = BudgetLedger(cap_usd=10.0)
    ledger.charge("test", 5.0)
    ledger.guard(4.0)  # 5.0 + 4.0 = 9.0 < 10.0 — should not raise


def test_guard_raises_when_over_cap():
    ledger = BudgetLedger(cap_usd=10.0)
    ledger.charge("test", 9.50)
    with pytest.raises(BudgetExceeded):
        ledger.guard(1.0)  # 9.50 + 1.0 = 10.50 > 10.0


def test_video_node_halts_on_budget():
    """video.run_draft should halt state when ledger is nearly exhausted."""
    from showrunner.agents import video
    from showrunner.state import Character, Shot, ShowState

    shots = [
        Shot(index=i, shot_type="wide", camera="static",
             action="walks", narration="line",
             keyframe="out/keyframes/shot_00.png")
        for i in range(3)
    ]
    state = ShowState(
        brief="test", character=Character(name="A", description="woman"),
        shots=shots,
    )
    ledger = BudgetLedger(cap_usd=0.01)  # effectively zero budget
    result = video.run_draft(state, ledger, out_dir="/tmp/sr_test")
    assert result.halted
    assert "Budget cap" in result.halt_reason


def test_summary_format():
    ledger = BudgetLedger(cap_usd=10.0)
    ledger.charge_video("wan2.2-i2v-flash", "480p", 5)
    ledger.charge_image("qwen-image")
    s = ledger.summary()
    assert "TOTAL" in s
    assert "$" in s
