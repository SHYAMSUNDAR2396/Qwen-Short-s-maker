"""Wan retry classification — which failures are worth retrying."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import os
os.environ["SHOWRUNNER_MOCK"] = "1"

from showrunner.clients.wan import _is_retryable


def test_internal_server_error_is_retryable():
    assert _is_retryable("Wan task abc FAILED: Internal server error!") is True


def test_timeout_and_throttle_are_retryable():
    assert _is_retryable("request timed out") is True
    assert _is_retryable("throttled, rate limit exceeded") is True
    assert _is_retryable("DashScope 503 for ...: service unavailable") is True


def test_content_moderation_is_not_retryable():
    assert _is_retryable("content policy risk detected") is False
    assert _is_retryable("input flagged as sensitive by moderation") is False


def test_invalid_parameter_is_not_retryable():
    assert _is_retryable("InvalidParameter: image format is illegal") is False


def test_permanent_hint_wins_over_retryable_hint():
    # A message with both must be treated as permanent (never loop on a block).
    assert _is_retryable("Internal server error: content policy risk") is False


def test_unknown_message_is_not_retryable():
    assert _is_retryable("some totally unrecognized failure") is False
