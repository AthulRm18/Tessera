#!/usr/bin/env python3
"""Exact verifier grading script for Harbor 0.25.x.

Grading rules (Official Hackathon PDF):
- If ANY regression test in pass_to_pass.json fails or errors -> reward = 0.0
- Else if ALL feature tests in fail_to_pass.json pass -> reward = 1.0
- Else -> reward = passed_feature / total_feature (share of passing feature tests)
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


class OutcomeCollector:
    """Collect exact per-nodeid outcomes during pytest execution."""

    def __init__(self, prefix_to_prepend: str = "") -> None:
        self.outcomes: dict[str, str] = {}
        self.prefix_to_prepend = prefix_to_prepend

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call" or (report.when == "setup" and report.failed):
            nid = report.nodeid
            if nid.startswith("/tests/"):
                nid = "tests/" + nid[len("/tests/"):]
            elif self.prefix_to_prepend and not nid.startswith(self.prefix_to_prepend):
                nid = self.prefix_to_prepend + nid
            self.outcomes[nid] = report.outcome


def main() -> int:
    import os

    tests_dir = Path("/tests")
    verifier_dir = Path("/logs/verifier")
    verifier_dir.mkdir(parents=True, exist_ok=True)

    f2p_file = tests_dir / "fail_to_pass.json"
    p2p_file = tests_dir / "pass_to_pass.json"
    fail_to_pass: list[str] = json.loads(f2p_file.read_text(encoding="utf-8")) if f2p_file.exists() else []
    pass_to_pass: list[str] = json.loads(p2p_file.read_text(encoding="utf-8")) if p2p_file.exists() else []

    # 1. Run feature tests with --rootdir=/tests so node IDs preserve feature/<file>::<test>
    feature_dir = tests_dir / "feature"
    f2p_collector = OutcomeCollector(prefix_to_prepend="tests/")
    feature_targets = sorted(str(p) for p in feature_dir.glob("test_*.py"))
    if feature_targets:
        os.chdir("/tests")
        try:
            pytest.main(
                [*feature_targets, "-v", "--tb=short", "--no-header", "--rootdir=/tests", "--import-mode=importlib"],
                plugins=[f2p_collector],
            )
        finally:
            os.chdir("/app")

    # 2. Run upstream regression suite from /app
    p2p_collector = OutcomeCollector()
    if pass_to_pass:
        os.chdir("/app")
        pytest.main(["-q", "--tb=short", "--no-header"], plugins=[p2p_collector])

    # Evaluate regression gate
    reg_failures = [
        nid for nid in pass_to_pass
        if p2p_collector.outcomes.get(nid) != "passed"
    ]

    # Evaluate feature gate
    if fail_to_pass:
        f2p_passed = [
            nid for nid in fail_to_pass
            if f2p_collector.outcomes.get(nid) == "passed"
        ]
        f2p_total = len(fail_to_pass)
    else:
        f2p_passed = [nid for nid, out in f2p_collector.outcomes.items() if out == "passed"]
        f2p_total = len(f2p_collector.outcomes)

    if reg_failures:
        reward = 0.0
    elif f2p_total > 0 and len(f2p_passed) == f2p_total:
        reward = 1.0
    elif f2p_total > 0:
        reward = round(len(f2p_passed) / f2p_total, 4)
    else:
        reward = 0.0

    (verifier_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
    summary = {
        "reward": reward,
        "fail_to_pass_passed": len(f2p_passed),
        "fail_to_pass_total": f2p_total,
        "pass_to_pass_total": len(pass_to_pass),
        "regression_failures_count": len(reg_failures),
        "regression_failures_sample": reg_failures[:10],
        "feature_outcomes": f2p_collector.outcomes,
    }
    (verifier_dir / "grading_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"VERIFIER GRADING: reward={reward} (feature={len(f2p_passed)}/{f2p_total}, regressions_failed={len(reg_failures)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
