"""Critic gate: video node must never be called when critic fails."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import os
os.environ["SHOWRUNNER_MOCK"] = "1"

from showrunner.agents import critic
from showrunner.budget import BudgetLedger
from showrunner.state import Character, CriticReport, Shot, ShowState


def _make_state(critic_passed: bool) -> ShowState:
    return ShowState(
        brief="test",
        logline="test logline",
        genre="romance",
        character=Character(name="Test", description="a woman"),
        shots=[Shot(index=0, shot_type="wide", camera="static", action="stands", narration="hello", keyframe="kf.png", vl_score=9.0)],
        critic=CriticReport(passed=critic_passed, narrative_score=9.0, consistency_score=9.0),
        revision=1,
    )


def test_critic_pass_allows_proceed():
    state = _make_state(critic_passed=True)
    assert not critic.should_retry(state)


def test_critic_fail_triggers_retry():
    state = _make_state(critic_passed=False)
    state = state.model_copy(update={"revision": 1})
    assert critic.should_retry(state)


def test_critic_fail_hits_max_revisions():
    """When MAX_REVISIONS is hit, should_retry returns False."""
    from showrunner import config as cfg
    original = cfg.MAX_REVISIONS
    cfg.MAX_REVISIONS = 2
    state = _make_state(critic_passed=False)
    state = state.model_copy(update={"revision": 2})
    assert not critic.should_retry(state)
    cfg.MAX_REVISIONS = original


def test_critic_node_runs_and_scores():
    """Critic node produces a CriticReport with scores."""
    state = ShowState(
        brief="test",
        logline="test logline",
        genre="drama",
        character=Character(name="A", description="woman"),
        shots=[
            Shot(index=i, shot_type="wide", camera="static",
                 action="walks", narration="line", keyframe="kf.png", vl_score=8.5)
            for i in range(3)
        ],
    )
    ledger = BudgetLedger()
    result = critic.run(state, ledger)
    assert result.critic is not None
    assert 0 <= result.critic.narrative_score <= 10
    assert 0 <= result.critic.consistency_score <= 10
    assert isinstance(result.critic.passed, bool)
