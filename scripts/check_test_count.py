"""Keep the test counts in README.md tied to a real pytest run.

Usage:
  python scripts/check_test_count.py <pytest-junit.xml> [README.md]               check, fail on mismatch
  python scripts/check_test_count.py --update-readme <pytest-junit.xml> <README.md>  rewrite counts (all must pass)
  python scripts/check_test_count.py --badge <pytest-junit.xml> <badge.json>      write a shields.io badge
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# Every place README.md states the size of the pipeline test suite.
CLAIM_PATTERNS = [
    re.compile(r"\*\*(\d+) / (\d+)\*\* passed"),
    re.compile(r"\((\d+) tests\)"),
]


def read_junit_totals(junit_path: Path) -> dict[str, int]:
    """Sum test, failure, error and skip counts over every testsuite in a JUnit XML file."""
    root = ET.parse(junit_path).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for suite in suites:
        for key in totals:
            totals[key] += int(suite.get(key, "0"))
    return totals


def find_readme_claims(readme_text: str) -> list[tuple[str, int]]:
    """Return (matched text, claimed number) for every test-count claim in the README."""
    claims = []
    for pattern in CLAIM_PATTERNS:
        for match in pattern.finditer(readme_text):
            for group in match.groups():
                claims.append((match.group(0), int(group)))
    return claims


def passed_count(totals: dict[str, int]) -> int:
    return totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]


def run_problems(totals: dict[str, int]) -> list[str]:
    """Problems with the run itself: no tests, or anything that did not pass."""
    problems = []
    passed = passed_count(totals)
    if totals["tests"] == 0:
        problems.append("pytest ran 0 tests")
    if passed != totals["tests"]:
        problems.append(
            f"not every test passed: {passed} passed of {totals['tests']} "
            f"({totals['failures']} failed, {totals['errors']} errors, {totals['skipped']} skipped)"
        )
    return problems


def update_readme(readme_text: str, passed: int) -> str:
    """Replace every test-count claim in the README with the given number."""
    for pattern in CLAIM_PATTERNS:
        readme_text = pattern.sub(lambda m: re.sub(r"\d+", str(passed), m.group(0)), readme_text)
    return readme_text


def check(totals: dict[str, int], claims: list[tuple[str, int]]) -> list[str]:
    """Return a list of problems; empty means the README matches the run."""
    problems = run_problems(totals)
    passed = passed_count(totals)
    if not claims:
        problems.append("no test-count claim found in README; update CLAIM_PATTERNS if the wording changed")
    for text, number in claims:
        if number != passed:
            problems.append(f"README says {text!r} but {passed} tests passed")
    return problems


def badge_json(totals: dict[str, int]) -> dict[str, object]:
    """Build a shields.io endpoint badge describing the run."""
    passed = passed_count(totals)
    all_passed = not run_problems(totals)
    return {
        "schemaVersion": 1,
        "label": "pipeline tests",
        "message": f"{passed} passed" if all_passed else f"{passed}/{totals['tests']} passed",
        "color": "2ea44f" if all_passed else "d73a49",
    }


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "--badge":
        badge = badge_json(read_junit_totals(Path(argv[2])))
        Path(argv[3]).write_text(json.dumps(badge) + "\n", encoding="utf-8")
        print(f"Badge: {badge['message']}")
        return 0
    if len(argv) == 4 and argv[1] == "--update-readme":
        totals = read_junit_totals(Path(argv[2]))
        readme_path = Path(argv[3])
        problems = run_problems(totals)
        old_text = readme_path.read_text(encoding="utf-8")
        if not find_readme_claims(old_text):
            problems.append("no test-count claim found in README; update CLAIM_PATTERNS if the wording changed")
        if problems:
            for problem in problems:
                print(f"SKIP  README not updated: {problem}")
            return 1
        new_text = update_readme(old_text, passed_count(totals))
        if new_text == old_text:
            print(f"README already says {passed_count(totals)}; nothing to update")
        else:
            readme_path.write_text(new_text, encoding="utf-8")
            print(f"README updated to {passed_count(totals)} tests")
        return 0
    if len(argv) not in (2, 3):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    junit_path = Path(argv[1])
    readme_path = Path(argv[2]) if len(argv) == 3 else Path("README.md")
    totals = read_junit_totals(junit_path)
    claims = find_readme_claims(readme_path.read_text(encoding="utf-8"))
    problems = check(totals, claims)
    if problems:
        for problem in problems:
            print(f"FAIL  {problem}")
        return 1
    print(f"PASS  README test counts match the run: {totals['tests']} passed ({len(claims)} claims checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
