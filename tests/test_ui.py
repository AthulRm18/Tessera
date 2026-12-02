"""Tests for the lightweight `tessera ui` menu."""

from __future__ import annotations

import io
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

from factory import ui
from factory.config import FactoryConfig

PATCH = """diff --git a/src/pkg/mod.py b/src/pkg/mod.py
index 111..222 100644
--- a/src/pkg/mod.py
+++ b/src/pkg/mod.py
@@ -10,3 +10,4 @@ def f():
     keep = 1
-    old = 2
+    new = 2
+    extra = 3
     tail = 4
"""

def test_logo_rows_stay_aligned_when_centred() -> None:
    console = Console(width=40, file=io.StringIO(), color_system=None)
    console.print(ui.render_logo())
    rows = console.file.getvalue().splitlines()  # type: ignore[attr-defined]
    offset = (40 - 2 * len(ui.LOGO_HALF[0])) // 2
    expected = [(" " * offset + h + h[::-1]).rstrip() for h in ui.LOGO_HALF]
    assert [r.rstrip() for r in rows] == expected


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


def _console(width: int = 120) -> tuple[Console, io.StringIO]:
    buf = io.StringIO()
    return Console(file=buf, width=width, force_terminal=False, color_system=None), buf


def _cfg(tmp_path: Path) -> FactoryConfig:
    cfg = FactoryConfig()
    cfg.output.samples_dir = str(tmp_path / "samples")
    cfg.output.runs_dir = str(tmp_path / "runs")
    return cfg


def _make_sample(tmp_path: Path, task_id: str, report: dict[str, Any] | None) -> None:
    pkg = tmp_path / "samples" / task_id
    (pkg / "solution").mkdir(parents=True)
    (pkg / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")
    (pkg / "instruction.md").write_text("# Add aliases\n", encoding="utf-8")
    (pkg / "solution" / "reference.patch").write_text(PATCH, encoding="utf-8")
    (pkg / "tests" / "feature").mkdir(parents=True)
    (pkg / "tests" / "fail_to_pass.json").write_text(json.dumps(["t::a", "t::b"]), encoding="utf-8")
    (pkg / "tests" / "pass_to_pass.json").write_text(json.dumps(["old::x"]), encoding="utf-8")
    (pkg / "tests" / "feature" / "test_aliases.py").write_text("def test_alias_maps():\n    assert True\n", encoding="utf-8")
    if report is not None:
        ev = tmp_path / "evidence" / task_id
        ev.mkdir(parents=True)
        (ev / "validation_report.json").write_text(json.dumps(report), encoding="utf-8")


def _feed(monkeypatch, answers: list[str]) -> None:
    it = iter(answers)
    monkeypatch.setattr("builtins.input", lambda *_: next(it))


def _record_runs(monkeypatch) -> list[tuple[list[str], float]]:
    calls: list[tuple[list[str], float]] = []

    def _fake_run(argv: list[str], timeout: float, check: bool) -> Any:
        calls.append((argv, timeout))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(ui.subprocess, "run", _fake_run)
    return calls


def test_non_interactive_prints_commands_and_never_reads_input(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("input() called without a terminal"))
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=False)
    out = buf.getvalue()
    assert "Verified coding tasks for AI agents" in out and "Welcome" not in out
    assert "uv run tessera doctor" in out
    assert "uv run tessera run -n 1 --replay -o jobs/demo_replay" in out
    assert "uv run pytest tests/ -q" in out
    assert "uv run tessera run -n 1 -o jobs/ui_batch" in out


def test_header_reads_latest_real_run_and_stacks_when_narrow(tmp_path: Path) -> None:
    runs = tmp_path / "evidence" / "runs"
    for name, run_id, replay in (("a", "2026-11-30__00-00-00", False), ("b", "2026-11-30__09-00-00", False), ("c", "2026-12-01__00-00-00", True)):
        (runs / name).mkdir(parents=True)
        (runs / name / "run_summary.json").write_text(
            json.dumps({"run_id": run_id, "replay": replay, "accepted": 5, "n_targeted": 5, "rejected": 7}), encoding="utf-8"
        )
    summary = ui.latest_run_summary(_cfg(tmp_path), evidence_dir=tmp_path / "evidence")
    assert summary is not None and summary["run_id"] == "2026-11-30__09-00-00"

    for width in (120, 60):
        console, buf = _console(width)
        console.print(ui.render_header(5, summary, width))
        out = buf.getvalue()
        assert "5 of 5 tasks accepted · 7 rejected" in out
        assert out.index("Check your setup") < out.index("View recorded results") < out.index("Browse the 5 sample tasks")
        assert max(len(line) for line in out.splitlines()) <= width

    console, buf = _console()
    console.print(ui.render_header(0, None, 120))
    assert "No recorded runs yet." in buf.getvalue()


def test_find_action_accepts_number_slash_name_and_unique_prefix(tmp_path: Path) -> None:
    actions = ui.build_actions(_cfg(tmp_path))
    assert ui.find_action(actions, "6").slash == "/verify"  # type: ignore[union-attr]
    assert ui.find_action(actions, "/results").key == "2"  # type: ignore[union-attr]
    assert ui.find_action(actions, "samples").key == "3"  # type: ignore[union-attr]
    assert ui.find_action(actions, "/rep").key == "7"  # type: ignore[union-attr]
    assert ui.find_action(actions, "/gen").key == "8"  # type: ignore[union-attr]
    assert ui.find_action(actions, "/re") is None  # ambiguous: /results, /rejected, /replay
    assert ui.find_action(actions, "9") is None


def test_render_task_shows_recorded_gates_and_marks_failures() -> None:
    console, buf = _console()
    console.print(ui.render_task("task_a", ACCEPTED_REPORT))
    out = buf.getvalue()
    assert "Checks(task_a)  accepted" in out
    assert "⎿ ✔ Prechecks" in out
    assert "9/9 mutants caught" in out
    assert "nop 0.0 · oracle 1.0" in out

    rejected = {"accepted": False, "gates": {"G1": {"passed": True}, "G2": {"passed": False, "evidence": "passes on base"}}}
    console, buf = _console()
    console.print(ui.render_task("task_b", rejected))
    out = buf.getvalue()
    assert "rejected" in out
    assert "✘ G2 fail→pass" in out
    assert "passes on base" in out


def test_render_task_flags_missing_report_and_post_audit_note(tmp_path: Path) -> None:
    console, buf = _console()
    console.print(ui.render_task("task_x", None, evidence_dir=tmp_path))
    assert "no recorded validation report" in buf.getvalue()

    (tmp_path / "task_y").mkdir()
    (tmp_path / "task_y" / "POST_AUDIT_NOTE.md").write_text("edited", encoding="utf-8")
    console, buf = _console()
    console.print(ui.render_task("task_y", ACCEPTED_REPORT, evidence_dir=tmp_path))
    assert "edited after this report" in buf.getvalue()


def test_parse_patch_numbers_lines_and_counts_changes() -> None:
    (fd,) = ui.parse_patch(PATCH)
    assert fd.path == "src/pkg/mod.py"
    assert (fd.added, fd.removed) == (2, 1)
    assert fd.rows == [
        ("ctx", 10, "    keep = 1"),
        ("del", 11, "    old = 2"),
        ("add", 11, "    new = 2"),
        ("add", 12, "    extra = 3"),
        ("ctx", 13, "    tail = 4"),
    ]
    console, buf = _console(60)
    console.print(ui.render_diff(PATCH, 60))
    out = buf.getvalue()
    assert "Update(src/pkg/mod.py)" in out
    assert "2 additions, 1 removals" in out
    assert "    11 + " in out


def test_menu_runs_quick_command_without_confirmation(tmp_path: Path, monkeypatch) -> None:
    calls = _record_runs(monkeypatch)
    _feed(monkeypatch, ["9", "1", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)

    assert len(calls) == 1
    argv, timeout = calls[0]
    assert argv[-3:] == ["doctor", "--config", "config.yaml"]
    assert timeout == 300
    out = buf.getvalue()
    assert "unknown choice" in out
    assert "Bash(uv run tessera doctor)" in out
    assert "✓ done in" in out


def test_slow_actions_need_confirmation(tmp_path: Path, monkeypatch) -> None:
    calls = _record_runs(monkeypatch)
    _feed(monkeypatch, ["/verify", "2", "/replay", "", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)

    out = buf.getvalue()
    assert "Do you want to proceed?" in out
    assert "cancelled" in out
    assert len(calls) == 1
    argv = calls[0][0][-8:]
    assert argv[:5] == ["run", "-n", "1", "--replay", "-o"] and argv[6:] == ["--config", "config.yaml"]
    assert re.fullmatch(r"jobs/demo_replay_\d{8}-\d{6}", argv[5])


def test_output_actions_get_a_new_folder_each_time() -> None:
    replay = ui.Action("7", "/replay", "x", "", ("run", "-n", "1", "--replay", "-o", "jobs/demo_replay"), 5)
    fresh = ui.with_fresh_output(replay)
    assert fresh.args[:5] == replay.args[:5]
    assert re.fullmatch(r"jobs/demo_replay_\d{8}-\d{6}", fresh.args[5])
    doctor = ui.Action("1", "/setup", "x", "", ("doctor",), 5)
    assert ui.with_fresh_output(doctor) is doctor


def test_run_action_reports_timeout_and_nonzero_exit(monkeypatch) -> None:
    action = ui.Action("1", "/setup", "x", "", ("doctor",), 5)

    def _timeout(argv: list[str], timeout: float, check: bool) -> Any:
        raise subprocess.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(ui.subprocess, "run", _timeout)
    console, buf = _console()
    assert ui.run_action(console, action, "config.yaml") == 124
    assert "timed out after 5s" in buf.getvalue()

    monkeypatch.setattr(ui.subprocess, "run", lambda argv, timeout, check: subprocess.CompletedProcess(argv, 1))
    console, buf = _console()
    assert ui.run_action(console, action, "config.yaml") == 1
    assert "✗ exited with code 1 after" in buf.getvalue()


def test_sample_browser_reads_committed_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _make_sample(tmp_path, "task_001_demo", ACCEPTED_REPORT)
    _make_sample(tmp_path, "task_002_noreport", None)
    _feed(monkeypatch, ["/samples", "1", "i", "t", "f", "d", "b", "2", "b", "b", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)
    out = buf.getvalue()
    assert "Browse the 2 sample tasks" in out
    assert "9/9 mutants caught" in out
    assert "Add aliases" in out
    assert "2 tests · new feature tests" in out
    assert "1 tests · existing Click tests" in out
    assert "def test_alias_maps" in out
    assert "tests/feature/test_aliases.py" in out
    assert 'schema_version = "1.4"' in out
    assert "extra = 3" in out
    assert "no recorded validation report" in out


def test_demo_keeps_native_execution_guard(monkeypatch) -> None:
    from typer.testing import CliRunner

    from factory import cli

    seen: dict[str, Any] = {}
    monkeypatch.setattr(cli, "run", lambda **kwargs: seen.update(kwargs))
    res = CliRunner().invoke(cli.app, ["demo", "--replay"])
    assert res.exit_code == 0, res.output
    assert seen["unsafe_native"] is False


def test_tests_action_runs_pytest_not_tessera(tmp_path: Path, monkeypatch) -> None:
    calls = _record_runs(monkeypatch)
    _feed(monkeypatch, ["/tests", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "custom.yaml", console=console, interactive=True)
    assert calls[0][0][1:] == ["-m", "pytest", "tests/", "-q"]
    assert "Bash(uv run pytest tests/ -q)" in buf.getvalue()


def test_generate_asks_task_count_then_confirms(tmp_path: Path, monkeypatch) -> None:
    calls = _record_runs(monkeypatch)
    _feed(monkeypatch, ["/generate", "3", "1", "/generate", "99", "/generate", "", "2", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)
    out = buf.getvalue()
    assert len(calls) == 1
    argv = calls[0][0][-7:]
    assert argv[:4] == ["run", "-n", "3", "-o"] and argv[5:] == ["--config", "config.yaml"]
    assert re.fullmatch(r"jobs/ui_batch_\d{8}-\d{6}", argv[4])
    assert f"uv run tessera run -n 3 -o {argv[4]}" in out
    assert "costs money" in out
    assert out.count("cancelled") == 2  # an out-of-range count, then "No" at the permission box


def _make_rejected(root: Path, task_id: str, gate: str, with_files: bool) -> None:
    folder = root / "evidence" / "rejected" / task_id
    folder.mkdir(parents=True)
    info = {
        "title": "Bounded reads",
        "reason": "Official Harbor check failed:\n nop reward=None",
        "first_failing_gate": gate,
        "gates": {"G1": {"passed": True}, gate: {"passed": False, "evidence": "crashed"}},
    }
    (folder / "rejected.json").write_text(json.dumps(info), encoding="utf-8")
    if with_files:
        (folder / "requirements.md").write_text("# Bounded reads requirement\n", encoding="utf-8")
        (folder / "reference.patch").write_text(PATCH, encoding="utf-8")


def test_rejected_browser_shows_failing_gate_reason_and_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _make_rejected(tmp_path, "task_006_bounded", "G3", with_files=True)
    _make_rejected(tmp_path, "task_008_nofiles", "G5", with_files=False)
    _feed(monkeypatch, ["/rejected", "1", "r", "d", "b", "2", "r", "b", "b", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)
    out = buf.getvalue()
    assert "task_006_bounded" in out and "failed at G3" in out and "failed at G5" in out
    assert "Checks(task_006_bounded)  rejected" in out
    assert "✘ G3 regressions" in out
    assert "✗ Official Harbor check failed: nop reward=None" in out
    assert "Bounded reads requirement" in out
    assert "extra = 3" in out
    assert "unknown choice" in out  # task_008 has no requirements.md


def test_rejected_browser_reports_missing_folder(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _feed(monkeypatch, ["/rejected", "q"])
    console, buf = _console()
    ui.main(_cfg(tmp_path), "config.yaml", console=console, interactive=True)
    assert "no rejected tasks in evidence/rejected/" in buf.getvalue()


def test_bare_tessera_opens_menu_only_at_a_terminal(monkeypatch) -> None:
    from typer.testing import CliRunner

    from factory import cli

    opened: list[str] = []
    monkeypatch.setattr(cli, "ui", lambda config: opened.append(config))

    monkeypatch.setattr(cli, "_interactive_terminal", lambda: True)
    res = CliRunner().invoke(cli.app, [])
    assert res.exit_code == 0, res.output
    assert opened == ["config.yaml"]

    monkeypatch.setattr(cli, "_interactive_terminal", lambda: False)
    res = CliRunner().invoke(cli.app, [])
    assert res.exit_code == 0, res.output
    assert opened == ["config.yaml"]  # not opened again
    assert "doctor" in res.output and "verify" in res.output


def test_subcommands_never_open_the_menu(monkeypatch) -> None:
    from typer.testing import CliRunner

    from factory import cli

    monkeypatch.setattr(cli, "_interactive_terminal", lambda: True)
    monkeypatch.setattr(cli, "ui", lambda config: pytest.fail("menu opened for a subcommand"))
    monkeypatch.setattr(cli, "run", lambda **kwargs: None)
    assert CliRunner().invoke(cli.app, ["demo", "--replay"]).exit_code == 0
