"""Tests for scripts/check_test_count.py: README test counts must match a real run."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_test_count.py"
_spec = importlib.util.spec_from_file_location("check_test_count", _SCRIPT)
assert _spec and _spec.loader
check_test_count = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_test_count)

README = (
    "| **Our own test suite** | **12 / 12** passed, **0** secrets |\n"
    "They run on every push in CI (12 tests).\n"
)


def _junit(tmp_path: Path, tests: int, failures: int = 0, errors: int = 0, skipped: int = 0) -> Path:
    path = tmp_path / "junit.xml"
    path.write_text(
        f'<?xml version="1.0"?><testsuites><testsuite name="pytest" tests="{tests}" '
        f'failures="{failures}" errors="{errors}" skipped="{skipped}"/></testsuites>',
        encoding="utf-8",
    )
    return path


def _run(tmp_path: Path, junit: Path, readme: str) -> int:
    readme_path = tmp_path / "README.md"
    readme_path.write_text(readme, encoding="utf-8")
    return check_test_count.main(["check_test_count.py", str(junit), str(readme_path)])


def test_accepts_readme_matching_the_run(tmp_path: Path) -> None:
    assert _run(tmp_path, _junit(tmp_path, tests=12), README) == 0


def test_rejects_readme_with_stale_count(tmp_path: Path) -> None:
    assert _run(tmp_path, _junit(tmp_path, tests=13), README) == 1


def test_rejects_run_with_failures_even_if_total_matches(tmp_path: Path) -> None:
    assert _run(tmp_path, _junit(tmp_path, tests=12, failures=1), README) == 1


def test_rejects_skipped_tests(tmp_path: Path) -> None:
    assert _run(tmp_path, _junit(tmp_path, tests=12, skipped=1), README) == 1


def test_rejects_readme_without_any_claim(tmp_path: Path) -> None:
    assert _run(tmp_path, _junit(tmp_path, tests=12), "No numbers here.\n") == 1


def test_badge_is_green_with_count_when_all_pass(tmp_path: Path) -> None:
    out = tmp_path / "tests.json"
    assert check_test_count.main(["x", "--badge", str(_junit(tmp_path, tests=12)), str(out)]) == 0
    badge = json.loads(out.read_text(encoding="utf-8"))
    assert badge["message"] == "12 passed"
    assert badge["color"] == "2ea44f"


def test_badge_is_red_and_shows_shortfall_on_failure(tmp_path: Path) -> None:
    badge = check_test_count.badge_json({"tests": 12, "failures": 2, "errors": 0, "skipped": 0})
    assert badge["message"] == "10/12 passed"
    assert badge["color"] == "d73a49"


def test_update_readme_rewrites_every_claim_when_all_pass(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(README, encoding="utf-8")
    assert check_test_count.main(["x", "--update-readme", str(_junit(tmp_path, tests=15)), str(readme)]) == 0
    text = readme.read_text(encoding="utf-8")
    assert "**15 / 15** passed" in text and "(15 tests)" in text and "12" not in text


def test_update_readme_refuses_when_a_test_failed(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(README, encoding="utf-8")
    junit = _junit(tmp_path, tests=15, failures=1)
    assert check_test_count.main(["x", "--update-readme", str(junit), str(readme)]) == 1
    assert readme.read_text(encoding="utf-8") == README


def test_reads_the_real_readme_claims() -> None:
    readme = (_SCRIPT.parent.parent / "README.md").read_text(encoding="utf-8")
    numbers = {n for _, n in check_test_count.find_readme_claims(readme)}
    assert len(numbers) == 1, f"README states different test counts: {sorted(numbers)}"
