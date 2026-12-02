"""Tests for judge-facing CLI ergonomics: doctor, verify directory, report, and replay defaults."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from factory.cli import app
from factory.verify import VerifyResult


runner = CliRunner()


def test_doctor_passes_without_api_key_unless_live_flag(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "repo:\n"
        "  path: .\n"
        f"  base_ref: HEAD\n"
        "  test_cmd: pytest\n"
        "  docker_image: ''\n"
        "llm:\n"
        "  key_env: OPENAI_API_KEY\n",
        encoding="utf-8",
    )
    for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "LLM_API_KEY", "LLM_PROVIDER", "LLM_MODEL", "LLM_SOLVER_MODEL"):
        monkeypatch.delenv(k, raising=False)

    monkeypatch.setattr("factory.verify._run_container_cmd", lambda *_a, **_k: type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    monkeypatch.setattr("subprocess.run", lambda *_a, **_k: type("P", (), {"returncode": 0, "stdout": "0.25.0\n", "stderr": ""})())

    res_offline = runner.invoke(app, ["doctor", "--config", str(cfg_file)])
    assert res_offline.exit_code == 0, res_offline.output
    assert "OPTIONAL" in res_offline.output

    res_live = runner.invoke(app, ["doctor", "--live", "--config", str(cfg_file)])
    assert res_live.exit_code == 1
    assert "FAIL" in res_live.output


def test_verify_accepts_parent_directory_of_packages(tmp_path: Path, monkeypatch) -> None:
    samples = tmp_path / "samples"
    for name in ("task_a", "task_b"):
        d = samples / name
        d.mkdir(parents=True)
        (d / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("repo:\n  path: .\n", encoding="utf-8")

    seen: list[str] = []

    def _fake_verify(pkg_dir: Path, _cfg, **_kwargs) -> VerifyResult:
        seen.append(pkg_dir.name)
        return VerifyResult(task_id=pkg_dir.name, passed=True, structural_check=True, container_verified=True)

    monkeypatch.setattr("factory.verify.verify_package", _fake_verify)
    res = runner.invoke(app, ["verify", str(samples), "--config", str(cfg_file)])
    assert res.exit_code == 0, res.output
    assert seen == ["task_a", "task_b"]
    assert "Verification Summary (2 packages)" in res.output


def test_report_renders_committed_evidence_without_local_runs_dir(tmp_path: Path, monkeypatch) -> None:
    ev_dir = tmp_path / "evidence" / "runs" / "batch2"
    ev_dir.mkdir(parents=True)
    (ev_dir / "run_summary.json").write_text(
        '{"run_id": "2026-11-30__01-25-29", "accepted": 5, "n_targeted": 5, "rejected": 7, '
        '"distinctness": {"distinct": true}, "total_tokens": 523237, "estimated_cost_usd": 1.2745, "wall_time_s": 3066.51}',
        encoding="utf-8",
    )
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("output:\n  runs_dir: missing_runs\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    res = runner.invoke(app, ["report", "--config", str(cfg_file)])
    assert res.exit_code == 0, res.output
    assert "2026-11-30__01-25-29" in res.output
    assert "1.2745" in res.output


def test_image_build_hint_points_at_a_committed_package_dockerfile(tmp_path: Path, monkeypatch) -> None:
    from factory.cli import _image_build_hint
    from factory.config import FactoryConfig

    monkeypatch.chdir(tmp_path)
    env_dir = tmp_path / "samples" / "task_a" / "environment"
    env_dir.mkdir(parents=True)
    (env_dir / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    cfg = FactoryConfig()
    cfg.output.samples_dir = "samples"
    cfg.repo.docker_image = "img:tag"
    assert _image_build_hint(cfg) == "Start Docker, then run: docker build -t img:tag samples/task_a/environment"


def test_run_stops_early_when_output_folder_holds_an_earlier_run(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("repo:\n  path: .\n  base_ref: HEAD\n  test_cmd: pytest\n  docker_image: ''\n", encoding="utf-8")
    used = tmp_path / "jobs" / "demo_replay"
    (used / "packages" / "task_001_x").mkdir(parents=True)

    res = runner.invoke(app, ["run", "-n", "1", "--replay", "-o", str(used), "--config", str(cfg_file)])
    assert res.exit_code == 1
    assert "already holds tasks from an earlier run" in res.output
    assert not (used / "runs").exists()


def test_run_accepts_a_new_output_folder_or_a_resumed_run(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("repo:\n  path: .\n  base_ref: HEAD\n  test_cmd: pytest\n  docker_image: ''\n", encoding="utf-8")
    used = tmp_path / "jobs" / "demo_replay"
    (used / "packages" / "task_001_x").mkdir(parents=True)
    monkeypatch.setenv("TESSERA_REPLAY", "")  # run --replay sets it; this restores the old value after the test

    # Both pass the folder check and stop at the next one (no docker_image), which proves the check let them through.
    for args in (["-o", str(tmp_path / "jobs" / "new")], ["-o", str(used), "--run-id", "2026-12-02__00-00-00"]):
        res = runner.invoke(app, ["run", "-n", "1", "--replay", *args, "--config", str(cfg_file)])
        assert res.exit_code == 1
        assert "already holds tasks" not in res.output
        assert "docker_image is empty" in res.output


def test_timestamped_dir_replaces_an_existing_time_instead_of_repeating_it() -> None:
    import re

    from factory.cli import timestamped_dir

    assert re.fullmatch(r"jobs/demo_replay_\d{8}-\d{6}", timestamped_dir("jobs/demo_replay"))
    assert re.fullmatch(r"jobs/demo_replay_\d{8}-\d{6}", timestamped_dir("jobs/demo_replay_20261202-231651"))
