"""Precheck_interface: feature tests must not rely on undeclared private names from the reference patch."""

from __future__ import annotations

from pathlib import Path

import pytest

from factory.generator import check_private_api_usage, patch_package_names

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "private_api" / "task_012_pre_audit_feature_tests.txt"
# Batch 2 (2026-11-30__01-25-29) packages, archived when Batch 3 replaced samples/.
BATCH2 = ROOT / "evidence" / "runs" / "batch2" / "samples"

# Reference patch that adds two private helpers (_effective_choices, _var) to click/globals.py.
PATCH = """diff --git a/src/click/globals.py b/src/click/globals.py
--- a/src/click/globals.py
+++ b/src/click/globals.py
@@ -1,2 +1,6 @@
 import typing as t
+_var = None
+def _effective_choices(choice):
+    return _var or choice.choices
+def choice_availability(choice, allowed):
+    pass
"""


def test_patch_package_names_reads_src_layout() -> None:
    assert patch_package_names(PATCH) == {"click"}


def test_accepts_public_api_and_dunders() -> None:
    code = (
        "import click\n"
        "from click.globals import choice_availability\n"
        "def test_x():\n"
        "    assert click.__version__\n"
        "    obj = object()\n"
        "    obj._local_helper = 1\n"
    )
    ok, violations, warnings = check_private_api_usage(code, "Add `choice_availability`.", PATCH)
    assert ok, violations
    assert warnings == []


def test_accepts_new_private_name_declared_in_instruction() -> None:
    code = "from click.globals import _effective_choices\n"
    ok, _, _ = check_private_api_usage(code, "Expose `click.globals._effective_choices`.", PATCH)
    assert ok


@pytest.mark.parametrize(
    "code, name",
    [
        ("from click.globals import _effective_choices\n", "_effective_choices"),
        ("import click.globals as g\ng._effective_choices(1)\n", "_effective_choices"),
        ("import click.globals as g\ndef t(monkeypatch):\n    monkeypatch.delattr(g, '_var')\n", "_var"),
        ("def t(monkeypatch):\n    monkeypatch.setattr('click.globals._var', 1)\n", "_var"),
    ],
)
def test_rejects_undeclared_private_names_from_patch(code: str, name: str) -> None:
    ok, violations, _ = check_private_api_usage(code, "Public behaviour only.", PATCH)
    assert not ok
    assert any(f"`{name}`" in v for v in violations)


def test_warns_on_existing_private_names_of_base_repo() -> None:
    code = "import click\ndef t(monkeypatch):\n    monkeypatch.setattr(click.utils, '_default_text_stdout', None)\n"
    ok, violations, warnings = check_private_api_usage(code, "Public behaviour only.", PATCH)
    assert ok, violations
    assert len(warnings) == 1 and "`_default_text_stdout`" in warnings[0]


def test_ignores_private_names_of_other_packages() -> None:
    ok, _, warnings = check_private_api_usage("from os import _exit\n", "", PATCH)
    assert ok and warnings == []


def test_rejects_real_pre_audit_task_012_tests() -> None:
    """The test file the pipeline accepted before the manual fix logged in MANUAL_STEPS.md."""
    pkg = BATCH2 / "task_012_types_option_inter"
    ok, violations, _ = check_private_api_usage(
        FIXTURE.read_text(encoding="utf-8"),
        (pkg / "instruction.md").read_text(encoding="utf-8"),
        (pkg / "solution" / "reference.patch").read_text(encoding="utf-8"),
    )
    assert not ok
    assert {v.split("`")[1] for v in violations} == {"_effective_choices", "_choice_availability_var"}


@pytest.mark.parametrize("pkg_dir", sorted(p.name for p in (ROOT / "samples").iterdir() if p.is_dir()))
def test_accepts_all_submitted_samples(pkg_dir: str) -> None:
    pkg = ROOT / "samples" / pkg_dir
    instruction = (pkg / "instruction.md").read_text(encoding="utf-8")
    patch = (pkg / "solution" / "reference.patch").read_text(encoding="utf-8")
    for test_file in sorted((pkg / "tests" / "feature").glob("test_*.py")):
        ok, violations, _ = check_private_api_usage(test_file.read_text(encoding="utf-8"), instruction, patch)
        assert ok, f"{test_file.name}: {violations}"


def test_records_known_warning_for_task_006() -> None:
    pkg = BATCH2 / "task_006_utils_threshold_or"
    _, _, warnings = check_private_api_usage(
        (pkg / "tests" / "feature" / "test_output_budget.py").read_text(encoding="utf-8"),
        (pkg / "instruction.md").read_text(encoding="utf-8"),
        (pkg / "solution" / "reference.patch").read_text(encoding="utf-8"),
    )
    assert [w.split("`")[1] for w in warnings] == ["_default_text_stdout"]
