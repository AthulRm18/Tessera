"""Tests for factory/verify.py — clean-room package verification."""

from __future__ import annotations

from pathlib import Path

from factory.config import FactoryConfig
from factory.packager import package_task
from factory.schemas import AcceptanceCriterion, TaskMetadata, ValidationReport
from factory.verify import check_package_structure, verify_package


def test_check_package_structure_missing_files(tmp_path: Path) -> None:
    empty_pkg = tmp_path / "empty_pkg"
    empty_pkg.mkdir()
    ok, errors = check_package_structure(empty_pkg)
    assert not ok
    assert len(errors) > 0


def test_verify_good_package_end_to_end(
    fixture_git_repo: Path,
    fixture_base_commit: str,
    good_patch: Path,
    feature_test_dir: Path,
    tmp_path: Path,
) -> None:
    """Package a known-good task and run clean-room verification on it."""
    out_dir = tmp_path / "packages"
    meta = TaskMetadata(
        task_id="task_cart_discount",
        title="Add apply_discount to Cart",
        base_commit=fixture_base_commit,
        acceptance_criteria=[
            AcceptanceCriterion(id="AC1", text="apply_discount returns discounted subtotal"),
        ],
    )
    report = ValidationReport(task_id="task_cart_discount", accepted=True)

    pkg_dir = package_task(
        task_id="task_cart_discount",
        output_dir=out_dir,
        requirements_md="# Context\nCart module\n# AC1\napply_discount",
        patch_path=good_patch,
        feature_test_paths=[feature_test_dir / "test_apply_discount.py"],
        metadata=meta,
        validation_report=report,
        test_cmd="python -m pytest -v --tb=short --no-header",
        evidence_dir=tmp_path / "evidence",
    )

    cfg = FactoryConfig()
    cfg.repo.path = str(fixture_git_repo)
    cfg.repo.base_ref = fixture_base_commit
    cfg.repo.test_cmd = "python -m pytest test_baseline.py -v --tb=short --no-header"
    cfg.repo.result_format = "pytest"

    result = verify_package(pkg_dir, cfg, native=True, check_determinism=False)
    assert result.passed, f"Verify should pass for good package; errors: {result.errors}"
    assert result.structural_check
    assert result.g1_passed
    assert result.g2_passed
    assert result.g3_passed


def test_build_harbor_subprocess_cmd_respects_env_and_path(monkeypatch, tmp_path: Path) -> None:
    import subprocess
    from factory import generator
    from factory.verify import build_harbor_subprocess_cmd, harbor_uses_wsl

    # 1. TESSERA_HARBOR_CMD override (e.g. "wsl harbor")
    monkeypatch.setenv("TESSERA_HARBOR_CMD", "wsl harbor")
    assert build_harbor_subprocess_cmd(["run", "-p", "samples/t1"]) == ["wsl", "harbor", "run", "-p", "samples/t1"]

    # 2. Native harbor from PATH when TESSERA_HARBOR_CMD is unset
    monkeypatch.delenv("TESSERA_HARBOR_CMD", raising=False)
    monkeypatch.setattr("factory.verify.shutil.which", lambda name: "/usr/local/bin/harbor" if name == "harbor" else None)
    assert build_harbor_subprocess_cmd(["--version"]) == ["/usr/local/bin/harbor", "--version"]

    # 3. generator._run_official_harbor_check uses the same builder (no hardcoded user path)
    captured_cmds: list[list[str]] = []

    class _FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def _fake_run(cmd, **_kwargs):
        captured_cmds.append(cmd)
        out_idx = cmd.index("-o") + 1
        out_dir = Path(cmd[out_idx])
        (out_dir / "trial1").mkdir(parents=True, exist_ok=True)
        reward = "0.0" if cmd[cmd.index("-a") + 1] == "nop" else "1.0"
        (out_dir / "trial1" / "reward.txt").write_text(reward, encoding="utf-8")
        return _FakeProc()

    monkeypatch.setenv("TESSERA_HARBOR_CMD", "harbor")
    monkeypatch.setattr("factory.generator.harbor_uses_wsl", lambda: False)
    monkeypatch.setattr(subprocess, "run", _fake_run)
    res = generator._run_official_harbor_check(tmp_path / "pkg", tmp_path / "run", "task_001", timeout_s=30)
    assert res["passed"] is True
    assert captured_cmds[0][0] == "harbor"
    assert captured_cmds[1][0] == "harbor"
    assert isinstance(harbor_uses_wsl(), bool)


def test_container_verify_reports_harbor_timeout_instead_of_crashing(monkeypatch, tmp_path: Path) -> None:
    import subprocess
    from factory import verify

    pkg = tmp_path / "task_slow"
    pkg.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(verify, "check_package_structure", lambda _p: (True, []))
    monkeypatch.setattr(verify, "is_container_runtime_available", lambda: True)
    monkeypatch.setattr(verify, "harbor_uses_wsl", lambda: False)
    monkeypatch.setenv("TESSERA_HARBOR_CMD", "harbor")

    def _timeout_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", _timeout_run)
    res = verify.verify_package_container(pkg, FactoryConfig())
    assert res.passed is False
    assert any("Harbor nop run timed out" in e for e in res.errors), res.errors


def test_official_harbor_check_rejects_on_timeout(monkeypatch, tmp_path: Path) -> None:
    import subprocess
    from factory import generator

    def _timeout_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setenv("TESSERA_HARBOR_CMD", "harbor")
    monkeypatch.setattr("factory.generator.harbor_uses_wsl", lambda: False)
    monkeypatch.setattr(subprocess, "run", _timeout_run)
    res = generator._run_official_harbor_check(tmp_path / "pkg", tmp_path / "run", "task_slow", timeout_s=30)
    assert res["passed"] is False
    assert res["nop"]["reward"] is None
    assert "timed out" in res["nop"]["error"]
