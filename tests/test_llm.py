"""Tests for factory/llm.py — uses mock provider only. Never makes real LLM calls."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from factory.llm import UsageLedger, call_llm, _cache_key, _cache_path, _save_cache


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_cache(tmp_path: Path) -> Path:
    return tmp_path / "cache"


@pytest.fixture()
def ledger(tmp_path: Path) -> UsageLedger:
    return UsageLedger(ledger_path=tmp_path / "ledger.json")


@pytest.fixture(autouse=True)
def mock_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force mock provider for all tests."""
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("LLM_MODEL", "mock-model")


# ---------------------------------------------------------------------------
# Basic call
# ---------------------------------------------------------------------------

def test_mock_returns_json(tmp_cache: Path, ledger: UsageLedger) -> None:
    result = call_llm(
        [{"role": "user", "content": "hello"}],
        ledger=ledger,
        cache_dir=tmp_cache,
        expect_json=True,
    )
    assert isinstance(result, dict)
    assert result.get("mock") is True


def test_mock_records_in_ledger(tmp_cache: Path, ledger: UsageLedger) -> None:
    call_llm([{"role": "user", "content": "hello"}], ledger=ledger, cache_dir=tmp_cache)
    assert ledger.calls == 1
    assert ledger.mock_calls == 1
    assert ledger.mock_provider_used is True


# ---------------------------------------------------------------------------
# Disk cache
# ---------------------------------------------------------------------------

def test_cache_hit_on_second_call(tmp_cache: Path, ledger: UsageLedger) -> None:
    msgs = [{"role": "user", "content": "cache test"}]
    call_llm(msgs, ledger=ledger, cache_dir=tmp_cache)
    call_llm(msgs, ledger=ledger, cache_dir=tmp_cache)
    assert ledger.calls == 2
    assert ledger.cache_hits == 1


def test_different_messages_different_cache_keys(tmp_cache: Path, ledger: UsageLedger) -> None:
    call_llm([{"role": "user", "content": "msg A"}], ledger=ledger, cache_dir=tmp_cache)
    call_llm([{"role": "user", "content": "msg B"}], ledger=ledger, cache_dir=tmp_cache)
    assert ledger.cache_hits == 0
    assert ledger.calls == 2


def test_cache_file_created(tmp_cache: Path, ledger: UsageLedger) -> None:
    msgs = [{"role": "user", "content": "file test"}]
    call_llm(msgs, ledger=ledger, cache_dir=tmp_cache)
    key = _cache_key("mock-model", msgs, {"max_tokens": 4096, "temperature": 0.2})
    assert _cache_path(tmp_cache, key).exists()


# ---------------------------------------------------------------------------
# JSON parsing
# ---------------------------------------------------------------------------

def test_json_with_markdown_fence(tmp_cache: Path, ledger: UsageLedger, monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM wrapping JSON in ```json ... ``` fences is stripped correctly."""
    raw = '```json\n{"key": "value"}\n```'
    # Inject a fake cache entry
    msgs = [{"role": "user", "content": "fence test"}]
    key = _cache_key("mock-model", msgs, {"max_tokens": 4096, "temperature": 0.2})
    _save_cache(_cache_path(tmp_cache, key), {"content": raw, "input_tokens": 5, "output_tokens": 5})
    result = call_llm(msgs, ledger=ledger, cache_dir=tmp_cache)
    assert result == {"key": "value"}


def test_invalid_json_raises_value_error(tmp_cache: Path, ledger: UsageLedger) -> None:
    msgs = [{"role": "user", "content": "bad json test"}]
    key = _cache_key("mock-model", msgs, {"max_tokens": 4096, "temperature": 0.2})
    _save_cache(_cache_path(tmp_cache, key), {"content": "not json at all", "input_tokens": 1, "output_tokens": 1})
    with pytest.raises(ValueError, match="not valid JSON"):
        call_llm(msgs, ledger=ledger, cache_dir=tmp_cache)


# ---------------------------------------------------------------------------
# expect_json=False
# ---------------------------------------------------------------------------

def test_expect_json_false_returns_raw(tmp_cache: Path, ledger: UsageLedger) -> None:
    result = call_llm(
        [{"role": "user", "content": "raw"}],
        ledger=ledger,
        cache_dir=tmp_cache,
        expect_json=False,
    )
    assert "content" in result
    assert isinstance(result["content"], str)


# ---------------------------------------------------------------------------
# Unknown provider
# ---------------------------------------------------------------------------

def test_unknown_provider_raises(tmp_cache: Path, ledger: UsageLedger, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "nonexistent_provider")
    with pytest.raises(RuntimeError, match="Unknown LLM provider"):
        call_llm([{"role": "user", "content": "hi"}], ledger=ledger, cache_dir=tmp_cache)


# ---------------------------------------------------------------------------
# Ledger summary
# ---------------------------------------------------------------------------

def test_ledger_summary_keys(tmp_cache: Path, ledger: UsageLedger) -> None:
    call_llm([{"role": "user", "content": "s"}], ledger=ledger, cache_dir=tmp_cache)
    s = ledger.summary()
    assert "total_calls" in s
    assert "cache_hits" in s
    assert "mock_calls" in s
    assert "total_cost_usd" in s


def test_ledger_written_to_disk(tmp_path: Path, tmp_cache: Path) -> None:
    ledger_path = tmp_path / "ledger.json"
    l = UsageLedger(ledger_path=ledger_path)
    call_llm([{"role": "user", "content": "disk"}], ledger=l, cache_dir=tmp_cache)
    assert ledger_path.exists()
    data = json.loads(ledger_path.read_text())
    assert data["total_calls"] == 1


def test_replay_determinism_all_prompt_types_across_environments() -> None:
    """Every Tessera prompt type must hash identically across Windows/Linux, times, temp dirs, ports, run IDs, and set orders."""
    from factory.gates_advanced import FAIRNESS_AUDIT_SYSTEM_PROMPT, SOLVER_SYSTEM_PROMPT
    from factory.generator import REPAIR_SYSTEM_PROMPT, REQUIREMENTS_SYSTEM_PROMPT, IMPLEMENTATION_SYSTEM_PROMPT
    from factory.planner import PLAN_SYSTEM_PROMPT

    params = {"max_tokens": 4096, "temperature": 0.2, "reasoning_effort": "medium"}

    prompt_pairs = [
        # 1. Planner prompt
        (
            PLAN_SYSTEM_PROMPT,
            "Module: src/click/core.py\nrun_id=2026-11-29__10-00-00\nTimestamp: 2026-11-29T10:00:00Z\nTarget Symbols: def invoke",
            "Module: src/click/core.py\r\nrun_id=2026-11-30__23-59-59\r\nTimestamp: 2026-11-30 23:59:59+05:30\r\nTarget Symbols: def invoke",
        ),
        # 2. Requirements prompt
        (
            REQUIREMENTS_SYSTEM_PROMPT,
            "Task Title: Chain check\nrun_id: 2026-11-29__10-00-00\nSymbol source:\ndef foo(): pass\n",
            "Task Title: Chain check\r\nrun_id: 2026-12-01__01-02-03\r\nSymbol source:\r\ndef foo(): pass\r\n",
        ),
        # 3. Implementation prompt
        (
            IMPLEMENTATION_SYSTEM_PROMPT,
            "Module: src/click/core.py\nBase:\ndef foo(): pass\nRef: runs/click/2026-11-29__10-00-00\n",
            "Module: src/click/core.py\r\nBase:\r\ndef foo(): pass\r\nRef: runs/click/2026-12-01__12-34-56\r\n",
        ),
        # 4. Repair prompt
        (
            REPAIR_SYSTEM_PROMPT,
            (
                f"Failing Gate: G2\n{chr(92).join(['C:', 'Users', 'alice', 'AppData', 'Local', 'Temp', 'tessera_9f8a2', 'test_x.py'])}\n"
                "pytest-of-alice | failed in 1.84s (duration: 1840ms) at <obj 0x7ff91a2b3000>\n"
                "Server http://127.0.0.1:49152 | Tests: {'test_b', 'test_a', 'test_c'}"
            ),
            (
                "Failing Gate: G2\r\n/tmp/tessera_z10p9/test_x.py\r\n"
                "pytest-of-root | failed in 12.09s (duration: 92ms) at <obj 0x104c8f000>\r\n"
                "Server http://127.0.0.1:55101 | Tests: {'test_c', 'test_a', 'test_b'}"
            ),
        ),
        # 5. G7 Solver prompt
        (
            SOLVER_SYSTEM_PROMPT,
            "Spec\nAttempt 1 elapsed=3.14s on http://localhost:41001\nregressions: {'r2', 'r1'}\n",
            "Spec\r\nAttempt 1 elapsed=9.87s on http://localhost:52999\r\nregressions: {'r1', 'r2'}\r\n",
        ),
        # 6. G7 Fairness Audit prompt
        (
            FAIRNESS_AUDIT_SYSTEM_PROMPT,
            "Failure Output:\n=== 1 failed in 0.42s ===\n/var/folders/aa/bb/cc/tessera_xyz/test_a.py object at 0xdeadbeef",
            f"Failure Output:\r\n=== 1 failed in 4.19s ===\r\n{chr(92).join(['C:', 'Users', 'bob', 'AppData', 'Local', 'Temp', 'tessera_qrs', 'test_a.py'])} object at 0x12345678",
        ),
    ]

    for idx, (sys_prompt, env_a, env_b) in enumerate(prompt_pairs):
        k_a = _cache_key("gpt-6.1-terra", [{"role": "system", "content": sys_prompt}, {"role": "user", "content": env_a}], params)
        k_b = _cache_key("gpt-6.1-terra", [{"role": "system", "content": sys_prompt}, {"role": "user", "content": env_b}], params)
        assert k_a == k_b, f"Prompt pair #{idx + 1} cache key drifted across environments"


def test_normalize_before_slicing_prevents_duration_shift() -> None:
    """Long pytest outputs differing in duration digit length or regression dot lines must slice identically."""
    from factory.llm import normalize_prompt_for_cache

    header = "FAIL tests/feature/test_x.py::test_a\nAssertionError: mismatch\n" + ("x" * 5000) + "\n"
    out_fast = header + ("." * 200) + "\n=== 1 failed, 2434 passed in 4.21s ===\n"
    out_slow = header + ("." * 200) + "\n=== 1 failed, 2434 passed in 19.28s ===\n"

    sliced_fast = normalize_prompt_for_cache(out_fast)[:4500]
    sliced_slow = normalize_prompt_for_cache(out_slow)[:4500]
    assert sliced_fast == sliced_slow
    assert _cache_key("gpt-6.1-terra", [{"role": "user", "content": sliced_fast}], {}) == _cache_key(
        "gpt-6.1-terra", [{"role": "user", "content": sliced_slow}], {}
    )
