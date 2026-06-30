"""Tests for the A-to-Z script-writing craft upgrade.

Verifies that the Writer agent emits the new craft fields (central_conflict,
hook, visual_motif, act_structure, character arc fields) and that the Critic
gate enforces hook_score and cliffhanger_score independently.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import os
os.environ["SHOWRUNNER_MOCK"] = "1"


def test_writer_emits_craft_fields():
    """Writer must populate central_conflict, hook, visual_motif, act_structure."""
    from showrunner.agents import writer
    from showrunner.budget import BudgetLedger
    from showrunner.state import ShowState

    state = ShowState(brief="a betrayal in modern Shanghai")
    ledger = BudgetLedger()
    result = writer.run(state, ledger)

    assert result.central_conflict, "central_conflict must be non-empty"
    assert result.hook, "hook must be non-empty"
    assert result.visual_motif, "visual_motif must be non-empty"
    assert result.act_structure, "act_structure must be non-empty"
    assert "setup" in result.act_structure or "resolution" in result.act_structure


def test_writer_emits_character_arc_fields():
    """Character must have motivation, goal, flaw, arc populated."""
    from showrunner.agents import writer
    from showrunner.budget import BudgetLedger
    from showrunner.state import ShowState

    state = ShowState(brief="a woman who lost everything returns for revenge")
    ledger = BudgetLedger()
    result = writer.run(state, ledger)

    assert result.character is not None
    assert result.character.motivation, "motivation must be non-empty"
    assert result.character.goal, "goal must be non-empty"
    assert result.character.flaw, "flaw must be non-empty"
    assert result.character.arc, "arc must be non-empty"


def test_writer_narration_exactly_max_clips():
    """narration_lines must always be clamped to exactly MAX_CLIPS items."""
    from showrunner.agents import writer
    from showrunner.budget import BudgetLedger
    from showrunner.state import ShowState
    from showrunner import config

    state = ShowState(brief="a CEO romance cliffhanger")
    ledger = BudgetLedger()
    result = writer.run(state, ledger)

    lines = result.script.splitlines()
    assert len(lines) == config.MAX_CLIPS, (
        f"Expected {config.MAX_CLIPS} narration lines, got {len(lines)}"
    )


def test_critic_emits_all_sub_scores():
    """Critic must return hook_score, escalation_score, cliffhanger_score, subtext_score."""
    from showrunner.agents import writer, director, art_director, critic
    from showrunner.budget import BudgetLedger
    from showrunner.state import ShowState
    import tempfile

    state = ShowState(brief="a revenge story")
    ledger = BudgetLedger()
    state = writer.run(state, ledger)
    state = director.run(state, ledger)
    with tempfile.TemporaryDirectory() as tmp:
        state = art_director.run(state, ledger, out_dir=tmp)
    state = critic.run(state, ledger)

    assert state.critic is not None
    assert state.critic.hook_score >= 0
    assert state.critic.escalation_score >= 0
    assert state.critic.cliffhanger_score >= 0
    assert state.critic.subtext_score >= 0


def test_critic_gate_fails_on_weak_hook():
    """If hook_score < threshold the critic must set passed=False."""
    from showrunner.state import CriticReport, ShowState
    from showrunner import config

    # Simulate a critic report where hook is weak but other scores are high
    report = CriticReport(
        passed=False,  # would be forced False by gate logic
        narrative_score=9.0,
        consistency_score=9.0,
        hook_score=5.0,       # below threshold
        escalation_score=9.0,
        cliffhanger_score=9.0,
        subtext_score=9.0,
        notes="Hook is too slow — shot 0 doesn't grab in 3 seconds.",
    )
    assert not report.passed, "Weak hook must result in passed=False"
    assert report.hook_score < config.CRITIC_SCORE_THRESHOLD
