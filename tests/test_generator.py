"""Tests for factory/generator.py."""

import json
from pathlib import Path
import pytest

from factory.config import FactoryConfig
from factory.generator import (
    BudgetExceededError,
    check_budget_guard,
    generate_requirements,
)
from factory.llm import UsageLedger
from factory.schemas import TaskPlan


def test_budget_guard_token_limit():
    cfg = FactoryConfig()
    cfg.budget.max_tokens_per_run = 1000
    ledger = UsageLedger()
    ledger.total_input_tokens = 600
    ledger.total_output_tokens = 500

    with pytest.raises(BudgetExceededError, match="Run token budget reached"):
        check_budget_guard(cfg, ledger)


def test_budget_guard_cost_limit():
    cfg = FactoryConfig()
    cfg.budget.max_cost_per_run = 0.10
    ledger = UsageLedger()
    ledger.total_cost_usd = 0.15

    with pytest.raises(BudgetExceededError, match="Run cost budget reached"):
        check_budget_guard(cfg, ledger)


def test_generate_requirements_resumable(tmp_path: Path):
    cfg = FactoryConfig()
    ledger = UsageLedger()
    plan = TaskPlan(
        plan_id="task_resumable",
        module="jwt/api_jwt.py",
        behaviour_axis="new_business_rule",
        title="Existing Task",
    )

    task_dir = tmp_path / "task_resumable"
    task_dir.mkdir(parents=True)
    (task_dir / "requirements.md").write_text("# Existing Requirements\n", encoding="utf-8")
    with open(task_dir / "requirements_meta.json", "w", encoding="utf-8") as f:
        json.dump({"criteria": [{"id": "AC1", "text": "Do something"}], "symbols": ["sym1"]}, f)

    md, criteria, symbols = generate_requirements(plan, "code", cfg, ledger, task_dir)
    assert md == "# Existing Requirements\n"
    assert len(criteria) == 1
    assert criteria[0].id == "AC1"
    assert ledger.calls == 0  # No LLM call on resume!


def test_generate_requirements_with_mock(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    mock_resp = {
        "title": "Validate Header",
        "problem_description": "Validate header fields rigorously",
        "acceptance_criteria": [
            {"id": "AC1", "text": "Reject missing alg"},
            {"id": "AC2", "text": "Accept valid alg"}
        ],
        "interface": {"symbols": ["jwt.api_jwt.validate_header"]},
        "markdown_text": "# Validate Header\n\n## Acceptance Criteria\n1. Reject missing alg\n"
    }
    monkeypatch.setenv("LLM_MOCK_RESPONSE", json.dumps(mock_resp))

    cfg = FactoryConfig()
    cfg.output.cache_dir = str(tmp_path / "cache")
    ledger = UsageLedger()
    plan = TaskPlan(
        plan_id="task_mock",
        module="jwt/api_jwt.py",
        behaviour_axis="new_business_rule",
        title="Validate Header",
    )

    task_dir = tmp_path / "task_mock"
    task_dir.mkdir(parents=True)

    md, criteria, symbols = generate_requirements(plan, "code", cfg, ledger, task_dir)
    assert len(criteria) == 2
    assert criteria[0].id == "AC1"
    assert criteria[1].id == "AC2"
    assert "jwt.api_jwt.validate_header" in symbols
    assert (task_dir / "requirements.md").exists()
    assert ledger.calls == 1


def _seed_task_dir_for_audit(tmp_path: Path) -> tuple[FactoryConfig, TaskPlan, Path, Path]:
    repo = tmp_path / "repo"
    (repo / "src" / "pkg").mkdir(parents=True)
    (repo / "src" / "pkg" / "mod.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")

    cfg = FactoryConfig()
    cfg.repo.path = str(repo)
    cfg.repo.base_ref = "HEAD"
    cfg.output.runs_dir = str(tmp_path / "runs")
    cfg.output.packages_dir = str(tmp_path / "packages")
    cfg.output.cache_dir = str(tmp_path / "cache")

    plan = TaskPlan(
        plan_id="task_audit_test",
        module="src/pkg/mod.py",
        behaviour_axis="parameter_validation_rules",
        title="Strict Validation",
        target_symbols=["greet"],
    )
    run_id = "2026-11-30__test"
    tdir = Path(cfg.output.runs_dir) / run_id / plan.plan_id
    tdir.mkdir(parents=True)
    (tdir / "requirements.md").write_text(
        "# Strict Validation\n\n## Acceptance Criteria\n- **AC1**: Reject negative values with ValueError('must be >= 0').\n",
        encoding="utf-8",
    )
    (tdir / "requirements_meta.json").write_text(
        json.dumps({"criteria": [{"id": "AC1", "text": "Reject negative values"}], "symbols": ["greet"]}),
        encoding="utf-8",
    )
    (tdir / "reference.patch").write_text(
        "diff --git a/src/pkg/mod.py b/src/pkg/mod.py\n--- a/src/pkg/mod.py\n+++ b/src/pkg/mod.py\n@@ -1,2 +1,4 @@\n def greet(x=0):\n+    if x < 0:\n+        raise ValueError('must be >= 0')\n     return 'hi'\n",
        encoding="utf-8",
    )
    (tdir / "test_strict.py").write_text("# AC1\ndef test_neg(): assert True\n", encoding="utf-8")
    (tdir / "test_meta.json").write_text(json.dumps({"test_filename": "test_strict.py"}), encoding="utf-8")
    return cfg, plan, repo, tdir


def test_fairness_audit_accepts_verified_solver_error(tmp_path: Path, monkeypatch) -> None:
    from factory.generator import generate_and_validate_task
    from factory.repo import TestResult
    from factory.schemas import G5Result, G6Result, G7Result, GateResult, G2Result, G3Result, G4Result, OrganizerChecks

    cfg, plan, _, _ = _seed_task_dir_for_audit(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    monkeypatch.setattr("factory.gates.count_added_executable_lines", lambda *_a, **_k: 2)
    monkeypatch.setattr("factory.generator.run_g1", lambda _ctx: GateResult(passed=True))
    monkeypatch.setattr("factory.gates.evaluate_base_feature_ratio", lambda *_a, **_k: {"fail_ratio": 1.0, "n_failed": 5, "total": 5, "passed_ids": [], "failed_ids": ["t1", "t2", "t3", "t4", "t5"], "failure_types": []})
    monkeypatch.setattr("factory.generator.run_g5_traceability", lambda *_a, **_k: G5Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g2", lambda *_a, **_k: G2Result(passed=True, base_failed=["f::a", "f::b", "f::c", "f::d", "f::e"], patched_passed=["f::a", "f::b", "f::c", "f::d", "f::e"], organizer_checks=OrganizerChecks(original_repo_works=True, tests_pass_with_implementation=True, tests_fail_without_feature=True)))
    monkeypatch.setattr("factory.generator.run_g3", lambda *_a, **_k: G3Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g4", lambda *_a, **_k: G4Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g6_mutation", lambda *_a, **_k: G6Result(passed=True, mutants=4, killed=4, kill_rate=1.0))
    monkeypatch.setattr("factory.generator._run_official_harbor_check", lambda *_a, **_k: {"passed": True, "nop": {"reward": 0.0}, "oracle": {"reward": 1.0}})
    monkeypatch.setattr("factory.generator.run_n1_upstream_novelty", lambda *_a, **_k: GateResult(passed=True))
    monkeypatch.setattr(
        "factory.generator.run_g7_solver",
        lambda *_a, **_k: G7Result(passed=False, solved=False, attempts=2, evidence={"grading": {"reward": 0.8}, "attempts_log": [{"reward": 0.8}], "last_patch": "diff --git a/src/m.py b/src/m.py\n+x = 1\n", "failure_output": "AssertionError"}),
    )
    monkeypatch.setattr(
        "factory.generator.run_g7_fairness_audit",
        lambda **_k: {
            "ran": True,
            "verdict": "solver_error",
            "rationale": "Exact ValueError message specified",
            "quoted_instruction_lines": ["Reject negative values with ValueError('must be >= 0')."],
            "quotes_verified": True,
            "amended_instruction_md": "",
            "amended_test_code": "",
        },
    )

    accepted, pkg_path, rep = generate_and_validate_task(plan, cfg, "2026-11-30__test", TestResult(passed=True, total=1, n_passed=1), UsageLedger())
    assert accepted is True
    assert pkg_path is not None and pkg_path.exists()
    assert rep.difficulty_label == "hard: solver 0.80"
    assert rep.gates["G7_audit"]["verdict"] == "solver_error"


def test_fairness_audit_rejects_unquoted_solver_error(tmp_path: Path, monkeypatch) -> None:
    from factory.generator import generate_and_validate_task
    from factory.repo import TestResult
    from factory.schemas import G5Result, G6Result, G7Result, GateResult, G2Result, G3Result, G4Result, OrganizerChecks

    cfg, plan, _, _ = _seed_task_dir_for_audit(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    monkeypatch.setattr("factory.gates.count_added_executable_lines", lambda *_a, **_k: 2)
    monkeypatch.setattr("factory.generator.run_g1", lambda _ctx: GateResult(passed=True))
    monkeypatch.setattr("factory.gates.evaluate_base_feature_ratio", lambda *_a, **_k: {"fail_ratio": 1.0, "n_failed": 5, "total": 5, "passed_ids": [], "failed_ids": ["t1", "t2", "t3", "t4", "t5"], "failure_types": []})
    monkeypatch.setattr("factory.generator.run_g5_traceability", lambda *_a, **_k: G5Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g2", lambda *_a, **_k: G2Result(passed=True, base_failed=["f::a", "f::b", "f::c", "f::d", "f::e"], patched_passed=["f::a", "f::b", "f::c", "f::d", "f::e"], organizer_checks=OrganizerChecks(original_repo_works=True, tests_pass_with_implementation=True, tests_fail_without_feature=True)))
    monkeypatch.setattr("factory.generator.run_g3", lambda *_a, **_k: G3Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g4", lambda *_a, **_k: G4Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g6_mutation", lambda *_a, **_k: G6Result(passed=True, mutants=4, killed=4, kill_rate=1.0))
    monkeypatch.setattr("factory.generator._run_official_harbor_check", lambda *_a, **_k: {"passed": True, "nop": {"reward": 0.0}, "oracle": {"reward": 1.0}})
    monkeypatch.setattr("factory.generator.run_n1_upstream_novelty", lambda *_a, **_k: GateResult(passed=True))
    monkeypatch.setattr(
        "factory.generator.run_g7_solver",
        lambda *_a, **_k: G7Result(passed=False, solved=False, attempts=2, evidence={"grading": {"reward": 0.8}, "attempts_log": [{"reward": 0.8}], "last_patch": "diff --git a/src/m.py b/src/m.py\n+x = 1\n", "failure_output": "AssertionError"}),
    )
    monkeypatch.setattr(
        "factory.generator.run_g7_fairness_audit",
        lambda **_k: {"ran": True, "verdict": "solver_error", "quoted_instruction_lines": [], "quotes_verified": False},
    )

    accepted, pkg_path, rep = generate_and_validate_task(plan, cfg, "2026-11-30__test", TestResult(passed=True, total=1, n_passed=1), UsageLedger())
    assert accepted is False
    assert pkg_path is None
    assert rep.first_failing_gate == "G7_audit"


def test_fairness_audit_reruns_all_gates_on_instruction_gap_and_overspecified_test(tmp_path: Path, monkeypatch) -> None:
    from factory.generator import generate_and_validate_task
    from factory.repo import TestResult
    from factory.schemas import G5Result, G6Result, G7Result, GateResult, G2Result, G3Result, G4Result, OrganizerChecks

    for mode, expected_accept in [("instruction_gap_pass", True), ("overspecified_test_fail", False)]:
        sub = tmp_path / mode
        sub.mkdir()
        cfg, plan, _, tdir = _seed_task_dir_for_audit(sub)
        monkeypatch.chdir(sub)
        monkeypatch.setenv("LLM_PROVIDER", "mock")

        g2_calls = 0
        g7_calls = 0

        def _fake_g2(*_a, **_k):
            nonlocal g2_calls
            g2_calls += 1
            return G2Result(passed=True, base_failed=["f::a", "f::b", "f::c", "f::d", "f::e"], patched_passed=["f::a", "f::b", "f::c", "f::d", "f::e"], organizer_checks=OrganizerChecks(original_repo_works=True, tests_pass_with_implementation=True, tests_fail_without_feature=True))

        def _fake_g7(*_a, **_k):
            nonlocal g7_calls
            g7_calls += 1
            if g7_calls == 1:
                return G7Result(passed=False, solved=False, attempts=2, evidence={"grading": {"reward": 0.8}, "attempts_log": [{"reward": 0.8}], "last_patch": "diff --git a/src/m.py b/src/m.py\n+x = 1\n", "failure_output": "fail"})
            if expected_accept:
                return G7Result(passed=True, solved=True, attempts=1, evidence={"grading": {"reward": 1.0}, "attempts_log": [{"reward": 1.0}]})
            return G7Result(passed=False, solved=False, attempts=2, evidence={"grading": {"reward": 0.6}, "attempts_log": [{"reward": 0.6}]})

        monkeypatch.setattr("factory.gates.count_added_executable_lines", lambda *_a, **_k: 2)
        monkeypatch.setattr("factory.generator.run_g1", lambda _ctx: GateResult(passed=True))
        monkeypatch.setattr("factory.gates.evaluate_base_feature_ratio", lambda *_a, **_k: {"fail_ratio": 1.0, "n_failed": 5, "total": 5, "passed_ids": [], "failed_ids": ["t1", "t2", "t3", "t4", "t5"], "failure_types": []})
        monkeypatch.setattr("factory.generator.run_g5_traceability", lambda *_a, **_k: G5Result(passed=True))
        monkeypatch.setattr("factory.generator.run_g2", _fake_g2)
        monkeypatch.setattr("factory.generator.run_g3", lambda *_a, **_k: G3Result(passed=True))
        monkeypatch.setattr("factory.generator.run_g4", lambda *_a, **_k: G4Result(passed=True))
        monkeypatch.setattr("factory.generator.run_g6_mutation", lambda *_a, **_k: G6Result(passed=True, mutants=4, killed=4, kill_rate=1.0))
        monkeypatch.setattr("factory.generator._run_official_harbor_check", lambda *_a, **_k: {"passed": True, "nop": {"reward": 0.0}, "oracle": {"reward": 1.0}})
        monkeypatch.setattr("factory.generator.run_n1_upstream_novelty", lambda *_a, **_k: GateResult(passed=True))
        monkeypatch.setattr("factory.generator.run_g7_solver", _fake_g7)
        if mode == "instruction_gap_pass":
            monkeypatch.setattr(
                "factory.generator.run_g7_fairness_audit",
                lambda **_k: {
                    "ran": True,
                    "verdict": "instruction_gap",
                    "amended_instruction_md": "# Strict Validation\n\n## Acceptance Criteria\n- **AC1**: Exact clarified behaviour.\n",
                    "amended_test_code": "",
                },
            )
        else:
            monkeypatch.setattr(
                "factory.generator.run_g7_fairness_audit",
                lambda **_k: {
                    "ran": True,
                    "verdict": "overspecified_test",
                    "amended_instruction_md": "",
                    "amended_test_code": "# AC1\ndef test_neg():\n    assert True\n",
                },
            )

        accepted, pkg_path, rep = generate_and_validate_task(plan, cfg, "2026-11-30__test", TestResult(passed=True, total=1, n_passed=1), UsageLedger())
        assert g2_calls == 2  # ALL gates re-run once!
        assert g7_calls == 2  # Solver re-run once!
        assert accepted is expected_accept
        if expected_accept:
            assert (pkg_path / "instruction.md").read_text(encoding="utf-8").endswith("Exact clarified behaviour.\n")
        else:
            assert rep.first_failing_gate == "G7_audit"


def test_classify_task_shape_single_kwarg_vs_multi_module() -> None:
    from factory.gates_advanced import classify_task_shape

    kwarg_patch = (
        "diff --git a/src/click/types.py b/src/click/types.py\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -20,3 +20,5 @@ class IntRange:\n"
        "+    step: int = 1,\n"
        "+    if step <= 0: raise ValueError('bad')\n"
    )
    res1 = classify_task_shape(
        kwarg_patch,
        "### Symbols\n- `IntRange`\nAdd a keyword-only parameter `step`.",
        planned_module="src/click/types.py",
        planned_axis="parameter_validation_rules",
    )
    assert res1["task_shape"] == "single_kwarg_validation"
    assert res1["changes_multi_feature_or_module"] is False

    multi_patch = (
        "diff --git a/src/click/core.py b/src/click/core.py\n"
        "--- a/src/click/core.py\n"
        "+++ b/src/click/core.py\n"
        "@@ -10,2 +10,3 @@ def make_context():\n+    pass\n"
        "diff --git a/src/click/formatting.py b/src/click/formatting.py\n"
        "--- a/src/click/formatting.py\n"
        "+++ b/src/click/formatting.py\n"
        "@@ -30,2 +30,3 @@ def write_dl():\n+    pass\n"
    )
    res2 = classify_task_shape(
        multi_patch,
        "### Symbols\n- `Command`\n- `HelpFormatter`\nPropagate group aliases into help formatting.",
        planned_module="src/click/core.py",
        planned_axis="help_formatting_behaviour",
    )
    assert res2["task_shape"] == "multi_feature_or_module"
    assert res2["changes_multi_feature_or_module"] is True
    assert res2["actual_files_changed"] == ["src/click/core.py", "src/click/formatting.py"]
    assert res2["actual_partner"] == "src/click/formatting.py"


def _patch_passing_gates_through_n1(monkeypatch) -> None:
    from factory.schemas import G2Result, G3Result, G4Result, G5Result, G6Result, GateResult, OrganizerChecks

    monkeypatch.setattr("factory.gates.count_added_executable_lines", lambda *_a, **_k: 2)
    monkeypatch.setattr("factory.generator.run_g1", lambda _ctx: GateResult(passed=True))
    monkeypatch.setattr(
        "factory.gates.evaluate_base_feature_ratio",
        lambda *_a, **_k: {
            "fail_ratio": 1.0,
            "n_failed": 5,
            "total": 5,
            "passed_ids": [],
            "failed_ids": ["t1", "t2", "t3", "t4", "t5"],
            "failure_types": [],
        },
    )
    monkeypatch.setattr("factory.generator.run_g5_traceability", lambda *_a, **_k: G5Result(passed=True))
    monkeypatch.setattr(
        "factory.generator.run_g2",
        lambda *_a, **_k: G2Result(
            passed=True,
            base_failed=["f::a", "f::b", "f::c", "f::d", "f::e"],
            patched_passed=["f::a", "f::b", "f::c", "f::d", "f::e"],
            organizer_checks=OrganizerChecks(
                original_repo_works=True,
                tests_pass_with_implementation=True,
                tests_fail_without_feature=True,
            ),
        ),
    )
    monkeypatch.setattr("factory.generator.run_g3", lambda *_a, **_k: G3Result(passed=True))
    monkeypatch.setattr("factory.generator.run_g4", lambda *_a, **_k: G4Result(passed=True))
    monkeypatch.setattr(
        "factory.generator.run_g6_mutation",
        lambda *_a, **_k: G6Result(passed=True, mutants=4, killed=4, kill_rate=1.0),
    )
    monkeypatch.setattr(
        "factory.generator._run_official_harbor_check",
        lambda *_a, **_k: {"passed": True, "nop": {"reward": 0.0}, "oracle": {"reward": 1.0}},
    )
    monkeypatch.setattr("factory.generator.run_n1_upstream_novelty", lambda *_a, **_k: GateResult(passed=True))


def test_g7_inconclusive_skips_audit_retries_once_and_rejects(tmp_path: Path, monkeypatch) -> None:
    from factory.gates_advanced import classify_g7_inconclusive
    from factory.generator import generate_and_validate_task
    from factory.repo import TestResult
    from factory.schemas import G7Result

    cases = [
        ("empty_patch", {"grading": {"reward": 0.0}, "attempts_log": [{"reward": 0.0}], "last_patch": "", "failure_output": "AssertionError"}),
        ("find_block_err", {"grading": {"reward": 0.0, "error": "FIND block not matched verbatim"}, "attempts_log": [{"reward": 0.0}], "last_patch": "diff", "failure_output": "fail"}),
        ("empty_failure_output", {"grading": {"reward": 0.0}, "attempts_log": [{"reward": 0.0}], "last_patch": "diff", "failure_output": ""}),
        ("empty_attempts_log", {"grading": {"reward": 0.0}, "attempts_log": [], "last_patch": "diff", "failure_output": "AssertionError"}),
    ]

    for name, ev in cases:
        sub = tmp_path / name
        sub.mkdir()
        cfg, plan, _, _ = _seed_task_dir_for_audit(sub)
        monkeypatch.chdir(sub)
        monkeypatch.setenv("LLM_PROVIDER", "mock")
        _patch_passing_gates_through_n1(monkeypatch)

        g7_res = G7Result(passed=False, solved=False, attempts=2, evidence=ev)
        is_inc, _ = classify_g7_inconclusive(g7_res)
        assert is_inc is True, f"Case {name} should classify as inconclusive"

        solver_calls = 0
        audit_calls = 0

        def _fake_solver(*_a, **_k):
            nonlocal solver_calls
            solver_calls += 1
            return g7_res

        def _fake_audit(**_k):
            nonlocal audit_calls
            audit_calls += 1
            return {"ran": True, "verdict": "solver_error", "quotes_verified": True}

        monkeypatch.setattr("factory.generator.run_g7_solver", _fake_solver)
        monkeypatch.setattr("factory.generator.run_g7_fairness_audit", _fake_audit)

        accepted, pkg_path, rep = generate_and_validate_task(
            plan, cfg, "2026-11-30__test", TestResult(passed=True, total=1, n_passed=1), UsageLedger()
        )
        assert solver_calls == 2, f"{name}: expected initial solver + 1 retry"
        assert audit_calls == 0, f"{name}: fairness audit must never run on inconclusive G7 result"
        assert accepted is False
        assert pkg_path is None
        assert rep.first_failing_gate == "G7_solver"
        assert rep.difficulty_label.startswith("solver inconclusive")
        assert "hard" not in rep.difficulty_label
        assert rep.gates["G7_audit"]["verdict"] == "inconclusive"


def test_g7_inconclusive_marks_inconclusive_when_configured_and_allows_retry_pass(tmp_path: Path, monkeypatch) -> None:
    from factory.generator import generate_and_validate_task
    from factory.repo import TestResult
    from factory.schemas import G7Result

    # Mode 1: solver_inconclusive_action == "inconclusive" accepts & labels task.toml cleanly without audit
    sub1 = tmp_path / "mark_inconclusive"
    sub1.mkdir()
    cfg1, plan1, _, _ = _seed_task_dir_for_audit(sub1)
    cfg1.gates.solver_inconclusive_action = "inconclusive"
    monkeypatch.chdir(sub1)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    _patch_passing_gates_through_n1(monkeypatch)

    audit_calls = 0
    monkeypatch.setattr(
        "factory.generator.run_g7_solver",
        lambda *_a, **_k: G7Result(
            passed=False,
            solved=False,
            attempts=2,
            evidence={"grading": {"reward": 0.0, "error": "git apply failed"}, "attempts_log": [], "last_patch": "", "failure_output": ""},
        ),
    )

    def _forbid_audit(**_k):
        nonlocal audit_calls
        audit_calls += 1
        raise AssertionError("Fairness audit should not run")

    monkeypatch.setattr("factory.generator.run_g7_fairness_audit", _forbid_audit)
    accepted1, pkg1, rep1 = generate_and_validate_task(
        plan1, cfg1, "2026-11-30__test", TestResult(passed=True, total=1, n_passed=1), UsageLedger()
    )
    assert audit_calls == 0
    assert accepted1 is True
    assert pkg1 is not None and pkg1.exists()
    assert rep1.difficulty_label.startswith("solver inconclusive")
    assert rep1.gates["G7_audit"]["verdict"] == "inconclusive"
    assert "solver inconclusive" in (pkg1 / "task.toml").read_text(encoding="utf-8")

    # Mode 2: initial inconclusive -> retry succeeds -> accepted without audit
    sub2 = tmp_path / "retry_succeeds"
    sub2.mkdir()
    cfg2, plan2, _, _ = _seed_task_dir_for_audit(sub2)
    monkeypatch.chdir(sub2)
    calls = 0

    def _recovering_solver(*_a, **_k):
        nonlocal calls
        calls += 1
        if calls == 1:
            return G7Result(passed=False, solved=False, attempts=2, evidence={"grading": {"reward": 0.0}, "attempts_log": [], "last_patch": "", "failure_output": ""})
        return G7Result(passed=True, solved=True, attempts=1, evidence={"grading": {"reward": 1.0}, "attempts_log": [{"reward": 1.0}], "last_patch": "diff", "failure_output": ""})

    monkeypatch.setattr("factory.generator.run_g7_solver", _recovering_solver)
    accepted2, pkg2, rep2 = generate_and_validate_task(
        plan2, cfg2, "2026-11-30__test", TestResult(passed=True, total=1, n_passed=1), UsageLedger()
    )
    assert calls == 2
    assert accepted2 is True
    assert pkg2 is not None
    assert rep2.gates["G7_solver"]["passed"] is True
