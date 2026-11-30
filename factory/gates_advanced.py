"""Advanced validation gates: G5 (Traceability), G6 (Container Mutation), N1 (Upstream Novelty), G7 (Independent Solver)."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from rich.console import Console

from factory.config import FactoryConfig
from factory.llm import UsageLedger, call_llm
from factory.repo import apply_patch, create_worktree, remove_worktree, run_cmd
from factory.schemas import AcceptanceCriterion, G5Result, G6Result, G7Result, GateResult

console = Console()


# ---------------------------------------------------------------------------
# G5 — Traceability & Interface Completeness
# ---------------------------------------------------------------------------

def check_instruction_completeness(
    instruction_md: str,
    test_code: str,
    declared_symbols: list[str],
    patch_text: str,
) -> tuple[bool, list[str]]:
    """Audit instruction.md completeness (no leaks, regression rule stated, asserted symbols/matches present)."""
    issues: list[str] = []

    # 1. No patch/solution leakage
    for marker in ("<<<<<<< SEARCH", ">>>>>>> REPLACE", "diff --git"):
        if marker in instruction_md:
            issues.append(f"instruction.md leaks patch marker '{marker}'")

    # 2. Must state existing test suite keeps passing
    if not re.search(r"existing.*(?:test|suite)|no regression|zero regression", instruction_md, re.I):
        issues.append("instruction.md does not state existing test suite must keep passing")

    # 3. Every newly added public class/def under src/ must be mentioned in instruction.md
    for line in patch_text.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        m_pub = re.match(r"^\+(?:class|def)\s+([A-Za-z][A-Za-z0-9_]*)\b", line)
        if m_pub:
            name = m_pub.group(1)
            if not name.startswith("_") and name not in instruction_md:
                issues.append(f"New public symbol '{name}' missing from instruction.md")

    # 4. Exact strings asserted via pytest.raises(..., match="...") should appear in instruction.md
    for m_str in re.finditer(r"""pytest\.raises\([^)]*match\s*=\s*r?["']([^"']+)["']""", test_code):
        phrase = re.sub(r"\\([()\[\].+*?])", r"\1", m_str.group(1)).strip("^$ ")
        if len(phrase) >= 6 and not any(ch in phrase for ch in (".*", "[\\", "(?")):
            if phrase.lower() not in instruction_md.lower():
                issues.append(f"Asserted error match {phrase!r} missing from instruction.md")

    return (len(issues) == 0), issues


def run_g5_traceability(
    requirements_md: str,
    criteria: list[AcceptanceCriterion],
    declared_symbols: list[str],
    test_code: str,
    patch_text: str,
) -> G5Result:
    """G5: Verify every AC has tagged tests, no orphan tests, declared symbols match, and instruction.md is complete."""
    console.print("\n[bold]G5[/bold] traceability & interface contract")

    # 1. Extract AC tags referenced in test_code (e.g., # AC1, # AC1 & AC2, mark.ac("AC1"))
    found_test_defs = re.findall(r"^def (test_[A-Za-z0-9_]+)", test_code, re.MULTILINE)
    ac_ids = [c.id for c in criteria]
    covered_acs: set[str] = set()

    # Check comments/lines above or inside each test
    lines = test_code.splitlines()
    orphan_tests: list[str] = []
    for i, line in enumerate(lines):
        m = re.match(r"^def (test_[A-Za-z0-9_]+)", line)
        if not m:
            continue
        test_name = m.group(1)
        window_start = max(0, i - 5)
        window_end = min(len(lines), i + 12)
        window_text = "\n".join(lines[window_start:window_end])
        tags_here = [ac for ac in ac_ids if re.search(rf"\b{re.escape(ac)}\b", window_text)]
        if not tags_here:
            orphan_tests.append(test_name)
        covered_acs.update(tags_here)

    uncovered = [ac for ac in ac_ids if ac not in covered_acs]

    # 2. Check declared interface symbols appear in requirements_md and added patch lines or test_code
    added_lines = "\n".join(
        l[1:] for l in patch_text.splitlines() if l.startswith("+") and not l.startswith("+++")
    )
    missing_symbols: list[str] = []
    for sym in declared_symbols:
        base_sym = sym.split("(")[0].split(".")[-1].strip()
        if not base_sym:
            continue
        if base_sym not in requirements_md:
            missing_symbols.append(f"{sym} (missing from instruction.md)")
        elif base_sym not in added_lines and base_sym not in test_code:
            missing_symbols.append(f"{sym} (unused in patch and tests)")

    comp_ok, comp_issues = check_instruction_completeness(
        requirements_md, test_code, declared_symbols, patch_text
    )
    missing_symbols.extend(comp_issues)

    passed = (not uncovered) and (not missing_symbols) and comp_ok and (len(found_test_defs) > 0)
    if passed:
        console.print(f"  [green]✓ G5 passed[/green] ({len(ac_ids)}/{len(ac_ids)} ACs covered, {len(found_test_defs)} tests)")
    else:
        console.print(f"  [red]✗ G5 failed[/red]: uncovered={uncovered}, missing_symbols={missing_symbols}")

    return G5Result(
        passed=passed,
        uncovered_criteria=uncovered,
        orphan_tests=orphan_tests,
        undeclared_symbols=missing_symbols,
        evidence={
            "total_acs": len(ac_ids),
            "covered_acs": sorted(covered_acs),
            "test_count": len(found_test_defs),
            "orphan_tests": orphan_tests,
            "missing_symbols": missing_symbols,
        },
    )


# ---------------------------------------------------------------------------
# G6 — Scoped Mutation Check (Added lines under src/ only, run inside container)
# ---------------------------------------------------------------------------

def _generate_line_mutants(wt: Path, patch_text: str, max_mutants: int = 12) -> list[dict[str, Any]]:
    """Generate targeted single-line mutants ONLY on lines added by reference.patch under src/."""
    # Parse added (file, line_no_approx, line_content) from unified diff
    mutants: list[dict[str, Any]] = []
    current_file: str | None = None
    new_line_no = 0

    candidates: list[tuple[str, int, str]] = []
    for raw in patch_text.splitlines():
        if raw.startswith("+++ b/"):
            current_file = raw[6:].strip()
        elif raw.startswith("@@ "):
            m = re.search(r"\+(\d+)", raw)
            if m:
                new_line_no = int(m.group(1)) - 1
        elif raw.startswith("+") and not raw.startswith("+++"):
            new_line_no += 1
            if current_file and current_file.startswith("src/") and current_file.endswith(".py"):
                candidates.append((current_file, new_line_no, raw[1:]))
        elif not raw.startswith("-"):
            new_line_no += 1

    # Mutation rules on executable Python statements (skip blanks, comments, imports, docstrings, defs)
    operators: list[tuple[str, str, str]] = [
        ("eq_to_neq", " == ", " != "),
        ("neq_to_eq", " != ", " == "),
        ("lt_to_ge", " < ", " >= "),
        ("gt_to_le", " > ", " <= "),
        ("is_none_flip", " is None", " is not None"),
        ("is_not_none_flip", " is not None", " is None"),
        ("return_true_flip", "return True", "return False"),
        ("return_false_flip", "return False", "return True"),
        ("return_val_none", r"^(\s*)return (?!None\b|True\b|False\b)(.+)$", r"\1return None"),
        ("not_in_flip", " not in ", " in "),
        ("raise_remove", r"^(\s*)raise .+$", r"\1pass"),
        ("self_fail_remove", r"^(\s*)self\.fail\(", r"\1# mutated fail("),
    ]

    for rel_path, _, line_code in candidates:
        stripped = line_code.strip()
        if (
            not stripped
            or stripped.startswith("#")
            or stripped.startswith('"""')
            or stripped.startswith("'''")
            or stripped.startswith("import ")
            or stripped.startswith("from ")
            or stripped.startswith("class ")
            or stripped.startswith("def ")
        ):
            continue

        target_file = wt / rel_path
        if not target_file.exists():
            continue
        file_lines = target_file.read_text(encoding="utf-8").splitlines()
        # Find exact matching line index in patched file
        matching_indices = [idx for idx, fl in enumerate(file_lines) if fl == line_code]
        if not matching_indices:
            continue
        line_idx = matching_indices[0]

        for op_name, pat, repl in operators:
            if op_name in ("return_val_none", "raise_remove", "self_fail_remove"):
                mutated_line, n_subs = re.subn(pat, repl, line_code)
                if n_subs == 0:
                    continue
            else:
                if pat not in line_code:
                    continue
                mutated_line = line_code.replace(pat, repl, 1)

            mutants.append({
                "id": f"M{len(mutants)+1:02d}_{op_name}",
                "file": rel_path,
                "line_idx": line_idx,
                "original": line_code.strip(),
                "mutated": mutated_line.strip(),
                "mutated_full_line": mutated_line,
            })
            break  # one clean mutant per added executable line

        if len(mutants) >= max_mutants:
            break

    return mutants


def _to_wsl_path(win_path: Path) -> str:
    p = win_path.resolve().as_posix()
    if len(p) >= 2 and p[1] == ":":
        return f"/mnt/{p[0].lower()}{p[2:]}"
    return p


def run_g6_mutation(
    repo_path: Path,
    base_commit: str,
    patch_path: Path,
    feature_test_path: Path,
    docker_image: str = "tessera-click-hardened:cf19179",
    kill_threshold: float = 0.70,
    max_mutants: int = 12,
) -> G6Result:
    """G6: Generate mutants on patch-added lines under src/ and run feature tests per mutant inside Docker."""
    console.print("\n[bold]G6[/bold] scoped mutation check (inside container)")

    parent = Path(tempfile.mkdtemp(prefix="tessera_g6_"))
    wt: Path | None = None
    try:
        wt = create_worktree(repo_path, base_commit, "g6_wt", parent_dir=parent)
        ok, msg = apply_patch(patch_path, wt)
        if not ok:
            return G6Result(passed=False, evidence=f"Failed to apply patch for G6: {msg}")

        patch_text = patch_path.read_text(encoding="utf-8")
        mutants = _generate_line_mutants(wt, patch_text, max_mutants=max_mutants)
        if not mutants:
            return G6Result(
                passed=False,
                mutants=0,
                killed=0,
                kill_rate=0.0,
                evidence="No executable lines added under src/ to mutate",
            )

        # Copy feature test into temp dir mounted at /tests in container
        test_stage = parent / "tests_stage"
        test_stage.mkdir(exist_ok=True)
        shutil.copy2(feature_test_path, test_stage / feature_test_path.name)

        # Build single batch python runner executed once inside Docker container for speed
        batch_script = test_stage / "run_mutants.py"
        mutants_meta = []
        for m in mutants:
            mutants_meta.append({
                "id": m["id"],
                "file": m["file"],
                "line_idx": m["line_idx"],
                "mutated_full_line": m["mutated_full_line"],
                "original": m["original"],
                "mutated": m["mutated"],
            })
        (test_stage / "mutants.json").write_text(json.dumps(mutants_meta), encoding="utf-8")

        batch_code = f'''import json, shutil, subprocess
from pathlib import Path

mutants = json.loads(Path("/mutants/mutants.json").read_text())
results = []
for m in mutants:
    target = Path("/app") / m["file"]
    orig_text = target.read_text()
    lines = orig_text.splitlines()
    lines[m["line_idx"]] = m["mutated_full_line"]
    target.write_text("\\n".join(lines) + "\\n")
    try:
        r = subprocess.run(
            ["pytest", "/mutants/{feature_test_path.name}", "-x", "-q", "--tb=no", "--no-header", "-p", "no:cacheprovider", "--rootdir=/mutants", "--import-mode=importlib"],
            cwd="/mutants",
            env={{"PYTHONPATH": "/app", "PATH": "/usr/local/bin:/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}},
            capture_output=True,
            text=True,
            timeout=30,
        )
        killed = (r.returncode != 0)
        results.append({{"id": m["id"], "killed": killed, "rc": r.returncode, "desc": f"{{m[\x27file\x27]}}: {{m[\x27original\x27]}} -> {{m[\x27mutated\x27]}}"}})
    finally:
        target.write_text(orig_text)

print(json.dumps(results))
'''
        batch_script.write_text(batch_code, encoding="utf-8", newline="\n")

        if sys.platform == "win32":
            wt_mnt = _to_wsl_path(wt)
            mut_mnt = _to_wsl_path(test_stage)
            cmd = [
                "wsl", "docker", "run", "--rm", "--network", "none",
                "-e", "PYTHONDONTWRITEBYTECODE=1",
                "-e", "PYTEST_ADDOPTS=-p no:cacheprovider",
                "-v", f"{wt_mnt}:/app",
                "-v", f"{mut_mnt}:/mutants",
                docker_image,
                "python", "/mutants/run_mutants.py",
            ]
        else:
            cmd = ["docker", "run", "--rm", "--network", "none"]
            if hasattr(os, "getuid") and hasattr(os, "getgid"):
                cmd.extend(["-u", f"{os.getuid()}:{os.getgid()}"])
            cmd.extend([
                "-e", "PYTHONDONTWRITEBYTECODE=1",
                "-e", "PYTEST_ADDOPTS=-p no:cacheprovider",
                "-v", f"{wt.resolve()}:/app",
                "-v", f"{test_stage.resolve()}:/mutants",
                docker_image,
                "python", "/mutants/run_mutants.py",
            ])

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            return G6Result(
                passed=False,
                mutants=len(mutants),
                evidence=f"Container mutation runner failed (rc={proc.returncode}): {proc.stderr[:400]}",
            )

        # Parse JSON from last line of stdout
        last_line = proc.stdout.strip().splitlines()[-1]
        outcomes = json.loads(last_line)
        killed_count = sum(1 for o in outcomes if o["killed"])
        survivors = [f"{o['id']} ({o['desc']})" for o in outcomes if not o["killed"]]
        operators_used = sorted({
            m["id"].split("_", 1)[1]
            for m in mutants
            if "_" in m.get("id", "")
        })
        kill_rate = killed_count / len(outcomes) if outcomes else 0.0
        passed = kill_rate >= kill_threshold

        color = "green" if passed else "red"
        mark = "✓" if passed else "✗"
        ops_str = ", ".join(operators_used) if operators_used else "none"
        console.print(
            f"  [{color}]{mark} G6 mutation: {killed_count}/{len(outcomes)} ({kill_rate:.0%}, "
            f"ops: {ops_str})[/{color}]"
        )
        if survivors:
            console.print(f"  [dim]Survivors: {survivors[:4]}[/dim]")

        return G6Result(
            passed=passed,
            mutants=len(outcomes),
            killed=killed_count,
            kill_rate=round(kill_rate, 4),
            operators=operators_used,
            survivors=survivors,
            evidence={"outcomes": outcomes, "operators": operators_used, "threshold": kill_threshold},
        )
    finally:
        if wt is not None:
            try:
                remove_worktree(repo_path, wt)
            except Exception:
                pass
        from factory.repo import _force_rmtree
        _force_rmtree(parent)


# ---------------------------------------------------------------------------
# N1 — Upstream Novelty Gate
# ---------------------------------------------------------------------------

def run_n1_upstream_novelty(
    repo_path: Path,
    patch_text: str,
    feature_test_path: Path,
    timeout_s: int = 120,
    docker_image: str = "",
) -> GateResult:
    """N1: Fetch upstream default branch, grep new symbols, and verify feature tests fail against it."""
    console.print("\n[bold]N1[/bold] upstream-novelty check")

    # 1. Fetch latest origin (skip network during offline --replay if origin ref already exists)
    replay_mode = os.environ.get("TESSERA_REPLAY", "").lower() in ("1", "true", "yes")
    rc_ref0, _, _ = run_cmd("git rev-parse --verify origin/HEAD", cwd=repo_path)
    if replay_mode and rc_ref0 == 0:
        fetched, fetch_err = False, ""
    else:
        fetch_rc, _, fetch_err = run_cmd("git fetch origin", cwd=repo_path, timeout_s=60)
        fetched = (fetch_rc == 0)

    # Resolve upstream default branch ref
    rc_ref, upstream_ref_out, _ = run_cmd("git rev-parse --verify origin/HEAD", cwd=repo_path)
    upstream_ref = "origin/HEAD" if rc_ref == 0 else "origin/main"

    # 2. Extract BRAND-NEW public symbols added by patch (exclude existing base classes/functions whose signatures were modified)
    removed_lines_text = "\n".join(
        line[1:] for line in patch_text.splitlines() if line.startswith("-") and not line.startswith("---")
    )
    candidate_symbols: list[str] = []
    for line in patch_text.splitlines():
        if not (line.startswith("+") and not line.startswith("+++")):
            continue
        code = line[1:]
        m_cls = re.match(r"^class\s+([A-Z][A-Za-z0-9_]*)", code)
        if m_cls:
            sym = m_cls.group(1)
            if not re.search(rf"\bclass\s+{re.escape(sym)}\b", removed_lines_text):
                candidate_symbols.append(sym)
        m_def = re.match(r"^def\s+([a-z][A-Za-z0-9_]*)", code)
        if m_def and not m_def.group(1).startswith("_"):
            sym = m_def.group(1)
            if not re.search(rf"\bdef\s+{re.escape(sym)}\b", removed_lines_text):
                candidate_symbols.append(sym)
        m_const = re.match(r"^([A-Z][A-Z0-9_]{2,})\b", code)
        if m_const:
            sym = m_const.group(1)
            if not re.search(rf"\b{re.escape(sym)}\b", removed_lines_text):
                candidate_symbols.append(sym)

    # Filter out any symbol that already existed in base HEAD (not newly introduced)
    new_symbols: list[str] = []
    for sym in sorted(set(candidate_symbols)):
        rc_base, _, _ = run_cmd(f'git grep -n -w "{sym}" HEAD -- src/', cwd=repo_path)
        if rc_base != 0:
            new_symbols.append(sym)

    symbol_hits: dict[str, list[str]] = {}
    inconclusive_notes: list[str] = []
    for sym in new_symbols:
        rc_g, out_g, _ = run_cmd(
            f'git grep -n -w "{sym}" {upstream_ref} -- src/ docs/ CHANGES.md',
            cwd=repo_path,
        )
        if rc_g == 0 and out_g.strip():
            hits = out_g.strip().splitlines()
            src_hits = [h for h in hits if ":src/" in h]
            if src_hits:
                symbol_hits[sym] = src_hits[:5]
            else:
                inconclusive_notes.append(f"{sym} mentioned in docs/CHANGES only: {hits[0][:100]}")

    # 3. Run feature tests WITHOUT patch on upstream default branch worktree
    parent = Path(tempfile.mkdtemp(prefix="tessera_n1_"))
    wt: Path | None = None
    upstream_tests_passed = False
    try:
        wt = create_worktree(repo_path, upstream_ref, "n1_wt", parent_dir=parent)
        if docker_image:
            from factory.gates import _run_docker_pytest
            rc_t, out_t, err_t = _run_docker_pytest(
                wt,
                docker_image,
                f"pytest /tests_n1/{feature_test_path.name} -v --tb=short --no-header --rootdir=/tests_n1 --import-mode=importlib",
                timeout_s,
                extra_mounts=[(feature_test_path.resolve().parent, "/tests_n1")],
            )
        else:
            cmd = (
                f'python -m pytest "{feature_test_path.resolve()}" -v --tb=short --no-header '
                f'--rootdir={wt} --import-mode=importlib'
            )
            rc_t, out_t, err_t = run_cmd(cmd, cwd=wt, timeout_s=timeout_s, env={"PYTHONPATH": str(wt)})
        upstream_tests_passed = (rc_t == 0)
    finally:
        if wt is not None:
            try:
                remove_worktree(repo_path, wt)
            except Exception:
                pass
        from factory.repo import _force_rmtree
        _force_rmtree(parent)

    passed = (not symbol_hits) and (not upstream_tests_passed)
    if passed:
        console.print(f"  [green]✓ N1 passed[/green] (fetched={fetched}, {len(new_symbols)} new symbols absent from upstream, feature tests FAIL on {upstream_ref})")
    else:
        console.print(f"  [red]✗ N1 failed[/red] (symbol_hits={list(symbol_hits)}, upstream_tests_passed={upstream_tests_passed})")

    return GateResult(
        passed=passed,
        evidence={
            "fetched_origin": fetched,
            "fetch_error": fetch_err.strip() if not fetched else "",
            "upstream_ref": upstream_ref,
            "checked_symbols": new_symbols,
            "src_symbol_hits": symbol_hits,
            "inconclusive_notes": inconclusive_notes,
            "feature_tests_passed_on_upstream": upstream_tests_passed,
        },
    )


# ---------------------------------------------------------------------------
# G7 — Independent Solver Gate (Provider-agnostic, sees ONLY instruction.md + base repo)
# ---------------------------------------------------------------------------

SOLVER_SYSTEM_PROMPT = """You are an independent software engineer solving a feature development task on an existing open-source repository.
You are given ONLY the task specification (instruction.md) and the base source files of the repository.
Implement the specification faithfully so that all acceptance criteria and existing tests pass.
Rules:
- Respect the repository's existing conventions, types, and import constraints (never add eager top-level stdlib imports if tests guard startup import footprint).
- Output exact SEARCH/REPLACE edit blocks ONLY on files under `src/` using this exact format (copy SEARCH text verbatim from the base source):

REASONING: Brief summary of implementation

FILE: src/path/to/file.py
<<<<<<< SEARCH
exact existing source lines copied verbatim
=======
new replacement source lines
>>>>>>> REPLACE
"""


def _read_untruncated_context(
    wt: Path,
    target_module: str,
    instruction_md: str = "",
    max_chars: int = 55000,
) -> str:
    """Provide clean verbatim source context (no line numbers) for accurate search-replace edits.

    Includes target_module, __init__.py, plus any additional src/ modules referenced in instruction.md.
    """
    selected: set[str] = {target_module}
    src_root = wt / "src"
    if src_root.is_dir():
        inits = sorted(p.relative_to(wt).as_posix() for p in src_root.rglob("__init__.py"))
        selected.update(inits[:2])
        if instruction_md:
            inst_lower = instruction_md.lower()
            for pyf in sorted(src_root.rglob("*.py")):
                rel = pyf.relative_to(wt).as_posix()
                stem = pyf.stem.lower()
                if stem == "__init__":
                    continue
                if rel.lower() in inst_lower or (len(stem) >= 4 and re.search(rf"\b{re.escape(stem)}\b", inst_lower)):
                    selected.add(rel)
    ordered = sorted(selected)[:4]
    per_file_cap = max_chars if len(ordered) <= 2 else max(22000, max_chars // len(ordered) + 8000)

    parts: list[str] = []
    for rel in ordered:
        p = wt / rel
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="replace")
            if len(text) > per_file_cap:
                head = text[: per_file_cap // 2]
                tail = text[-(per_file_cap // 2) :]
                text = head + "\n\n# ... [middle truncated] ...\n\n" + tail
            parts.append(f"=== FILE: {rel} ===\n{text}")
    return "\n\n".join(parts)


def run_g7_solver(
    repo_path: Path,
    base_commit: str,
    instruction_md: str,
    target_module: str,
    feature_test_path: Path,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
    cfg: FactoryConfig,
    ledger: UsageLedger,
    docker_image: str = "tessera-click-hardened:cf19179",
) -> G7Result:
    """G7: Independent solver sees ONLY instruction.md and base repo; graded offline in container."""
    solver_provider = os.environ.get(cfg.gates.solver_provider_env) or os.environ.get(cfg.llm.provider_env, "mock")
    solver_model = os.environ.get(cfg.gates.solver_model_env) or os.environ.get(cfg.llm.model_env, "mock-model")
    console.print(f"\n[bold]G7[/bold] independent solver ({solver_provider}/{solver_model}, max {cfg.gates.solver_attempts} attempts)")

    # Provide ONLY base source files implied by instruction.md (NO tests, NO reference patch!)
    parent = Path(tempfile.mkdtemp(prefix="tessera_g7_"))
    wt: Path | None = None
    try:
        wt = create_worktree(repo_path, base_commit, "g7_base", parent_dir=parent)
        solver_source_context = _read_untruncated_context(wt, target_module, instruction_md=instruction_md)
    finally:
        if wt is not None:
            try:
                remove_worktree(repo_path, wt)
            except Exception:
                pass
        from factory.repo import _force_rmtree
        _force_rmtree(parent)
    feedback = ""
    attempts_used = 0
    solved = False
    last_grading: dict[str, Any] = {}
    attempts_log: list[dict[str, Any]] = []
    last_patch = ""
    last_failure_output = ""

    for attempt in range(1, cfg.gates.solver_attempts + 1):
        attempts_used = attempt
        prompt = (
            f"## Task Specification (instruction.md)\n{instruction_md}\n\n"
            f"## Base Repository Source Files (commit {base_commit[:12]})\n{solver_source_context}\n"
        )
        if feedback:
            prompt += f"\n## Previous Attempt Feedback\n{feedback}\n"

        # Temporarily measure ledger delta for solver call cost reporting
        cost_before = ledger.total_cost_usd
        tok_in_before = ledger.total_input_tokens
        tok_out_before = ledger.total_output_tokens

        data = call_llm(
            messages=[
                {"role": "system", "content": SOLVER_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            provider_env=cfg.gates.solver_provider_env,
            model_env=cfg.gates.solver_model_env,
            ledger=ledger,
            cache_dir=cfg.output.cache_dir,
            max_tokens=cfg.llm.max_tokens,
            temperature=0.2,
            expect_json=False,
            reasoning_effort=getattr(cfg.gates, "solver_reasoning_effort", "medium"),
        )

        from factory.repo import synthesize_patch_from_response
        raw_text = str(data.get("content", ""))
        ok_synth, patch, err_synth = synthesize_patch_from_response(repo_path, base_commit, raw_text)
        if not ok_synth:
            feedback = f"Attempt {attempt} edits did not apply cleanly: {err_synth}. Ensure verbatim FIND blocks."
            last_grading = {"reward": 0.0, "error": err_synth}
            console.print(f"  [yellow]G7 attempt {attempt}: edit synthesis failed ({err_synth[:80]})[/yellow]")
            continue
        last_patch = patch

        # Grade candidate patch cleanly in isolated worktree + Docker container
        grade_parent = Path(tempfile.mkdtemp(prefix="tessera_g7_eval_"))
        eval_wt: Path | None = None
        try:
            eval_wt = create_worktree(repo_path, base_commit, "g7_eval", parent_dir=grade_parent)
            pfile = grade_parent / "solver.patch"
            pfile.write_text(patch, encoding="utf-8", newline="\n")
            ok_apply, msg_apply = apply_patch(pfile, eval_wt)
            if not ok_apply:
                clean_msg = re.sub(r"tessera_[A-Za-z0-9_]+", "tessera_wt", msg_apply)
                feedback = f"Attempt {attempt} patch failed `git apply`:\n{clean_msg}\nCheck exact context lines and line numbers."
                last_grading = {"reward": 0.0, "error": f"git apply failed: {msg_apply}"}
                console.print(f"  [yellow]G7 attempt {attempt}: patch apply failed[/yellow]")
                continue

            # Grade inside container using official-style grading_summary logic
            tests_stage = grade_parent / "tests_stage"
            (tests_stage / "feature").mkdir(parents=True, exist_ok=True)
            (grade_parent / "logs_verifier").mkdir(parents=True, exist_ok=True)
            shutil.copy2(feature_test_path, tests_stage / "feature" / feature_test_path.name)
            (tests_stage / "fail_to_pass.json").write_text(json.dumps(fail_to_pass, indent=2), encoding="utf-8")
            (tests_stage / "pass_to_pass.json").write_text(json.dumps(pass_to_pass, indent=2), encoding="utf-8")

            from factory.packager import generate_grade_py
            (tests_stage / "grade.py").write_text(generate_grade_py(), encoding="utf-8", newline="\n")

            if sys.platform == "win32":
                cmd = [
                    "wsl", "docker", "run", "--rm", "--network", "none",
                    "-e", "PYTHONDONTWRITEBYTECODE=1",
                    "-e", "PYTEST_ADDOPTS=-p no:cacheprovider",
                    "-v", f"{_to_wsl_path(eval_wt)}:/app",
                    "-v", f"{_to_wsl_path(tests_stage)}:/tests",
                    "-v", f"{_to_wsl_path(grade_parent / 'logs_verifier')}:/logs/verifier",
                    docker_image,
                    "bash", "-c", "PYTHONPATH=/app python /tests/grade.py",
                ]
            else:
                cmd = ["docker", "run", "--rm", "--network", "none"]
                if hasattr(os, "getuid") and hasattr(os, "getgid"):
                    cmd.extend(["-u", f"{os.getuid()}:{os.getgid()}"])
                cmd.extend([
                    "-e", "PYTHONDONTWRITEBYTECODE=1",
                    "-e", "PYTEST_ADDOPTS=-p no:cacheprovider",
                    "-v", f"{eval_wt.resolve()}:/app",
                    "-v", f"{tests_stage.resolve()}:/tests",
                    "-v", f"{(grade_parent / 'logs_verifier').resolve()}:/logs/verifier",
                    docker_image,
                    "bash", "-c", "PYTHONPATH=/app python /tests/grade.py",
                ])

            from factory.llm import normalize_prompt_for_cache
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            raw_out = (proc.stdout + ("\n" + proc.stderr if proc.stderr.strip() else "")).strip()
            # Keep feature test output (above VERIFIER GRADING / regression dots) normalized BEFORE slicing
            feat_part = raw_out.split("VERIFIER GRADING:")[0]
            last_failure_output = normalize_prompt_for_cache(feat_part)[:6000]
            summary_file = grade_parent / "logs_verifier" / "grading_summary.json"
            if summary_file.exists():
                last_grading = json.loads(summary_file.read_text(encoding="utf-8"))
                reward = float(last_grading.get("reward", 0.0))
                last_grading["solver_model"] = solver_model
                last_grading["attempt_tokens"] = (ledger.total_input_tokens - tok_in_before) + (ledger.total_output_tokens - tok_out_before)
                last_grading["attempt_estimated_cost_usd"] = round(ledger.total_cost_usd - cost_before, 6)
                attempts_log.append({"attempt": attempt, **last_grading})
                if reward >= 1.0:
                    solved = True
                    console.print(f"  [green]✓ G7 solved on attempt {attempt}[/green] (reward=1.0)")
                    break
                else:
                    # Only leak regression errors / non-feature failures to avoid leaking hidden feature tests
                    reg_n = last_grading.get("regression_failures_count", 0)
                    feedback = (
                        f"Attempt {attempt} graded reward={reward} "
                        f"(existing baseline regressions failed: {reg_n}; sample: {sorted(last_grading.get('regression_failures_sample', []))}). "
                        f"Re-verify every acceptance criterion, exact error message template, and startup import rules in instruction.md."
                    )
                    console.print(f"  [yellow]G7 attempt {attempt}: partial/fail reward={reward}[/yellow]")
            else:
                last_grading = {"reward": 0.0, "stderr": proc.stderr[:400]}
                feedback = f"Container evaluation crashed (rc={proc.returncode}): {proc.stderr[:300]}"
        finally:
            if eval_wt is not None:
                try:
                    remove_worktree(repo_path, eval_wt)
                except Exception:
                    pass
            shutil.rmtree(grade_parent, ignore_errors=True)

    res = G7Result(
        passed=solved,
        solved=solved,
        attempts=attempts_used,
        notes=f"model={solver_provider}/{solver_model} | reward={last_grading.get('reward', 0.0)}",
        evidence={
            "grading": last_grading,
            "attempts_log": attempts_log,
            "last_patch": last_patch,
            "failure_output": "" if solved else last_failure_output,
        },
    )
    if not solved:
        inc, inc_reason = classify_g7_inconclusive(res)
        if inc:
            res.inconclusive = True
            res.notes = f"model={solver_provider}/{solver_model} | inconclusive ({inc_reason})"
            if isinstance(res.evidence, dict):
                res.evidence["inconclusive"] = True
                res.evidence["inconclusive_reason"] = inc_reason
    return res


def classify_g7_inconclusive(g7: G7Result) -> tuple[bool, str]:
    """Return (True, reason) when a non-passing G7 result could not test a real solver patch.

    Conditions treated as inconclusive (never 'solver_error' or 'hard'):
    - empty solver patch (``last_patch`` empty)
    - patch apply or FIND-block / synthesis error in ``grading['error']``
    - empty ``failure_output`` (tests never produced failure telemetry)
    - empty ``attempts_log`` (zero graded container attempts completed)
    """
    if g7.passed:
        return False, ""
    ev = g7.evidence if isinstance(g7.evidence, dict) else {}
    grading = ev.get("grading") if isinstance(ev.get("grading"), dict) else {}
    reasons: list[str] = []

    if not str(ev.get("last_patch") or "").strip():
        reasons.append("empty solver patch")
    err_msg = str(grading.get("error") or "").strip()
    if err_msg:
        reasons.append(f"patch application/synthesis error: {err_msg[:120]}")
    if not str(ev.get("failure_output") or "").strip():
        reasons.append("empty failure_output")
    if not ev.get("attempts_log"):
        reasons.append("empty attempts_log")

    if reasons:
        return True, "; ".join(reasons)
    return False, ""


# ---------------------------------------------------------------------------
# G7 Fairness Audit & Task Shape Classification
# ---------------------------------------------------------------------------

FAIRNESS_AUDIT_SYSTEM_PROMPT = """You are a strict coding benchmark quality auditor reviewing an independent solver failure (reward < 1.0).
Given:
1. `instruction.md` (the ONLY document the solver saw),
2. the failing feature test source and pytest failure output,
3. the solver's final patch.

Classify the root cause into EXACTLY ONE verdict:
- "instruction_gap": `instruction.md` omitted or ambiguously specified a required behaviour, edge case, error wording, or signature that the feature test asserts.
  Return the FULL updated `amended_instruction_md` stating that behaviour unambiguously (without leaking solution code/internals or weakening tests). Leave `amended_test_code` empty.
- "overspecified_test": the failing test asserts an unstated implementation detail (e.g., exact whitespace formatting in docstrings across line breaks, internal helper structure, or an arbitrary representation NOT specified in `instruction.md`).
  Return the FULL updated `amended_test_code` relaxing or removing ONLY that unstated assertion while keeping all specified AC coverage intact. Leave `amended_instruction_md` empty.
- "solver_error": `instruction.md` ALREADY specified the exact failing behaviour clearly and explicitly, and the solver violated it.
  You MUST populate `quoted_instruction_lines` with 1 or more EXACT verbatim substrings copied character-for-character from `instruction.md` proving it was explicitly specified.

Respond ONLY with valid JSON:
{
  "verdict": "instruction_gap" | "overspecified_test" | "solver_error",
  "rationale": "<concise 2-4 sentence technical explanation>",
  "quoted_instruction_lines": ["<exact verbatim substring from instruction.md>"],
  "amended_instruction_md": "<full updated instruction.md when verdict is instruction_gap, else empty string>",
  "amended_test_code": "<full updated test file Python source when verdict is overspecified_test, else empty string>"
}
"""


def _verify_verbatim_quotes(instruction_md: str, quotes: list[str]) -> bool:
    """Return True iff at least one non-trivial quote appears verbatim in instruction.md."""
    norm_inst = instruction_md.replace("\r\n", "\n")
    valid = [q.strip() for q in quotes if isinstance(q, str) and len(q.strip()) >= 8]
    return bool(valid) and all(q in norm_inst for q in valid)


def run_g7_fairness_audit(
    instruction_md: str,
    feature_test_code: str,
    failing_outcomes: list[str],
    failure_output: str,
    solver_patch: str,
    cfg: FactoryConfig,
    ledger: UsageLedger,
) -> dict[str, Any]:
    """Run one structured fairness audit when G7 solver reward < 1.0."""
    from factory.llm import normalize_prompt_for_cache
    norm_fail = normalize_prompt_for_cache(failure_output or "(unavailable)")[:4500]
    prompt = (
        f"## Failing Feature Tests ({len(failing_outcomes)})\n"
        + "\n".join(f"- {nid}" for nid in sorted(failing_outcomes))
        + f"\n\n## instruction.md\n{instruction_md}\n\n"
        + f"## Feature Test Source\n```python\n{feature_test_code}\n```\n\n"
        + f"## Failure Output\n```\n{norm_fail}\n```\n\n"
        + f"## Solver Patch\n```diff\n{(solver_patch or '(empty patch)')[:12000]}\n```\n"
    )

    cost_before = ledger.total_cost_usd
    tok_before = ledger.total_input_tokens + ledger.total_output_tokens

    data = call_llm(
        messages=[
            {"role": "system", "content": FAIRNESS_AUDIT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        provider_env=cfg.llm.provider_env,
        model_env=cfg.llm.model_env,
        ledger=ledger,
        cache_dir=cfg.output.cache_dir,
        max_tokens=cfg.llm.max_tokens,
        temperature=0.0,
        expect_json=True,
        reasoning_effort=getattr(cfg.llm, "generator_reasoning_effort", "medium"),
    )

    verdict = str(data.get("verdict", "")).strip()
    rationale = str(data.get("rationale", "")).strip()
    quotes = [str(q) for q in (data.get("quoted_instruction_lines") or []) if q]
    amended_inst = str(data.get("amended_instruction_md") or "").replace("\r\n", "\n")
    amended_test = str(data.get("amended_test_code") or "").replace("\r\n", "\n")
    quotes_verified = _verify_verbatim_quotes(instruction_md, quotes) if verdict == "solver_error" else False

    valid_test_syntax = False
    if verdict == "overspecified_test" and amended_test.strip() and "def test_" in amended_test:
        try:
            ast.parse(amended_test)
            valid_test_syntax = True
        except SyntaxError:
            valid_test_syntax = False

    audit_model = os.environ.get(cfg.llm.model_env, "mock-model")
    tok_used = (ledger.total_input_tokens + ledger.total_output_tokens) - tok_before
    cost_used = round(ledger.total_cost_usd - cost_before, 6)

    console.print(f"  [cyan]G7 Fairness Audit verdict:[/cyan] [bold]{verdict}[/bold] (quotes_verified={quotes_verified})")
    return {
        "ran": True,
        "verdict": verdict,
        "rationale": rationale,
        "quoted_instruction_lines": quotes,
        "quotes_verified": quotes_verified,
        "amended_instruction_applied": False,
        "amended_test_applied": False,
        "amended_instruction_md": amended_inst if verdict == "instruction_gap" and amended_inst.strip() else "",
        "amended_test_code": amended_test if valid_test_syntax else "",
        "audit_model": audit_model,
        "audit_tokens": tok_used,
        "audit_cost_usd": cost_used,
    }


def extract_patch_src_files(patch_text: str) -> list[str]:
    """Return unique src/ relative paths modified by a unified diff in order of appearance."""
    files: list[str] = []
    seen: set[str] = set()
    for line in patch_text.replace("\r\n", "\n").splitlines():
        m = re.match(r"^\+\+\+\s+b/(src/.+)$", line)
        if not m:
            m = re.match(r"^diff --git a/(src/\S+)\s+b/(src/\S+)$", line)
            path = m.group(2) if m else None
        else:
            path = m.group(1).strip()
        if path and path not in seen:
            seen.add(path)
            files.append(path)
    return files


def classify_task_shape(
    patch_text: str,
    instruction_md: str,
    planned_module: str = "",
    planned_axis: str = "",
    planned_partner: str | None = None,
) -> dict[str, Any]:
    """Derive actual changed files, task shape, multi-feature flag, and metadata from real patch + spec."""
    actual_files = extract_patch_src_files(patch_text)
    if planned_module and planned_module in actual_files:
        actual_module = planned_module
    elif actual_files:
        actual_module = actual_files[0]
    else:
        actual_module = planned_module

    other_files = [f for f in actual_files if f != actual_module]
    actual_partner: str | None = other_files[0] if other_files else (
        planned_partner if planned_partner and planned_partner in actual_files else None
    )

    # Extract enclosing symbols modified in diff hunks & added def/class declarations
    modified_symbols: list[str] = []
    seen_sym: set[str] = set()
    added_kwargs: list[str] = []
    for line in patch_text.replace("\r\n", "\n").splitlines():
        h_m = re.match(r"^@@[^@]+@@\s*(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", line)
        if h_m and h_m.group(1) not in seen_sym:
            seen_sym.add(h_m.group(1))
            modified_symbols.append(h_m.group(1))
        d_m = re.match(r"^\+\s*(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", line)
        if d_m and not d_m.group(1).startswith("_") and d_m.group(1) not in seen_sym:
            seen_sym.add(d_m.group(1))
            modified_symbols.append(d_m.group(1))
        kw_m = re.match(r"^\+\s{4,16}([a-z][a-z0-9_]*)\s*:\s*[^=]+=\s*[^,\n]+,?\s*$", line)
        if kw_m and kw_m.group(1) not in ("self", "cls", "ctx", "args", "kwargs"):
            if kw_m.group(1) not in added_kwargs:
                added_kwargs.append(kw_m.group(1))

    # Count distinct symbols declared in instruction.md ### Symbols
    inst_syms: list[str] = []
    sym_sec = re.search(r"###\s*Symbols\s*\n(.*?)(?=\n##|\n###|\Z)", instruction_md, re.DOTALL)
    if sym_sec:
        for line in sym_sec.group(1).splitlines():
            m_sym = re.search(r"`([^`]+)`", line)
            if m_sym:
                inst_syms.append(m_sym.group(1).strip())

    # Heuristic classification matching Section 5 rules:
    # - single_kwarg_validation: modifies <=1 src file and centers on adding 1 keyword parameter with validation
    # - multi_feature_or_module: changes >=2 src files OR changes >=2 existing features/symbols without just adding 1 kwarg
    single_file = len(actual_files) <= 1
    mentions_kwarg = bool(re.search(r"\bkeyword(?:-only)?\s+parameter\b", instruction_md, re.IGNORECASE))
    is_single_kwarg = bool(
        single_file and ((len(added_kwargs) == 1) or (len(added_kwargs) == 0 and mentions_kwarg and len(inst_syms) <= 1))
    )

    multi_file = len(actual_files) >= 2
    multi_feature_single_file = (
        len(actual_files) == 1
        and len(modified_symbols) >= 2
        and not is_single_kwarg
    )
    changes_multi_feature_or_module = bool(multi_file or multi_feature_single_file)

    if is_single_kwarg and not multi_file:
        shape = "single_kwarg_validation"
    elif changes_multi_feature_or_module:
        shape = "multi_feature_or_module"
    else:
        shape = "single_feature"

    return {
        "actual_files_changed": actual_files,
        "actual_module": actual_module,
        "actual_partner": actual_partner,
        "actual_axis": planned_axis,
        "modified_symbols": modified_symbols,
        "added_kwargs": added_kwargs,
        "task_shape": shape,
        "changes_multi_feature_or_module": changes_multi_feature_or_module,
    }
