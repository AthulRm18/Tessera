"""Live `tessera run` must refuse to start without a real provider, distinct models and an API key."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from factory.cli import _live_llm_env, app
from factory.config import FactoryConfig

KEY_VARS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "LLM_API_KEY")


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for var in ("LLM_PROVIDER", "LLM_MODEL", "LLM_SOLVER_PROVIDER", "LLM_SOLVER_MODEL", *KEY_VARS):
        monkeypatch.delenv(var, raising=False)
    return monkeypatch


def _set(monkeypatch: pytest.MonkeyPatch, provider: str, model: str, solver: str, key: bool) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_SOLVER_MODEL", solver)
    if key:
        monkeypatch.setenv("OPENAI_API_KEY", "placeholder-not-a-real-key")


def test_accepts_real_provider_distinct_models_and_key(clean_env: pytest.MonkeyPatch) -> None:
    _set(clean_env, "openai", "gen-model", "solver-model", key=True)
    ok, detail = _live_llm_env(FactoryConfig())
    assert ok
    assert "placeholder" not in detail


@pytest.mark.parametrize(
    "provider, model, solver, key",
    [
        ("mock", "gen-model", "solver-model", True),
        ("openai", "same-model", "same-model", True),
        ("openai", "gen-model", "solver-model", False),
        ("", "gen-model", "solver-model", True),
    ],
)
def test_rejects_mock_shared_model_missing_key_or_provider(
    clean_env: pytest.MonkeyPatch, provider: str, model: str, solver: str, key: bool
) -> None:
    _set(clean_env, provider, model, solver, key)
    ok, _ = _live_llm_env(FactoryConfig())
    assert not ok


def test_live_run_exits_before_any_work_without_llm_env(tmp_path: Path, clean_env: pytest.MonkeyPatch) -> None:
    clean_env.chdir(tmp_path)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("repo:\n  path: .\n  base_ref: HEAD\n  docker_image: 'img:tag'\n", encoding="utf-8")

    res = CliRunner().invoke(app, ["run", "-n", "1", "--config", str(cfg_file)])

    assert res.exit_code == 1
    assert "tessera doctor --live" in res.output
    assert not (tmp_path / "runs").exists()
