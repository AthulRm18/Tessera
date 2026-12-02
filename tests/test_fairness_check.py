"""scripts/fairness_check.py: asserted messages must be worded in the task."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "fairness_check", Path(__file__).resolve().parents[1] / "scripts" / "fairness_check.py"
)
fairness = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(fairness)

INSTRUCTION = "Raise an error saying the value exceeds the configured maximum."
VOCAB = {"error", "invalid", "value"}


def test_accepts_messages_worded_in_instruction_inputs_or_repo() -> None:
    test_source = '''
import pytest
def test_limit():
    run("--limit", "banana split")
    assert "value exceeds the configured maximum" in out  # words from the instruction
    assert "invalid value" in out  # words from the repo's own source
    assert "banana split" in out  # words from the test's own inputs
    with pytest.raises(ValueError, match="exceeds maximum"):
        pass
'''
    checked, unfair = fairness.check_test_file(test_source, INSTRUCTION, VOCAB)
    assert unfair == [], unfair
    assert checked == 4


def test_rejects_message_with_wording_the_agent_was_never_told() -> None:
    test_source = '''
def test_limit():
    assert "value exceeds the configured maximum" in out
    assert "quota overflow detected" in out
'''
    checked, unfair = fairness.check_test_file(test_source, INSTRUCTION, VOCAB)
    assert checked == 2
    assert [u["unknown_words"] for u in unfair] == [["detected", "overflow", "quota"]]


def test_single_word_messages_are_not_checked() -> None:
    checked, unfair = fairness.check_test_file('def t():\n    assert "zebra" in out\n', INSTRUCTION, VOCAB)
    assert (checked, unfair) == (0, [])
