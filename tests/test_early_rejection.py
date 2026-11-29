"""Tests for Section 4 early deterministic rejection, test hygiene, and planner base-symbol checks."""

from __future__ import annotations

from pathlib import Path

from factory.config import FactoryConfig
from factory.gates import count_added_executable_lines
from factory.generator import check_test_hygiene, run_preflight_early_checks
from factory.planner import _find_existing_proposed_symbols
from factory.repo import FileSymbols


def test_count_added_executable_lines_rejects_comments_and_docstrings() -> None:
    non_exec_patch = (
        "diff --git a/src/click/types.py b/src/click/types.py\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -1,2 +1,7 @@\n"
        "+# Just a comment\n"
        '+\"\"\"Multi-line docstring\n'
        "+that adds zero executable logic\n"
        '+\"\"\"\n'
        "+import json\n"
    )
    assert count_added_executable_lines(non_exec_patch, src_prefix="src/") == 0

    exec_patch = (
        "diff --git a/src/click/types.py b/src/click/types.py\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -1,2 +1,4 @@\n"
        "+if step <= 0:\n"
        "+    raise ValueError('bad step')\n"
    )
    assert count_added_executable_lines(exec_patch, src_prefix="src/") == 2


def test_preflight_rejects_zero_executable_lines_without_repair(
    fixture_git_repo: Path,
    fixture_base_commit: str,
    tmp_path: Path,
) -> None:
    cfg = FactoryConfig()
    cfg.repo.path = str(fixture_git_repo)
    cfg.repo.base_ref = fixture_base_commit
    cfg.repo.test_cmd = "python -m pytest test_baseline.py -q"

    patch_file = tmp_path / "noop.patch"
    test_file = tmp_path / "test_noop.py"
    noop_patch = (
        "diff --git a/cart.py b/cart.py\n"
        "--- a/cart.py\n"
        "+++ b/cart.py\n"
        "@@ -1,1 +1,2 @@\n"
        "+# comment only\n"
    )
    patch_file.write_text(noop_patch, encoding="utf-8")
    test_file.write_text("def test_one():\n    assert False\n", encoding="utf-8")

    ok, gate, reason, _ = run_preflight_early_checks(
        patch_file=patch_file,
        test_file=test_file,
        patch_text=noop_patch,
        test_code="def test_one():\n    assert False\n",
        cfg=cfg,
    )
    assert not ok
    assert gate == "Precheck_patch"
    assert "no executable lines" in reason


def test_preflight_rejects_low_base_fail_ratio_with_no_repair(
    fixture_git_repo: Path,
    fixture_base_commit: str,
    good_patch: Path,
    tmp_path: Path,
) -> None:
    cfg = FactoryConfig()
    cfg.repo.path = str(fixture_git_repo)
    cfg.repo.base_ref = fixture_base_commit
    cfg.repo.test_cmd = "python -m pytest test_baseline.py -q"
    cfg.repo.docker_image = ""

    # 3 tests pass on unmodified base, only 1 fails -> ratio = 0.25 < 0.50
    test_file = tmp_path / "test_mostly_passing.py"
    code = (
        "def test_p1(): assert 1 == 1\n"
        "def test_p2(): assert 2 == 2\n"
        "def test_p3(): assert 3 == 3\n"
        "def test_f1(): assert False\n"
    )
    test_file.write_text(code, encoding="utf-8")

    ok, gate, reason, ev = run_preflight_early_checks(
        patch_file=good_patch,
        test_file=test_file,
        patch_text=good_patch.read_text(encoding="utf-8"),
        test_code=code,
        cfg=cfg,
    )
    assert not ok
    assert gate == "Precheck_base_ratio"
    assert "feature likely exists" in reason
    assert ev["Precheck_base_ratio"]["fail_ratio"] == 0.25


def test_find_existing_proposed_symbols_catches_duplicates(tmp_path: Path) -> None:
    mod_dir = tmp_path / "src" / "pkg"
    mod_dir.mkdir(parents=True)
    (mod_dir / "mod.py").write_text(
        "class ExistingClass:\n"
        "    def __init__(self, step=None):\n"
        "        self.step = step\n"
        "\n"
        "def existing_fn():\n"
        "    return 1\n",
        encoding="utf-8",
    )
    rmap = [FileSymbols(path="src/pkg/mod.py", classes=["ExistingClass"], functions=["existing_fn"])]

    hits = _find_existing_proposed_symbols(
        tmp_path,
        "src/pkg/mod.py",
        ["existing_fn", "ExistingClass.step", "brand_new_helper"],
        repo_map=rmap,
    )
    assert "existing_fn" in hits
    assert "ExistingClass.step" in hits
    assert "brand_new_helper" not in hits


def test_check_test_hygiene_flags_network_sleep_and_tty() -> None:
    bad_code = "import time, requests\ndef test_x(s):\n    time.sleep(1)\n    requests.get('http://x')\n    s.isatty()\n"
    ok, violations = check_test_hygiene(bad_code)
    assert not ok
    assert len(violations) == 3
