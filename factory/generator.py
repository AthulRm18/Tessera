"""Task generator & full gate validation orchestrator.

Gate order (cheapest first, fail fast):
1. G1: Clean apply + syntax compile
2. Pre-check (G2 F2P, G3 P2P, G4 determinism)
3. G5: Traceability & interface completeness
4. G6: Scoped container mutation (added src/ lines only; survivors trigger repair)
5. Harbor 0.25.x packaging + Official `harbor run` `nop` (0.0) & `oracle` (1.0)
6. N1: Upstream-novelty check against live fetched default branch
7. G7: Independent solver using distinct capable model (sees ONLY instruction.md + base repo)

Supports resumable stages under `runs/<run_id>/<task_id>/`, max 2 automated repairs,
hard run/task budget guards, and automatic `fail_to_pass.json` / `pass_to_pass.json` extraction.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markup import escape

from factory.config import FactoryConfig
from factory.gates import GateContext, run_g1, run_g2, run_g3, run_g4
from factory.gates_advanced import (
    classify_g7_inconclusive,
    classify_task_shape,
    extract_patch_src_files,
    run_g5_traceability,
    run_g6_mutation,
    run_g7_fairness_audit,
    run_g7_solver,
    run_n1_upstream_novelty,
)
from factory.llm import UsageLedger, call_llm
from factory.packager import (
    guard_package_deletion,
    package_task,
    update_task_toml_difficulty_label,
)
from factory.repo import TestResult, safe_test_filename
from factory.schemas import (
    AcceptanceCriterion,
    TaskMetadata,
    TaskPlan,
    ValidationReport,
)
from factory.verify import HARBOR_BUILD_HEADROOM_S, build_harbor_subprocess_cmd, harbor_uses_wsl

console = Console()


class BudgetExceededError(Exception):
    """Raised when token or estimated cost budget limit is reached."""


def check_budget_guard(
    cfg: FactoryConfig,
    ledger: UsageLedger,
    task_tokens: int = 0,
    task_cost: float = 0.0,
) -> None:
    """Check run-level and task-level budget limits; raises BudgetExceededError if exceeded."""
    run_tokens = ledger.total_input_tokens + ledger.total_output_tokens
    if run_tokens >= cfg.budget.max_tokens_per_run:
        raise BudgetExceededError(
            f"Run token budget reached: {run_tokens} >= {cfg.budget.max_tokens_per_run}"
        )
    if ledger.total_cost_usd >= cfg.budget.max_cost_per_run:
        raise BudgetExceededError(
            f"Run cost budget reached: estimated ${ledger.total_cost_usd:.4f} >= ${cfg.budget.max_cost_per_run:.2f}"
        )
    if task_tokens >= cfg.budget.max_tokens_per_task:
        raise BudgetExceededError(
            f"Task token budget reached: {task_tokens} >= {cfg.budget.max_tokens_per_task}"
        )
    if task_cost >= cfg.budget.max_cost_per_task:
        raise BudgetExceededError(
            f"Task cost budget reached: estimated ${task_cost:.4f} >= ${cfg.budget.max_cost_per_task:.2f}"
        )


REQUIREMENTS_SYSTEM_PROMPT = """You are a senior technical specifications writer creating coding benchmark tasks for evaluating AI coding systems.
Write clear, unambiguous, achievable requirements for a NEW feature or behaviour extension to an existing repository.
Strict rules:
1. Include a `## Acceptance Criteria` section with numbered criteria (`- **AC1**: ...`, `- **AC2**: ...`, ...).
2. Include a thorough `## Interface` section listing EVERY public symbol name under `### Symbols` (as `- `symbol_name``) and exact signatures, parameter names/types, defaults, return types, and the EXACT error/exception strings or CLI output formats under `### Contract Details`.
3. Explicitly specify that the entire existing repository test suite must continue passing without regression (and mention startup import constraints if relevant, e.g. avoiding eager top-level stdlib imports at module import time).
4. Include a `## Compatibility & Out of Scope` section bounding the task.
5. Absolutely NO implementation hints, pseudocode, code snippets for the solution, or file diffs. Specify WHAT, never HOW.

Format your output cleanly in Markdown (do NOT wrap inside JSON) using these exact top-level headings:
# <Task Title>

## Problem Description
...

## Acceptance Criteria
- **AC1**: ...
- **AC2**: ...

## Interface
### Symbols
- `SymbolName`

### Contract Details
...

## Compatibility & Out of Scope
- ...
- The entire existing repository test suite must continue to pass with zero regressions.
"""


def _parse_requirements_response(
    raw: str, plan: TaskPlan
) -> tuple[str, list[AcceptanceCriterion], list[str]]:
    """Parse either JSON (mock/legacy) or structured Markdown output from generate_requirements."""
    stripped = raw.strip()
    if stripped.startswith("{"):
        data = json.loads(stripped, strict=False)
        criteria_raw = data.get("acceptance_criteria", [])
        criteria: list[AcceptanceCriterion] = []
        for i, c in enumerate(criteria_raw, 1):
            if isinstance(c, dict):
                criteria.append(AcceptanceCriterion(id=str(c.get("id", f"AC{i}")), text=str(c.get("text", ""))))
            else:
                txt = str(c).strip()
                m_ac = re.match(r"^(AC\d+)\s*[:\-]\s*(.+)$", txt)
                criteria.append(
                    AcceptanceCriterion(id=m_ac.group(1), text=m_ac.group(2))
                    if m_ac
                    else AcceptanceCriterion(id=f"AC{i}", text=txt)
                )
        if not criteria:
            criteria = [AcceptanceCriterion(id="AC1", text=plan.description)]

        iface_raw = data.get("interface", {})
        if isinstance(iface_raw, dict):
            symbols = list(iface_raw.get("symbols", plan.target_symbols))
            details_str = str(iface_raw.get("details", ""))
        else:
            symbols = list(plan.target_symbols)
            details_str = str(iface_raw)

        md_text = data.get("markdown_text")
        if not md_text:
            criteria_lines = "\n".join(f"- **{c.id}**: {c.text}" for c in criteria)
            symbols_str = "\n".join(f"- `{s}`" for s in symbols)
            out_scope = data.get("out_of_scope", "Do not alter unrelated modules or break existing CLI tests.")
            md_text = (
                f"# {data.get('title', plan.title)}\n\n"
                f"## Problem Description\n\n{data.get('problem_description', plan.description)}\n\n"
                f"## Acceptance Criteria\n\n{criteria_lines}\n\n"
                f"## Interface\n\n### Symbols\n{symbols_str}\n\n### Contract Details\n{details_str}\n\n"
                f"## Compatibility & Out of Scope\n\n{out_scope}\n"
                "- The entire existing repository test suite must continue to pass with zero regressions.\n"
            )
        return md_text, criteria, symbols

    # Markdown output path
    md_text = stripped
    if md_text.startswith("```"):
        lines = md_text.splitlines()
        md_text = "\n".join(lines[1:-1] if lines and lines[-1].startswith("```") else lines[1:]).strip()

    criteria = []
    for m in re.finditer(r"[-*\d.]*\s*\*{0,2}(AC\d+)\*{0,2}\s*[:\-]\s*(.+)", md_text):
        criteria.append(AcceptanceCriterion(id=m.group(1), text=m.group(2).strip()))
    if not criteria:
        criteria = [AcceptanceCriterion(id="AC1", text=plan.description)]

    symbols: list[str] = []
    sym_sec = re.search(r"###\s*Symbols\s*\n(.*?)(?=\n##|\n###|\Z)", md_text, re.DOTALL)
    if sym_sec:
        for line in sym_sec.group(1).splitlines():
            m_sym = re.search(r"`([^`]+)`", line)
            if m_sym:
                symbols.append(m_sym.group(1).strip())
    if not symbols:
        symbols = list(plan.target_symbols)

    return md_text, criteria, symbols

IMPLEMENTATION_SYSTEM_PROMPT = """You are an expert software developer and test engineer.
Given a repository module (plus package exports & test style example) and `instruction.md`:
Produce:
1. Search-and-replace edit blocks ONLY on `src/` files using exact verbatim lines from the supplied source.
   - NEVER modify existing test files.
   - Respect lightweight module import rules (lazy-import any new stdlib modules inside functions/methods rather than at module top-level).
2. Comprehensive pytest feature tests verifying EVERY numbered acceptance criterion.
   - Tag every test function directly with its criterion ID comment immediately above `def test_...` (e.g., `# AC1`).
   - Follow Click's testing style (`import click`, `from click.testing import CliRunner`, `pytest.raises`).
   - CRITICAL: Do NOT fail pytest collection when the feature is absent on the base commit! Look up newly added symbols inside each test body (e.g. `assert hasattr(click, "...")` or inner `from ... import ...`) rather than top-level module imports of brand-new symbols. That ensures collection succeeds and each test FAILS cleanly on the base commit with `AssertionError` / `AttributeError` / `ImportError`.
   - Assert observable behaviour, exact specified error messages, and contracts (NEVER private internal attributes). Include 2-5 inline edge/adjacent assertions.

Use this EXACT format (do NOT wrap inside JSON):

TEST_FILENAME: test_feature_name.py

FILE: src/path/to/file.py
<<<<<<< SEARCH
exact existing lines copied verbatim from source
=======
replacement lines
>>>>>>> REPLACE

```python
# TEST_CODE
from __future__ import annotations
...
```
"""

REPAIR_SYSTEM_PROMPT = """You are an expert software developer and test engineer repairing a benchmark task that failed an automated gate.
Review the exact gate failure feedback (e.g. edit mismatch, fail-to-pass error, regression failure, traceability gap, or surviving mutation lines), `instruction.md`, previous patch, and previous tests.
Fix the edits and/or tests (keeping `instruction.md` contracts exact and consistent) so that:
1. Every SEARCH block matches exact verbatim lines from the base `src/` source.
2. Feature tests collect cleanly without collection-time ImportError on base repo, FAIL on base repo, and PASS on patched repo.
3. Zero baseline regression tests fail (watch out for Click's `test_light_imports` startup import checks!).
4. Every AC (`AC1`..) has a `# ACn` tagged test, and tests kill code mutants (strengthen assertions if mutants survived!).

Use this EXACT format (do NOT wrap inside JSON):

NOTES: Brief summary of fixes made

FILE: src/path/to/file.py
<<<<<<< SEARCH
exact existing base lines copied verbatim
=======
replacement lines
>>>>>>> REPLACE

```python
# TEST_CODE
from __future__ import annotations
...
```
"""


def _extract_tagged_sections(
    raw_content: str,
    fallback_filename: str,
    repo_path: Path | None = None,
    base_commit: str = "",
    fallback_patch: str = "",
) -> tuple[str, str, str]:
    """Extract/synthesize patch, test_code, and optional filename from SEARCH/REPLACE + python code block."""
    # Filename
    fname_m = re.search(r"TEST_FILENAME:\s*([^\n]+)", raw_content)
    if not fname_m:
        fname_m = re.search(r"<<<TEST_FILENAME>>>\s*(.*?)\s*<<<END_TEST_FILENAME>>>", raw_content, re.DOTALL)
    fname = fname_m.group(1).strip() if fname_m else fallback_filename

    # Test code: either <<<TEST_CODE>>>...<<<END_TEST_CODE>>> OR last ```python ... ``` block containing `def test_`
    tc_m = re.search(r"<<<TEST_CODE>>>\s*(.*?)\s*<<<END_TEST_CODE>>>", raw_content, re.DOTALL)
    test_code = tc_m.group(1) if tc_m else None
    if test_code is None:
        py_blocks = re.findall(r"```python\s*\n(.*?)```", raw_content, re.DOTALL)
        test_blocks = [b for b in py_blocks if "def test_" in b]
        if test_blocks:
            test_code = test_blocks[-1]

    patch = ""
    if repo_path is not None and base_commit:
        from factory.repo import synthesize_patch_from_response
        ok, synth_patch, err = synthesize_patch_from_response(repo_path, base_commit, raw_content)
        if ok:
            patch = synth_patch
        else:
            console.print(f"  [yellow]Edit synthesis note:[/yellow] {escape(str(err))}")

    if not patch:
        patch = fallback_patch

    return (
        patch,
        (test_code or "").strip().replace("\r\n", "\n") + "\n",
        fname,
    )


def _read_repo_context(repo_path: Path, rel_path: str, max_chars: int = 55000) -> str:
    p = repo_path / rel_path
    if not p.exists():
        return ""
    text = p.read_text(encoding="utf-8", errors="replace")
    if len(text) > max_chars:
        half = max_chars // 2
        return text[:half] + "\n\n# ... [middle omitted for size] ...\n\n" + text[-half:]
    return text


def generate_requirements(
    plan: TaskPlan,
    module_code: str,
    cfg: FactoryConfig,
    ledger: UsageLedger,
    task_dir: Path,
) -> tuple[str, list[AcceptanceCriterion], list[str]]:
    """Stage 1: Generate requirements.md (`instruction.md`) with ACs and exact Interface contract."""
    req_file = task_dir / "requirements.md"
    meta_file = task_dir / "requirements_meta.json"

    if req_file.exists() and meta_file.exists():
        console.print(f"  [cyan]Resuming Stage 1:[/cyan] requirements loaded from {task_dir.name}")
        with open(meta_file, encoding="utf-8") as f:
            data = json.load(f)
            criteria = [AcceptanceCriterion(**c) for c in data.get("criteria", [])]
            symbols = data.get("symbols", [])
            return req_file.read_text(encoding="utf-8"), criteria, symbols

    check_budget_guard(cfg, ledger)

    shape_notes = ""
    if getattr(plan, "disallow_single_kwarg", False):
        shape_notes += (
            "\nShape Requirement: Do NOT design this as simply adding a single keyword parameter with validation. "
            "Focus on behavioural interactions across existing APIs/features.\n"
        )
    if getattr(plan, "disallow_scoped_context", False):
        shape_notes += (
            "\nPattern Requirement: Do NOT design this as a scoped rule activated inside a `with` block "
            "(context manager or context-local state). Change direct, always-on behaviour of existing APIs.\n"
        )
    if getattr(plan, "require_multi_feature", False):
        shape_notes += (
            "\nMulti-Feature Requirement: Ensure the contract spans 2 or more existing features or source modules.\n"
        )

    prompt = (
        f"Task Title: {plan.title}\n"
        f"Target Module: {plan.module}\n"
        f"Target Symbols: {', '.join(sorted(plan.target_symbols))}\n"
        f"Behaviour Axis: {plan.behaviour_axis}\n"
        f"Interaction Partner: {plan.interaction_partner or 'None'}\n"
        f"Problem Summary: {plan.description}\n"
        + shape_notes
        + (f"Quoted Current Behaviour ({plan.module}):\n```\n{plan.quoted_excerpt}\n```\n" if plan.quoted_excerpt else "")
        + (f"Missing Behaviour Statement: {plan.missing_behaviour}\n" if plan.missing_behaviour else "")
        + f"\nRelevant Base Source ({plan.module}):\n```\n{module_code[:15000]}\n```\n"
    )

    data = call_llm(
        messages=[
            {"role": "system", "content": REQUIREMENTS_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        provider_env=cfg.llm.provider_env,
        model_env=cfg.llm.model_env,
        ledger=ledger,
        cache_dir=cfg.output.cache_dir,
        max_tokens=cfg.llm.max_tokens,
        temperature=cfg.llm.temperature,
        expect_json=False,
        reasoning_effort=getattr(cfg.llm, "generator_reasoning_effort", "medium"),
    )

    md_text, criteria, symbols = _parse_requirements_response(str(data.get("content", "")), plan)

    req_file.write_text(md_text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    with open(meta_file, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"criteria": [c.model_dump() for c in criteria], "symbols": symbols}, f, indent=2)

    return md_text, criteria, symbols


def generate_implementation_and_tests(
    plan: TaskPlan,
    requirements_md: str,
    module_code: str,
    extra_context: str,
    cfg: FactoryConfig,
    ledger: UsageLedger,
    task_dir: Path,
) -> tuple[str, str, str]:
    """Stage 2: Generate reference patch and feature tests."""
    patch_file = task_dir / "reference.patch"
    test_meta_file = task_dir / "test_meta.json"

    if patch_file.exists() and test_meta_file.exists():
        console.print(f"  [cyan]Resuming Stage 2:[/cyan] implementation and tests loaded from {task_dir.name}")
        with open(test_meta_file, encoding="utf-8") as f:
            data = json.load(f)
            test_file = task_dir / data["test_filename"]
            if test_file.exists():
                return patch_file.read_text(encoding="utf-8"), test_file.read_text(encoding="utf-8"), data["test_filename"]

    check_budget_guard(cfg, ledger)

    shape_notes = ""
    if getattr(plan, "disallow_single_kwarg", False):
        shape_notes += "SHAPE RULE: Do NOT implement a single keyword-parameter validator alone; implement behavioural interaction changes across existing features/APIs.\n"
    if getattr(plan, "disallow_scoped_context", False):
        shape_notes += "PATTERN RULE: Do NOT add a context manager, ContextVar, or other scoped `with`-block state; change direct behaviour of existing APIs.\n"
    if getattr(plan, "require_multi_feature", False):
        shape_notes += (
            "MULTI-MODULE/FEATURE RULE: Modify behaviour across 2 or more existing features or src/ modules "
            "(for example both the primary module and interaction partner module) where appropriate.\n"
        )

    prompt = (
        f"Task Title: {plan.title}\n"
        f"Module: {plan.module}\n"
        f"Interaction Partner: {plan.interaction_partner or 'None'}\n"
        f"Test Framework: {cfg.repo.result_format}\n"
        + shape_notes + "\n"
        + (f"Quoted Current Behaviour:\n```\n{plan.quoted_excerpt}\n```\n" if plan.quoted_excerpt else "")
        + (f"Missing Behaviour:\n{plan.missing_behaviour}\n\n" if plan.missing_behaviour else "")
        + f"Specification (`instruction.md`):\n{requirements_md}\n\n"
        f"Base Source (`{plan.module}`):\n```\n{module_code[:45000]}\n```\n\n"
        f"Additional Repository Context:\n{extra_context[:24000]}\n"
    )

    data = call_llm(
        messages=[
            {"role": "system", "content": IMPLEMENTATION_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        provider_env=cfg.llm.provider_env,
        model_env=cfg.llm.model_env,
        ledger=ledger,
        cache_dir=cfg.output.cache_dir,
        max_tokens=cfg.llm.max_tokens,
        temperature=cfg.llm.temperature,
        expect_json=False,
        reasoning_effort=getattr(cfg.llm, "generator_reasoning_effort", "medium"),
    )

    default_fname = f"test_{plan.plan_id}.py"
    patch, test_code, test_filename = _extract_tagged_sections(
        str(data.get("content", "")),
        default_fname,
        repo_path=Path(cfg.repo.path).resolve(),
        base_commit=cfg.repo.base_ref,
    )
    if test_code.startswith("```"):
        tlines = test_code.splitlines()
        test_code = "\n".join(tlines[1:-1] if tlines and tlines[-1].startswith("```") else tlines[1:]) + "\n"
    # The name reaches shell commands and file paths: allow only test_<word>.py.
    test_filename = safe_test_filename(test_filename, fallback=default_fname)

    patch_file.write_text(patch, encoding="utf-8", newline="\n")
    test_path = task_dir / test_filename
    test_path.write_text(test_code.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    with open(test_meta_file, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"test_filename": test_filename}, f, indent=2)

    return patch, test_code, test_filename


# Banned in both feature tests and reference patches: the hackathon rules forbid tests that need
# external network access or real credentials, and malicious code in the solution.
_NETWORK_AND_SECRET_PATTERNS: list[tuple[str, str]] = [
    (
        r"\b(?:urllib\.request|urllib3|http\.client|ftplib|smtplib|httpx\.|aiohttp\.|socket\.)"
        r"|\brequests\.(?:get|post|put|patch|delete|head|request|Session)\b",
        "network call",
    ),
    (r"[\"'](?:curl|wget)[\"']|\b(?:curl|wget)\s+(?:-\S+\s+)*[\"']?https?://", "download command"),
    (r"\b(?:OPENAI|ANTHROPIC|GEMINI|LLM)_API_KEY\b|\.ssh/|\.aws/credentials", "real credential"),
]

# Banned in feature tests only: the library under test may legitimately use these in its own code.
_TEST_ONLY_PATTERNS: list[tuple[str, str]] = [
    (r"\btime\.(?:sleep|time|monotonic)\s*\(", "wall-clock timing"),
    (r"\bdatetime\.(?:now|utcnow|today)\s*\(", "wall-clock datetime"),
    (r"\.isatty\s*\(|\b(?:os|shutil)\.get_terminal_size\s*\(", "terminal detection"),
    (r"\bassert\b[^\n]*\blist\s*\(\s*set\s*\(", "unordered set-to-list assertion"),
]

_OUT_OF_SCOPE_SECURITY_TERMS = re.compile(
    r"\b(?:exploit\w*|backdoor\w*|keylogger\w*|reverse[\s-]shells?|privilege[\s-]escalation|exfiltrat\w*)\b",
    re.IGNORECASE,
)


def _find_banned_patterns(code: str, patterns: list[tuple[str, str]]) -> list[str]:
    """Return one violation per matched pattern, ignoring whole-line `#` comments."""
    code = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
    return [
        f"Disallowed non-hermetic pattern ({label}) matched /{pat}/"
        for pat, label in patterns
        if re.search(pat, code)
    ]


def check_test_hygiene(test_code: str) -> tuple[bool, list[str]]:
    """Deterministic check that feature tests avoid network, credentials, wall-clock timing, raw TTY, or unordered dependencies."""
    violations = _find_banned_patterns(test_code, _NETWORK_AND_SECRET_PATTERNS + _TEST_ONLY_PATTERNS)
    return (len(violations) == 0), violations


def check_patch_hygiene(patch_text: str) -> tuple[bool, list[str]]:
    """Deterministic check that lines added by the reference patch make no network calls and read no real credentials."""
    added = "\n".join(
        line[1:] for line in patch_text.splitlines() if line.startswith("+") and not line.startswith("+++")
    )
    violations = _find_banned_patterns(added, _NETWORK_AND_SECRET_PATTERNS)
    return (len(violations) == 0), violations


def check_plan_scope(plan: TaskPlan) -> tuple[bool, list[str]]:
    """Reject plans whose title or description describe exploit or malware work (out of hackathon scope)."""
    hits = sorted({m.group(0).lower() for m in _OUT_OF_SCOPE_SECURITY_TERMS.finditer(f"{plan.title}\n{plan.description}")})
    violations = [f"Out-of-scope security term `{hit}` in plan title/description" for hit in hits]
    return (len(violations) == 0), violations


def patch_package_names(patch_text: str) -> set[str]:
    """Top-level package names (e.g. ``click`` for ``src/click/types.py``) touched by a patch."""
    return {
        parts[1]
        for path in extract_patch_src_files(patch_text)
        if len(parts := path.split("/")) > 2
    }


def _is_private_name(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _root_name(node: ast.expr) -> str | None:
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _patch_introduced_names(patch_text: str) -> set[str]:
    """Private identifiers that appear only on added lines of a patch (i.e. new in the reference solution)."""
    added: set[str] = set()
    existing: set[str] = set()
    for line in patch_text.replace("\r\n", "\n").splitlines():
        if line.startswith(("+++", "---", "diff ", "@@", "index ")):
            continue
        bucket = added if line.startswith("+") else existing
        bucket.update(n for n in re.findall(r"\b_\w+", line) if _is_private_name(n))
    return added - existing


def check_private_api_usage(
    test_code: str, instruction_md: str, patch_text: str
) -> tuple[bool, list[str], list[str]]:
    """Check that feature tests do not rely on private library names the instruction never declares.

    A solver only sees ``instruction.md`` and the base repository. An undeclared
    ``_private`` name that only the reference patch introduces cannot be known
    by a solver, so it is a violation. An undeclared private name that already
    exists in the base repository is visible to a solver but couples the test to
    internals, so it is reported as a warning.

    Returns (passed, violations, warnings).
    """
    package_names = patch_package_names(patch_text)
    try:
        tree = ast.parse(test_code)
    except SyntaxError:
        return True, [], []  # G1 reports syntax errors.

    def in_package(dotted: str) -> bool:
        return dotted.split(".")[0] in package_names

    library_names: set[str] = set()
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if in_package(alias.name):
                    used.update(p for p in alias.name.split(".") if _is_private_name(p))
                    library_names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module and in_package(node.module):
            used.update(p for p in node.module.split(".") if _is_private_name(p))
            for alias in node.names:
                if _is_private_name(alias.name):
                    used.add(alias.name)
                library_names.add(alias.asname or alias.name)

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and _is_private_name(node.attr) and _root_name(node.value) in library_names:
            used.add(node.attr)
        elif isinstance(node, ast.Call) and node.args:
            target = node.args[0]
            # monkeypatch.setattr("pkg.mod._name", ...)
            if isinstance(target, ast.Constant) and isinstance(target.value, str) and in_package(target.value):
                used.update(p for p in target.value.split(".") if _is_private_name(p))
            # getattr/setattr/delattr/monkeypatch.*attr(module, "_name", ...)
            elif len(node.args) >= 2 and _root_name(target) in library_names:
                name_arg = node.args[1]
                if isinstance(name_arg, ast.Constant) and isinstance(name_arg.value, str) and _is_private_name(name_arg.value):
                    used.add(name_arg.value)

    undeclared = sorted(
        name for name in used if not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", instruction_md)
    )
    introduced = _patch_introduced_names(patch_text)
    violations = [
        f"Feature tests use private name `{name}` that only the reference patch introduces "
        "and instruction.md does not declare"
        for name in undeclared
        if name in introduced
    ]
    warnings = [
        f"Feature tests use existing private name `{name}` of the base repository"
        for name in undeclared
        if name not in introduced
    ]
    return (len(violations) == 0), violations, warnings


def run_preflight_early_checks(
    patch_file: Path,
    test_file: Path,
    patch_text: str,
    test_code: str,
    cfg: FactoryConfig,
) -> tuple[bool, str, str, dict[str, Any]]:
    """Run deterministic Section 4 pre-checks (0-exec-lines, hygiene, G1, native base_fail_ratio).

    Returns (passed, gate_name, reason, gates_evidence).
    Used both inside `generate_and_validate_task` and for offline inspection/diagnostics.
    """
    from factory.gates import count_added_executable_lines, evaluate_base_feature_ratio

    repo_root = Path(cfg.repo.path).resolve()
    src_prefix = "src/" if (repo_root / "src").is_dir() else ""
    gates_ev: dict[str, Any] = {}

    exec_lines = count_added_executable_lines(patch_text, src_prefix=src_prefix)
    gates_ev["Precheck_patch"] = {
        "passed": exec_lines > 0,
        "added_executable_lines": exec_lines,
        "src_prefix": src_prefix,
    }
    if exec_lines == 0:
        return False, "Precheck_patch", "Reference patch adds no executable lines under src/", gates_ev

    hyg_ok, hyg_err = check_test_hygiene(test_code)
    gates_ev["Precheck_hygiene"] = {"passed": hyg_ok, "violations": hyg_err}
    if not hyg_ok:
        return False, "Precheck_hygiene", "; ".join(hyg_err), gates_ev

    patch_hyg_ok, patch_hyg_err = check_patch_hygiene(patch_text)
    gates_ev["Precheck_patch_hygiene"] = {"passed": patch_hyg_ok, "violations": patch_hyg_err}
    if not patch_hyg_ok:
        return False, "Precheck_patch_hygiene", "; ".join(patch_hyg_err), gates_ev

    ctx = GateContext(
        repo_path=repo_root,
        base_commit=cfg.repo.base_ref,
        patch_path=patch_file,
        feature_test_paths=[test_file],
        regression_test_paths=[],
        test_cmd=cfg.repo.test_cmd,
        result_format=cfg.repo.result_format,
        timeout_s=cfg.repo.timeout_s,
        determinism_runs=cfg.gates.determinism_runs,
        setup_cmd=cfg.repo.setup_cmd,
        docker_image=cfg.repo.docker_image,
    )

    g1 = run_g1(ctx)
    gates_ev["G1"] = g1.model_dump()
    if not g1.passed:
        return False, "G1", str(g1.evidence), gates_ev

    base_chk = evaluate_base_feature_ratio(
        ctx,
        min_fail_ratio=cfg.gates.base_fail_ratio_min,
        min_fail_count=cfg.gates.fail_to_pass_min_count,
    )
    gates_ev["Precheck_base_ratio"] = {k: v for k, v in base_chk.items() if k != "raw_output"}
    b_ratio = float(base_chk["fail_ratio"])
    b_failed = int(base_chk["n_failed"])
    b_total = int(base_chk["total"])
    if b_ratio < cfg.gates.base_fail_ratio_repair_min:
        return (
            False,
            "Precheck_base_ratio",
            f"feature likely exists or tests do not exercise it (base_fail_ratio={b_ratio:.2f} < {cfg.gates.base_fail_ratio_repair_min:.2f}, {b_failed}/{b_total} failed)",
            gates_ev,
        )
    if b_ratio < cfg.gates.base_fail_ratio_min or b_failed < cfg.gates.fail_to_pass_min_count:
        return (
            False,
            "Precheck_base_ratio_repairable",
            f"Only {b_failed}/{b_total} failed on base (ratio={b_ratio:.2f}, min={cfg.gates.base_fail_ratio_min:.2f}, min_count={cfg.gates.fail_to_pass_min_count})",
            gates_ev,
        )

    return True, "ok", "ok", gates_ev


def _clean_diff_text(patch: str) -> str:
    p = patch.strip().replace("\r\n", "\n")
    if p.startswith("```"):
        lines = p.splitlines()
        p = "\n".join(lines[1:-1] if lines and lines[-1].startswith("```") else lines[1:])
    if p and not p.endswith("\n"):
        p += "\n"
    return p


def repair_task(
    plan: TaskPlan,
    requirements_md: str,
    failing_gate: str,
    error_msg: str,
    prev_patch: str,
    prev_test: str,
    test_filename: str,
    module_code: str,
    cfg: FactoryConfig,
    ledger: UsageLedger,
    task_dir: Path,
    repair_idx: int,
) -> tuple[str, str]:
    """Execute one repair iteration with structured gate feedback."""
    check_budget_guard(cfg, ledger)
    console.print(f"  [yellow]Executing repair #{repair_idx}[/yellow] after {failing_gate} failure...")
    clean_error = re.sub(r"tessera_[A-Za-z0-9_]+", "tessera_wt", error_msg)
    clean_error = re.sub(r"\bin\s+\d+(?:\.\d+)?s\b", "in <TIME>s", clean_error)
    clean_error = re.sub(r"pytest-of-[A-Za-z0-9_.-]+", "pytest-of-user", clean_error)
    clean_error = re.sub(r"0x[0-9a-fA-F]+", "0xADDR", clean_error)

    prompt = (
        f"Task: {plan.title}\n"
        f"Module: {plan.module}\n"
        f"Failing Gate: {failing_gate}\n"
        f"Gate Failure Feedback:\n{clean_error}\n\n"
        f"Specification (`instruction.md`):\n{requirements_md}\n\n"
        f"Base Source (`{plan.module}`):\n```\n{module_code[:50000]}\n```\n\n"
        f"Previous Patch:\n```diff\n{prev_patch}\n```\n\n"
        f"Previous Test Code:\n```\n{prev_test}\n```\n"
    )

    data = call_llm(
        messages=[
            {"role": "system", "content": REPAIR_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        provider_env=cfg.llm.provider_env,
        model_env=cfg.llm.model_env,
        ledger=ledger,
        cache_dir=cfg.output.cache_dir,
        max_tokens=cfg.llm.max_tokens,
        temperature=cfg.llm.temperature,
        expect_json=False,
        reasoning_effort=getattr(cfg.llm, "generator_reasoning_effort", "medium"),
    )

    new_patch, new_test, _ = _extract_tagged_sections(
        str(data.get("content", "")),
        test_filename,
        repo_path=Path(cfg.repo.path).resolve(),
        base_commit=cfg.repo.base_ref,
        fallback_patch=prev_patch,
    )
    if new_test.startswith("```"):
        tlines = new_test.splitlines()
        new_test = "\n".join(tlines[1:-1] if tlines and tlines[-1].startswith("```") else tlines[1:]) + "\n"
    if not new_patch.strip():
        new_patch = prev_patch
    if not new_test.strip():
        new_test = prev_test

    (task_dir / "reference.patch").write_text(new_patch, encoding="utf-8", newline="\n")
    (task_dir / test_filename).write_text(new_test, encoding="utf-8", newline="\n")
    return new_patch, new_test


def _run_official_harbor_check(
    pkg_path: Path,
    run_dir: Path,
    task_id: str,
    timeout_s: int,
) -> dict[str, Any]:
    """Run official `harbor run` nop and oracle commands and parse reward files."""
    harbor_out = run_dir / "harbor" / task_id
    nop_dir = harbor_out / "nop"
    oracle_dir = harbor_out / "oracle"
    shutil.rmtree(nop_dir, ignore_errors=True)
    shutil.rmtree(oracle_dir, ignore_errors=True)

    def _run_agent(agent: str, out_dir: Path) -> dict[str, Any]:
        use_wsl = harbor_uses_wsl()
        if use_wsl:
            from factory.verify import _to_wsl_path
            pkg_arg = _to_wsl_path(pkg_path)
            out_arg = _to_wsl_path(out_dir)
            cwd_arg = _to_wsl_path(Path.cwd())
        else:
            pkg_arg = str(pkg_path)
            out_arg = str(out_dir)
            cwd_arg = None
        cmd = build_harbor_subprocess_cmd(
            ["run", "-p", pkg_arg, "-a", agent, "-k", "1", "-o", out_arg, "--no-delete", "-y"],
            cwd_posix=cwd_arg,
        )
        harbor_timeout_s = timeout_s + HARBOR_BUILD_HEADROOM_S
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=harbor_timeout_s)
        except subprocess.TimeoutExpired:
            return {
                "agent": agent,
                "returncode": None,
                "reward": None,
                "reward_file": None,
                "grading_summary": {},
                "error": f"harbor {agent} run timed out after {harbor_timeout_s:.0f}s",
            }
        rewards = list(out_dir.glob("**/reward.txt"))
        summaries = list(out_dir.glob("**/grading_summary.json"))
        reward_val: float | None = None
        if rewards:
            try:
                reward_val = float(rewards[0].read_text(encoding="utf-8").strip())
            except ValueError:
                reward_val = None
        summary_data = {}
        if summaries:
            summary_data = json.loads(summaries[0].read_text(encoding="utf-8"))
        return {
            "agent": agent,
            "returncode": proc.returncode,
            "reward": reward_val,
            "reward_file": str(rewards[0]) if rewards else None,
            "grading_summary": summary_data,
        }

    console.print("\n[bold]Harbor Official Validation[/bold] (`nop` & `oracle`)")
    nop_res = _run_agent("nop", nop_dir)
    console.print(f"  harbor nop    -> reward={nop_res['reward']} (expected 0.0)")
    if nop_res["reward"] != 0.0:
        return {"passed": False, "nop": nop_res, "oracle": None, "reason": f"Harbor nop reward={nop_res['reward']}, expected 0.0"}

    oracle_res = _run_agent("oracle", oracle_dir)
    console.print(f"  harbor oracle -> reward={oracle_res['reward']} (expected 1.0)")
    passed = oracle_res["reward"] == 1.0
    if not passed:
        return {"passed": False, "nop": nop_res, "oracle": oracle_res, "reason": f"Harbor oracle reward={oracle_res['reward']}, expected 1.0"}

    console.print("  [green]✓ Official Harbor nop (0.0) & oracle (1.0) passed[/green]")
    return {"passed": True, "nop": nop_res, "oracle": oracle_res, "reason": "ok"}


def generate_and_validate_task(
    plan: TaskPlan,
    cfg: FactoryConfig,
    run_id: str,
    baseline: TestResult,
    ledger: UsageLedger,
    pass_to_pass: list[str] | None = None,
    packages_dir: str | Path | None = None,
    evidence_dir: str | Path = "evidence",
) -> tuple[bool, Path | None, ValidationReport]:
    """Generate, validate (cheapest first: G1 -> G2/G3/G4 -> G5 -> G6 -> Harbor -> N1 -> G7 + Audit), and package a task."""
    run_dir = Path(cfg.output.runs_dir) / run_id
    task_dir = run_dir / plan.plan_id
    task_dir.mkdir(parents=True, exist_ok=True)
    target_packages_dir = Path(packages_dir) if packages_dir is not None else Path(cfg.output.packages_dir)
    ev_root = Path(evidence_dir)

    report_path = task_dir / "validation_report.json"
    if report_path.exists():
        prev = ValidationReport.model_validate_json(report_path.read_text(encoding="utf-8"))
        pkg_candidate = target_packages_dir / plan.plan_id
        if prev.accepted and pkg_candidate.exists():
            console.print(f"\n[cyan]Resuming {plan.plan_id}: already ACCEPTED and packaged.[/cyan]")
            return True, pkg_candidate, prev
        elif not prev.accepted and (task_dir / "rejected.json").exists():
            console.print(f"\n[yellow]Resuming {plan.plan_id}: previously REJECTED ({escape(str(prev.reject_reason))}).[/yellow]")
            return False, None, prev

    console.print(f"\n[bold]Generating Task:[/bold] [cyan]{plan.plan_id}[/cyan] ({escape(plan.title)})")

    scope_ok, scope_err = check_plan_scope(plan)
    if not scope_ok:
        scope_report = ValidationReport(task_id=plan.plan_id, base_commit=cfg.repo.base_ref)
        scope_report.gates["Precheck_scope"] = {"passed": False, "violations": scope_err}
        scope_report.reject_reason = f"Out-of-scope security task: {'; '.join(scope_err)}"
        scope_report.first_failing_gate = "Precheck_scope"
        _persist_rejection(task_dir, plan, scope_report, cfg, evidence_dir=ev_root)
        return False, None, scope_report

    repo_root = Path(cfg.repo.path).resolve()
    from factory.repo import extract_targeted_source
    module_code = extract_targeted_source(repo_root, plan.module, plan.target_symbols, max_chars=45000)
    init_ctx = _read_repo_context(repo_root, "src/click/__init__.py", max_chars=4500)
    imports_test_ctx = _read_repo_context(repo_root, "tests/test_imports.py", max_chars=2000)
    extra_parts = [
        f"--- src/click/__init__.py ---\n{init_ctx}",
        f"--- tests/test_imports.py ---\n{imports_test_ctx}",
    ]
    if plan.interaction_partner and plan.interaction_partner != plan.module:
        partner_code = extract_targeted_source(repo_root, plan.interaction_partner, [], max_chars=16000)
        if partner_code:
            extra_parts.insert(0, f"--- Partner Module: {plan.interaction_partner} ---\n{partner_code}")
    extra_ctx = "\n\n".join(extra_parts)

    tok_start = ledger.total_input_tokens + ledger.total_output_tokens
    cost_start = ledger.total_cost_usd

    def _task_usage() -> tuple[int, float]:
        return (
            (ledger.total_input_tokens + ledger.total_output_tokens) - tok_start,
            ledger.total_cost_usd - cost_start,
        )

    # Stage 1: Requirements
    requirements_md, criteria, interface_symbols = generate_requirements(
        plan=plan,
        module_code=module_code,
        cfg=cfg,
        ledger=ledger,
        task_dir=task_dir,
    )
    t_tok, t_cost = _task_usage()
    check_budget_guard(cfg, ledger, t_tok, t_cost)

    # Stage 2: Implementation & Tests
    patch_text, test_code, test_filename = generate_implementation_and_tests(
        plan=plan,
        requirements_md=requirements_md,
        module_code=module_code,
        extra_context=extra_ctx,
        cfg=cfg,
        ledger=ledger,
        task_dir=task_dir,
    )

    repairs = 0
    max_repairs = cfg.generation.max_repairs
    docker_img = cfg.repo.docker_image
    p2p_list = pass_to_pass or []
    f2p_list: list[str] = []

    validation_report = ValidationReport(
        task_id=plan.plan_id,
        base_commit=cfg.repo.base_ref,
        repairs=0,
    )
    validation_report.gates["Precheck_scope"] = {"passed": True, "violations": []}
    t_task_start = time.monotonic()

    def _run_full_gates_to_n1(allow_repairs: bool) -> tuple[bool, Path | None, TaskMetadata | None, dict[str, Any]]:
        nonlocal patch_text, test_code, repairs, f2p_list
        from factory.gates import count_added_executable_lines, evaluate_base_feature_ratio

        preflight_ok = False
        base_ratio_repaired = False
        g6_repaired_survivors = False
        shape_info: dict[str, Any] = {}

        while True:
            t_tok_loop, t_cost_loop = _task_usage()
            check_budget_guard(cfg, ledger, t_tok_loop, t_cost_loop)

            patch_file = task_dir / "reference.patch"
            test_file = task_dir / test_filename

            src_prefix = "src/" if (repo_root / "src").is_dir() else ""
            exec_lines = count_added_executable_lines(patch_text, src_prefix=src_prefix)
            validation_report.gates["Precheck_patch"] = {
                "passed": exec_lines > 0,
                "added_executable_lines": exec_lines,
                "src_prefix": src_prefix,
            }
            if exec_lines == 0:
                validation_report.reject_reason = "Reference patch adds no executable lines under src/"
                validation_report.first_failing_gate = "Precheck_patch"
                break

            shape_info = classify_task_shape(
                patch_text=patch_text,
                instruction_md=requirements_md,
                planned_module=plan.module,
                planned_axis=plan.behaviour_axis,
                planned_partner=plan.interaction_partner,
            )
            shape_errs: list[str] = []
            if plan.disallow_single_kwarg and shape_info["task_shape"] == "single_kwarg_validation":
                shape_errs.append("task matches disallowed 'single_kwarg_validation' shape")
            if plan.disallow_scoped_context and shape_info["scoped_context_pattern"]:
                shape_errs.append("task matches disallowed 'scoped_context' pattern (context manager / context-local state)")
            if plan.require_multi_feature and not shape_info["changes_multi_feature_or_module"]:
                shape_errs.append("task must change behaviour across >=2 existing features or src/ modules")
            validation_report.gates["Precheck_shape"] = {
                "passed": len(shape_errs) == 0,
                **shape_info,
                "violations": shape_errs,
            }
            if shape_errs:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "Precheck_shape",
                        f"Task shape constraint violated: {'; '.join(sorted(shape_errs))}. "
                        f"Modify >=2 existing features or src/ modules ({plan.module} and {plan.interaction_partner or 'another module'}) "
                        f"rather than only adding one keyword-parameter validator.",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"Task shape constraint failed: {'; '.join(shape_errs)}"
                validation_report.first_failing_gate = "Precheck_shape"
                break

            hyg_ok, hyg_err = check_test_hygiene(test_code)
            validation_report.gates["Precheck_hygiene"] = {"passed": hyg_ok, "violations": hyg_err}
            if not hyg_ok:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "Precheck_hygiene",
                        f"Remove disallowed non-hermetic patterns from feature tests: {sorted(hyg_err)}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"Test hygiene check failed: {'; '.join(hyg_err)}"
                validation_report.first_failing_gate = "Precheck_hygiene"
                break

            patch_hyg_ok, patch_hyg_err = check_patch_hygiene(patch_text)
            validation_report.gates["Precheck_patch_hygiene"] = {"passed": patch_hyg_ok, "violations": patch_hyg_err}
            if not patch_hyg_ok:
                validation_report.reject_reason = f"Reference patch hygiene check failed: {'; '.join(patch_hyg_err)}"
                validation_report.first_failing_gate = "Precheck_patch_hygiene"
                break

            iface_ok, iface_err, iface_warn = check_private_api_usage(test_code, requirements_md, patch_text)
            validation_report.gates["Precheck_interface"] = {
                "passed": iface_ok,
                "violations": iface_err,
                "warnings": iface_warn,
            }
            if not iface_ok:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "Precheck_interface",
                        "Feature tests must exercise only the public interface declared in instruction.md. "
                        f"Rewrite the tests without these private names: {'; '.join(iface_err)}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"Private interface check failed: {'; '.join(iface_err)}"
                validation_report.first_failing_gate = "Precheck_interface"
                break

            ctx = GateContext(
                repo_path=repo_root,
                base_commit=cfg.repo.base_ref,
                patch_path=patch_file,
                feature_test_paths=[test_file],
                regression_test_paths=[],
                test_cmd=cfg.repo.test_cmd,
                result_format=cfg.repo.result_format,
                timeout_s=cfg.repo.timeout_s,
                determinism_runs=cfg.gates.determinism_runs,
                setup_cmd=cfg.repo.setup_cmd,
                docker_image=docker_img,
            )

            # 1. G1: Clean Apply
            g1 = run_g1(ctx)
            validation_report.gates["G1"] = g1.model_dump()
            if not g1.passed:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "G1 (Clean Apply)",
                        f"Patch apply/syntax error: {g1.evidence}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"G1 failed after {repairs} repairs: {g1.evidence}"
                validation_report.first_failing_gate = "G1"
                break

            # 1b. Early Native Base Ratio Check
            base_chk = evaluate_base_feature_ratio(
                ctx,
                min_fail_ratio=cfg.gates.base_fail_ratio_min,
                min_fail_count=cfg.gates.fail_to_pass_min_count,
            )
            validation_report.gates["Precheck_base_ratio"] = {
                k: v for k, v in base_chk.items() if k != "raw_output"
            }
            b_ratio = float(base_chk["fail_ratio"])
            b_failed = int(base_chk["n_failed"])
            b_total = int(base_chk["total"])
            b_passed_ids: list[str] = list(base_chk["passed_ids"])
            bad_types = [t for t in base_chk.get("failure_types", []) if t in ("import_error", "syntax_error")]

            if bad_types and len(base_chk["failed_ids"]) == 0:
                if allow_repairs and repairs < max_repairs:
                    from factory.llm import normalize_prompt_for_cache
                    repairs += 1
                    clean_raw = normalize_prompt_for_cache(str(base_chk.get('raw_output', '')))[-2000:]
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "Precheck_base_ratio (Collection/Import Error)",
                        f"Feature tests raised import/syntax errors on base:\n{clean_raw}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = "Feature tests errored on base with import/syntax errors"
                validation_report.first_failing_gate = "Precheck_base_ratio"
                break

            if b_ratio < cfg.gates.base_fail_ratio_repair_min:
                validation_report.reject_reason = (
                    f"feature likely exists or tests do not exercise it "
                    f"(base_fail_ratio={b_ratio:.2f} < {cfg.gates.base_fail_ratio_repair_min:.2f}, "
                    f"{b_failed}/{b_total} failed)"
                )
                validation_report.first_failing_gate = "Precheck_base_ratio"
                break

            if b_ratio < cfg.gates.base_fail_ratio_min or b_failed < cfg.gates.fail_to_pass_min_count:
                if allow_repairs and not base_ratio_repaired and repairs < max_repairs:
                    repairs += 1
                    base_ratio_repaired = True
                    patch_text, test_code = repair_task(
                        plan,
                        requirements_md,
                        "Precheck_base_ratio (Low Base Failure Share)",
                        (
                            f"Only {b_failed}/{b_total} tests failed on base (ratio={b_ratio:.2f}, "
                            f"required >= {cfg.gates.base_fail_ratio_min:.2f} and >= {cfg.gates.fail_to_pass_min_count} failing tests). "
                            f"Tests that already PASS on unmodified base: {sorted(b_passed_ids)}. "
                            f"Make those tests directly test new behaviour so they fail on base, or remove regression-only tests from the feature suite."
                        ),
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = (
                    f"Insufficient base failure coverage: ratio={b_ratio:.2f} "
                    f"(min {cfg.gates.base_fail_ratio_min:.2f}), failed={b_failed} "
                    f"(min {cfg.gates.fail_to_pass_min_count})"
                )
                validation_report.first_failing_gate = "Precheck_base_ratio"
                break

            # 2. G5: Traceability & Interface Completeness
            g5 = run_g5_traceability(requirements_md, criteria, interface_symbols, test_code, patch_text)
            validation_report.gates["G5"] = g5.model_dump()
            if not g5.passed:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "G5 (Traceability)",
                        f"Uncovered ACs: {sorted(g5.uncovered_criteria)}; Orphan tests: {sorted(g5.orphan_tests)}; Missing symbols: {sorted(g5.undeclared_symbols)}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"G5 failed after {repairs} repairs: uncovered={g5.uncovered_criteria}"
                validation_report.first_failing_gate = "G5"
                break

            # 3. G2: Native Fail-to-Pass pre-check
            g2 = run_g2(
                ctx,
                min_fail_ratio=cfg.gates.base_fail_ratio_min,
                min_fail_count=cfg.gates.fail_to_pass_min_count,
            )
            validation_report.gates["G2"] = g2.model_dump()
            if not g2.passed:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "G2 (Fail-to-Pass)",
                        f"{g2.evidence} | base_failed={sorted(g2.base_failed)} | patched_passed={sorted(g2.patched_passed)} | failure_types={sorted(g2.failure_types)}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"G2 failed after {repairs} repairs: {g2.evidence}"
                validation_report.first_failing_gate = "G2"
                break

            base_failed_set = set(g2.base_failed)
            raw_f2p = [nid for nid in g2.patched_passed if nid in base_failed_set]
            f2p_list = []
            for nid in raw_f2p:
                tail = nid.split("::", 1)[-1] if "::" in nid else nid
                f2p_list.append(f"tests/feature/{test_filename}::{tail}")

            if len(f2p_list) < cfg.gates.fail_to_pass_min_count:
                validation_report.reject_reason = (
                    f"Only {len(f2p_list)} fail_to_pass tests (minimum {cfg.gates.fail_to_pass_min_count})"
                )
                validation_report.first_failing_gate = "G2"
                break

            # 4. G3: No Regressions pre-check
            g3 = run_g3(ctx, baseline)
            validation_report.gates["G3"] = g3.model_dump()
            if not g3.passed:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "G3 (No Regressions)",
                        f"Baseline regressions detected: {g3.evidence}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                validation_report.reject_reason = f"G3 failed after {repairs} repairs: {g3.evidence}"
                validation_report.first_failing_gate = "G3"
                break

            # 5. G4: Determinism (3 runs)
            g4 = run_g4(ctx, runs=cfg.gates.determinism_runs)
            validation_report.gates["G4"] = g4.model_dump()
            if not g4.passed:
                validation_report.reject_reason = f"G4 failed: flaky tests {g4.flaky_tests}"
                validation_report.first_failing_gate = "G4"
                break

            # 6. G6: Scoped Container Mutation (added src/ lines only)
            g6 = run_g6_mutation(
                repo_path=repo_root,
                base_commit=cfg.repo.base_ref,
                patch_path=patch_file,
                feature_test_path=test_file,
                docker_image=docker_img,
                kill_threshold=cfg.gates.mutation_kill_threshold,
            )
            validation_report.gates["G6"] = g6.model_dump()
            needs_g6_repair = (not g6.passed) or (len(g6.survivors) > 0 and not g6_repaired_survivors)
            if needs_g6_repair:
                if allow_repairs and repairs < max_repairs:
                    repairs += 1
                    g6_repaired_survivors = True
                    patch_text, test_code = repair_task(
                        plan, requirements_md, "G6 (Mutation Survivors)",
                        f"Kill rate={g6.kill_rate:.1%} (threshold={cfg.gates.mutation_kill_threshold:.0%}). Surviving mutants to kill with stronger tests: {sorted(g6.survivors)[:6]}",
                        patch_text, test_code, test_filename, module_code, cfg, ledger, task_dir, repairs,
                    )
                    continue
                if not g6.passed:
                    validation_report.reject_reason = f"G6 kill rate {g6.kill_rate:.1%} < {cfg.gates.mutation_kill_threshold:.0%}"
                    validation_report.first_failing_gate = "G6"
                    break

            preflight_ok = True
            break

        validation_report.repairs = repairs
        validation_report.actual_module = str(shape_info.get("actual_module") or plan.module)
        validation_report.actual_axis = str(shape_info.get("actual_axis") or plan.behaviour_axis)
        validation_report.actual_partner = shape_info.get("actual_partner")
        validation_report.actual_files_changed = list(shape_info.get("actual_files_changed") or [])
        validation_report.task_shape = str(shape_info.get("task_shape") or "")
        validation_report.changes_multi_feature_or_module = bool(shape_info.get("changes_multi_feature_or_module", False))
        validation_report.scoped_context_pattern = bool(shape_info.get("scoped_context_pattern", False))

        if not preflight_ok:
            return False, None, None, shape_info

        # Phase B: Package in clean Harbor 0.25.x format + Official nop/oracle Harbor runs
        metadata = TaskMetadata(
            task_id=plan.plan_id,
            title=plan.title,
            module=validation_report.actual_module,
            behaviour_axis=validation_report.actual_axis,
            interaction_partner=validation_report.actual_partner,
            behaviour_signature=plan.description[:140],
            acceptance_criteria=criteria,
            interface=interface_symbols,
            base_commit=cfg.repo.base_ref,
            base_tag="8.5.1",
            actual_files_changed=validation_report.actual_files_changed,
            task_shape=validation_report.task_shape,
            changes_multi_feature_or_module=validation_report.changes_multi_feature_or_module,
            scoped_context_pattern=validation_report.scoped_context_pattern,
        )

        pkg_path = package_task(
            task_id=plan.plan_id,
            output_dir=target_packages_dir,
            requirements_md=requirements_md,
            patch_path=task_dir / "reference.patch",
            feature_test_paths=[task_dir / test_filename],
            metadata=metadata,
            validation_report=validation_report,
            test_cmd=cfg.repo.test_cmd,
            timeout_sec=float(max(cfg.repo.timeout_s, 300)),
            repository_url="https://github.com/pallets/click",
            license_name="BSD-3-Clause",
            fail_to_pass=f2p_list,
            pass_to_pass=p2p_list,
            evidence_dir=ev_root,
            run_id=run_id,
        )

        harbor_res = _run_official_harbor_check(pkg_path, run_dir, plan.plan_id, cfg.repo.timeout_s)
        validation_report.gates["Harbor_official"] = harbor_res
        if not harbor_res["passed"]:
            validation_report.reject_reason = f"Official Harbor check failed: {harbor_res['reason']}"
            validation_report.first_failing_gate = "Harbor_official"
            guard_package_deletion(pkg_path, run_id, evidence_dir=ev_root)
            shutil.rmtree(pkg_path, ignore_errors=True)
            return False, None, None, shape_info

        # Phase C: N1 Upstream-Novelty Check
        n1 = run_n1_upstream_novelty(
            repo_path=repo_root,
            patch_text=patch_text,
            feature_test_path=task_dir / test_filename,
            timeout_s=cfg.repo.timeout_s,
            docker_image=docker_img,
        )
        validation_report.gates["N1_upstream_novelty"] = n1.model_dump()
        if not n1.passed:
            validation_report.reject_reason = f"N1 upstream-novelty failed: {n1.evidence}"
            validation_report.first_failing_gate = "N1_upstream_novelty"
            guard_package_deletion(pkg_path, run_id, evidence_dir=ev_root)
            shutil.rmtree(pkg_path, ignore_errors=True)
            return False, None, None, shape_info

        return True, pkg_path, metadata, shape_info

    gates_ok, pkg_path, metadata, shape_info = _run_full_gates_to_n1(allow_repairs=True)
    if not gates_ok or pkg_path is None or metadata is None:
        t_tok, t_cost = _task_usage()
        validation_report.run = {
            "run_id": run_id,
            "task_tokens": t_tok,
            "task_estimated_cost_usd": round(t_cost, 6),
            "wall_time_s": round(time.monotonic() - t_task_start, 2),
        }
        _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
        return False, None, validation_report

    # Phase D: G7 Independent Solver + Inconclusive Guard / Fairness Audit
    t_tok, t_cost = _task_usage()
    check_budget_guard(cfg, ledger, t_tok, t_cost)
    g7 = run_g7_solver(
        repo_path=repo_root,
        base_commit=cfg.repo.base_ref,
        instruction_md=requirements_md,
        target_module=validation_report.actual_module or plan.module,
        feature_test_path=task_dir / test_filename,
        fail_to_pass=f2p_list,
        pass_to_pass=p2p_list,
        cfg=cfg,
        ledger=ledger,
        docker_image=docker_img,
    )
    inc, inc_reason = classify_g7_inconclusive(g7)
    if inc:
        g7.inconclusive = True
        validation_report.gates["G7_solver_initial"] = g7.model_dump()
        console.print(
            f"  [yellow]G7 inconclusive ({inc_reason}); skipping fairness audit and retrying solver once...[/yellow]"
        )
        t_tok, t_cost = _task_usage()
        check_budget_guard(cfg, ledger, t_tok, t_cost)
        g7 = run_g7_solver(
            repo_path=repo_root,
            base_commit=cfg.repo.base_ref,
            instruction_md=requirements_md,
            target_module=validation_report.actual_module or plan.module,
            feature_test_path=task_dir / test_filename,
            fail_to_pass=f2p_list,
            pass_to_pass=p2p_list,
            cfg=cfg,
            ledger=ledger,
            docker_image=docker_img,
        )
        inc, inc_reason = classify_g7_inconclusive(g7)
        if inc:
            g7.inconclusive = True
    validation_report.gates["G7_solver"] = g7.model_dump()

    if not g7.passed and inc:
        label = f"solver inconclusive ({inc_reason})"
        validation_report.difficulty_label = label
        metadata.difficulty_label = label
        validation_report.gates["G7_audit"] = {
            "ran": False,
            "verdict": "inconclusive",
            "rationale": inc_reason,
            "quotes_verified": False,
            "amended_instruction_applied": False,
            "amended_test_applied": False,
        }
        policy = getattr(cfg.gates, "solver_inconclusive_action", "reject")
        if policy == "inconclusive":
            update_task_toml_difficulty_label(pkg_path, label)
            console.print(
                f"  [yellow bold]G7 Solver Inconclusive:[/yellow bold] fairness audit skipped; "
                f"marked '{label}' per solver_inconclusive_action='inconclusive'"
            )
        else:
            validation_report.reject_reason = f"G7 solver inconclusive after retry ({inc_reason})"
            validation_report.first_failing_gate = "G7_solver"
            guard_package_deletion(pkg_path, run_id, evidence_dir=ev_root)
            shutil.rmtree(pkg_path, ignore_errors=True)
            t_tok, t_cost = _task_usage()
            validation_report.run = {
                "run_id": run_id,
                "task_tokens": t_tok,
                "task_estimated_cost_usd": round(t_cost, 6),
                "wall_time_s": round(time.monotonic() - t_task_start, 2),
            }
            _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
            return False, None, validation_report
    elif not g7.passed:
        t_tok, t_cost = _task_usage()
        check_budget_guard(cfg, ledger, t_tok, t_cost)
        g7_ev = g7.evidence or {}
        outcomes = (g7_ev.get("grading") or {}).get("feature_outcomes") or {}
        failing_nodes = [nid for nid, out in outcomes.items() if out != "passed"]
        audit = run_g7_fairness_audit(
            instruction_md=requirements_md,
            feature_test_code=test_code,
            failing_outcomes=failing_nodes,
            failure_output=str(g7_ev.get("failure_output") or ""),
            solver_patch=str(g7_ev.get("last_patch") or ""),
            cfg=cfg,
            ledger=ledger,
        )
        verdict = audit.get("verdict", "")

        if verdict == "instruction_gap" and audit.get("amended_instruction_md"):
            console.print("  [cyan]Applying fairness audit instruction.md amendment & re-running ALL gates + G7 once...[/cyan]")
            requirements_md = str(audit["amended_instruction_md"])
            (task_dir / "requirements.md").write_text(requirements_md, encoding="utf-8", newline="\n")
            _, criteria, interface_symbols = _parse_requirements_response(requirements_md, plan)
            with open(task_dir / "requirements_meta.json", "w", encoding="utf-8", newline="\n") as f:
                json.dump({"criteria": [c.model_dump() for c in criteria], "symbols": interface_symbols}, f, indent=2)
            audit["amended_instruction_applied"] = True
            validation_report.gates["G7_audit"] = audit

            re_ok, pkg_path, metadata, shape_info = _run_full_gates_to_n1(allow_repairs=False)
            if not re_ok or pkg_path is None or metadata is None:
                t_tok, t_cost = _task_usage()
                validation_report.run = {
                    "run_id": run_id,
                    "task_tokens": t_tok,
                    "task_estimated_cost_usd": round(t_cost, 6),
                    "wall_time_s": round(time.monotonic() - t_task_start, 2),
                }
                _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
                return False, None, validation_report

            t_tok, t_cost = _task_usage()
            check_budget_guard(cfg, ledger, t_tok, t_cost)
            g7_rerun = run_g7_solver(
                repo_path=repo_root,
                base_commit=cfg.repo.base_ref,
                instruction_md=requirements_md,
                target_module=validation_report.actual_module or plan.module,
                feature_test_path=task_dir / test_filename,
                fail_to_pass=f2p_list,
                pass_to_pass=p2p_list,
                cfg=cfg,
                ledger=ledger,
                docker_image=docker_img,
            )
            validation_report.gates["G7_solver_post_audit"] = g7_rerun.model_dump()
            validation_report.gates["G7_solver"] = g7_rerun.model_dump()
            audit["post_audit_solver_reward"] = float((g7_rerun.evidence or {}).get("grading", {}).get("reward", 0.0))
            validation_report.gates["G7_audit"] = audit
            if not g7_rerun.passed:
                validation_report.reject_reason = (
                    f"G7 fairness audit ({verdict}) rerun failed to reach reward=1.0 "
                    f"(got {audit['post_audit_solver_reward']})"
                )
                validation_report.first_failing_gate = "G7_audit"
                guard_package_deletion(pkg_path, run_id, evidence_dir=ev_root)
                shutil.rmtree(pkg_path, ignore_errors=True)
                t_tok, t_cost = _task_usage()
                validation_report.run = {
                    "run_id": run_id,
                    "task_tokens": t_tok,
                    "task_estimated_cost_usd": round(t_cost, 6),
                    "wall_time_s": round(time.monotonic() - t_task_start, 2),
                }
                _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
                return False, None, validation_report

        elif verdict == "overspecified_test" and audit.get("amended_test_code"):
            console.print("  [cyan]Applying fairness audit test relaxation & re-running ALL gates + G7 once...[/cyan]")
            test_code = str(audit["amended_test_code"])
            (task_dir / test_filename).write_text(test_code, encoding="utf-8", newline="\n")
            audit["amended_test_applied"] = True
            validation_report.gates["G7_audit"] = audit

            re_ok, pkg_path, metadata, shape_info = _run_full_gates_to_n1(allow_repairs=False)
            if not re_ok or pkg_path is None or metadata is None:
                t_tok, t_cost = _task_usage()
                validation_report.run = {
                    "run_id": run_id,
                    "task_tokens": t_tok,
                    "task_estimated_cost_usd": round(t_cost, 6),
                    "wall_time_s": round(time.monotonic() - t_task_start, 2),
                }
                _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
                return False, None, validation_report

            t_tok, t_cost = _task_usage()
            check_budget_guard(cfg, ledger, t_tok, t_cost)
            g7_rerun = run_g7_solver(
                repo_path=repo_root,
                base_commit=cfg.repo.base_ref,
                instruction_md=requirements_md,
                target_module=validation_report.actual_module or plan.module,
                feature_test_path=task_dir / test_filename,
                fail_to_pass=f2p_list,
                pass_to_pass=p2p_list,
                cfg=cfg,
                ledger=ledger,
                docker_image=docker_img,
            )
            validation_report.gates["G7_solver_post_audit"] = g7_rerun.model_dump()
            validation_report.gates["G7_solver"] = g7_rerun.model_dump()
            audit["post_audit_solver_reward"] = float((g7_rerun.evidence or {}).get("grading", {}).get("reward", 0.0))
            validation_report.gates["G7_audit"] = audit
            if not g7_rerun.passed:
                validation_report.reject_reason = (
                    f"G7 fairness audit ({verdict}) rerun failed to reach reward=1.0 "
                    f"(got {audit['post_audit_solver_reward']})"
                )
                validation_report.first_failing_gate = "G7_audit"
                guard_package_deletion(pkg_path, run_id, evidence_dir=ev_root)
                shutil.rmtree(pkg_path, ignore_errors=True)
                t_tok, t_cost = _task_usage()
                validation_report.run = {
                    "run_id": run_id,
                    "task_tokens": t_tok,
                    "task_estimated_cost_usd": round(t_cost, 6),
                    "wall_time_s": round(time.monotonic() - t_task_start, 2),
                }
                _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
                return False, None, validation_report

        elif verdict == "solver_error" and audit.get("quotes_verified"):
            rewards = [
                float(a.get("reward", 0.0))
                for a in (g7_ev.get("attempts_log") or [])
                if isinstance(a, dict)
            ] + [float((g7_ev.get("grading") or {}).get("reward", 0.0))]
            best_r = max(rewards)
            validation_report.difficulty_label = f"hard: solver {best_r:.2f}"
            metadata.difficulty_label = validation_report.difficulty_label
            update_task_toml_difficulty_label(pkg_path, validation_report.difficulty_label)
            validation_report.gates["G7_audit"] = audit
            console.print(
                f"  [yellow bold]Fairness Audit:[/yellow bold] solver_error verified with verbatim instruction quotes -> "
                f"accepting labeled '{validation_report.difficulty_label}'"
            )
        else:
            validation_report.gates["G7_audit"] = audit
            validation_report.reject_reason = (
                f"G7 solver failed and fairness audit could not accept "
                f"(verdict={verdict}, quotes_verified={audit.get('quotes_verified')})"
            )
            validation_report.first_failing_gate = "G7_audit"
            guard_package_deletion(pkg_path, run_id, evidence_dir=ev_root)
            shutil.rmtree(pkg_path, ignore_errors=True)
            t_tok, t_cost = _task_usage()
            validation_report.run = {
                "run_id": run_id,
                "task_tokens": t_tok,
                "task_estimated_cost_usd": round(t_cost, 6),
                "wall_time_s": round(time.monotonic() - t_task_start, 2),
            }
            _persist_rejection(task_dir, plan, validation_report, cfg, evidence_dir=ev_root)
            return False, None, validation_report

    # Accepted! Update evidence files outside package
    validation_report.accepted = True
    t_tok, t_cost = _task_usage()
    wall_task = round(time.monotonic() - t_task_start, 2)
    validation_report.run = {
        "run_id": run_id,
        "task_tokens": t_tok,
        "task_estimated_cost_usd": round(t_cost, 6),
        "wall_time_s": wall_task,
    }

    report_path.write_text(validation_report.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    ev_dir = ev_root / plan.plan_id
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / "validation_report.json").write_text(
        validation_report.model_dump_json(indent=2), encoding="utf-8", newline="\n"
    )
    (ev_dir / "task_metadata.json").write_text(
        metadata.model_dump_json(indent=2), encoding="utf-8", newline="\n"
    )

    label_suffix = f" [{validation_report.difficulty_label}]" if validation_report.difficulty_label else ""
    console.print(
        f"  [green bold]✓ Task {plan.plan_id} ACCEPTED{label_suffix}[/green bold] "
        f"(shape={validation_report.task_shape}, files={len(validation_report.actual_files_changed)}, est. ${t_cost:.4f}, {wall_task:.1f}s)"
    )
    return True, pkg_path, validation_report


def _persist_rejection(
    task_dir: Path,
    plan: TaskPlan,
    report: ValidationReport,
    cfg: FactoryConfig,
    evidence_dir: str | Path = "evidence",
) -> None:
    report.accepted = False
    (task_dir / "validation_report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    rej_payload = json.dumps(
        {
            "task_id": plan.plan_id,
            "title": plan.title,
            "module": plan.module,
            "behaviour_axis": plan.behaviour_axis,
            "reason": report.reject_reason,
            "first_failing_gate": report.first_failing_gate,
            "repairs": report.repairs,
            "gates": report.gates,
        },
        indent=2,
    )
    (task_dir / "rejected.json").write_text(rej_payload, encoding="utf-8", newline="\n")
    ev_dir = Path(evidence_dir) / "rejected" / plan.plan_id
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / "rejected.json").write_text(rej_payload, encoding="utf-8", newline="\n")
    (ev_dir / "validation_report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    for fname in ("requirements.md", "reference.patch"):
        src = task_dir / fname
        if src.exists():
            (ev_dir / fname).write_text(src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    console.print(f"  [red]✗ Task {plan.plan_id} REJECTED at {report.first_failing_gate}:[/red] {escape(str(report.reject_reason))}")
