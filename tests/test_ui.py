"""Tests for the lightweight `tessera ui` menu."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

from factory import ui
from factory.config import FactoryConfig


def _console() -> tuple[Console, io.StringIO]:
    buf = io.StringIO()
    return Console(file=buf, width=120, force_terminal=False, color_system=None), buf


def _cfg(tmp_path: Path) -> FactoryConfig:
    cfg = FactoryConfig()
    cfg.output.samples_dir = str(tmp_path / "samples")
    return cfg


def _make_sample(tmp_path: Path, task_id: str, report: dict[str, Any] | None) -> None:
    pkg = tmp_path / "samples" / task_id
    (pkg / "solution").mkdir(parents=True)
    (pkg / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")
    (pkg / "instruction.md").write_text("# Add aliases\n", encoding="utf-8")
    (pkg / "solution" / "reference.patch").write_text("+new line\n", encoding="utf-8")
    if report is not None:
        ev = tmp_path / "evidence" / task_id
        ev.mkdir(parents=True)
        (ev / "validation_report.json").write_text(json.dumps(report), encoding="utf-8")


ACCEPTED_REPORT = {
    "accepted": True,
    "difficulty_label": "",
    "gates": {
        "Precheck_patch": {"passed": True},
        "Precheck_base_ratio": {"fail_ratio": 1.0},
        "G1": {"passed": True, "evidence": "Patch applied cleanly; syntax ok"},
        "G6": {"passed": True, "killed": 9, "mutants": 9},
        "Harbor_official": {"passed": True, "nop": {"reward": 0.0}, "oracle": {"reward": 1.0}},
        "G7_solver": {"passed": True, "notes": "model=m | reward=1.0"},
    },
}


def test_non_interactive_prints_commands_and_never_reads_input(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("input() called without a terminal"))
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=False)
    out = buf.getvalue()
    assert "Tessera" in out
    assert "uv run tessera doctor" in out
    assert "uv run tessera run -n 1 --replay -o jobs/demo_replay" in out


def test_render_task_shows_recorded_gates_and_marks_failures() -> None:
    console, buf = _console()
    console.print(ui.render_task("task_a", ACCEPTED_REPORT))
    out = buf.getvalue()
    assert "accepted" in out
    assert "✓ 9/9 mutants caught" in out
    assert "nop 0.0 · oracle 1.0" in out

    rejected = {"accepted": False, "gates": {"G1": {"passed": True}, "G2": {"passed": False, "evidence": "passes on base"}}}
    console, buf = _console()
    console.print(ui.render_task("task_b", rejected))
    out = buf.getvalue()
    assert "rejected" in out
    assert "✗ passes on base" in out


def test_render_task_flags_missing_report_and_post_audit_note(tmp_path: Path) -> None:
    console, buf = _console()
    console.print(ui.render_task("task_x", None, evidence_dir=tmp_path))
    assert "no recorded validation report" in buf.getvalue()

    (tmp_path / "task_y").mkdir()
    (tmp_path / "task_y" / "POST_AUDIT_NOTE.md").write_text("edited", encoding="utf-8")
    console, buf = _console()
    console.print(ui.render_task("task_y", ACCEPTED_REPORT, evidence_dir=tmp_path))
    assert "edited after this report" in buf.getvalue()


def test_menu_runs_command_with_timeout_then_quits(tmp_path: Path, monkeypatch) -> None:
    calls: list[tuple[list[str], float]] = []

    def _fake_run(argv: list[str], timeout: float, check: bool) -> Any:
        calls.append((argv, timeout))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(ui.subprocess, "run", _fake_run)
    answers = iter(["9", "1", "q"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)

    assert len(calls) == 1
    argv, timeout = calls[0]
    assert argv[-3:] == ["doctor", "--config", "config.yaml"]
    assert timeout == 300
    assert "unknown choice" in buf.getvalue()
    assert "✓ done" in buf.getvalue()


def test_run_action_reports_timeout_and_nonzero_exit(monkeypatch) -> None:
    action = ui.Action("1", "x", "nothing", ("doctor",), 5)

    def _timeout(argv: list[str], timeout: float, check: bool) -> Any:
        raise subprocess.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(ui.subprocess, "run", _timeout)
    console, buf = _console()
    assert ui.run_action(console, action, "config.yaml") == 124
    assert "timed out after 5s" in buf.getvalue()

    monkeypatch.setattr(ui.subprocess, "run", lambda argv, timeout, check: subprocess.CompletedProcess(argv, 1))
    console, buf = _console()
    assert ui.run_action(console, action, "config.yaml") == 1
    assert "✗ exited with code 1" in buf.getvalue()


def test_sample_browser_reads_committed_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _make_sample(tmp_path, "task_001_demo", ACCEPTED_REPORT)
    _make_sample(tmp_path, "task_002_noreport", None)
    answers = iter(["3", "1", "i", "d", "b", "2", "b", "b", "q"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)
    out = buf.getvalue()
    assert "2 sample tasks" in out
    assert "9/9 mutants caught" in out
    assert "Add aliases" in out
    assert "+new line" in out
    assert "no recorded validation report" in out


def test_demo_keeps_native_execution_guard(monkeypatch) -> None:
    from typer.testing import CliRunner

    from factory import cli

    seen: dict[str, Any] = {}
    monkeypatch.setattr(cli, "run", lambda **kwargs: seen.update(kwargs))
    res = CliRunner().invoke(cli.app, ["demo", "--replay"])
    assert res.exit_code == 0, res.output
    assert seen["unsafe_native"] is False
