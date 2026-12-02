"""Repository profiling, baseline testing, repo map, and git worktree management.

All repo-specific details come from config.yaml only.
No repo names, paths, language assumptions, or hard-coding anywhere in this file.
Swapping repos = only config.yaml change + rerun.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markup import escape

from factory.config import FactoryConfig

console = Console()


# ---------------------------------------------------------------------------
# Subprocess helper
# ---------------------------------------------------------------------------

# Names of host variables that may hold credentials (API keys, tokens, passwords).
_SECRET_ENV_RE = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL", re.IGNORECASE)


def subprocess_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """Host environment without credential-like variables, plus `env`.

    These helpers run model-written code (tests, patches) on the host, so it must not
    be able to read API keys. Variables passed explicitly in `env` are always kept.
    """
    clean = {k: v for k, v in os.environ.items() if not _SECRET_ENV_RE.search(k)}
    return {**clean, **(env or {})}


def run_cmd(
    cmd: str,
    cwd: str | Path,
    timeout_s: int = 120,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run a shell command with timeout. Returns (returncode, stdout, stderr).

    Never raises on non-zero exit — callers decide what to do.
    Returns (-1, "", error_msg) on timeout.
    """
    merged = subprocess_env(env)
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=merged,
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"[TIMEOUT] Command exceeded {timeout_s}s: {cmd}"
    except Exception as exc:
        return -2, "", f"[ERROR] {exc}"


def run_argv(
    argv: list[str],
    cwd: str | Path,
    timeout_s: int = 120,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Like run_cmd, but without a shell: use it whenever an argument comes from model output."""
    merged = subprocess_env(env)
    try:
        result = subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=merged,
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"[TIMEOUT] Command exceeded {timeout_s}s: {argv}"
    except Exception as exc:
        return -2, "", f"[ERROR] {exc}"


# Model-chosen repo paths and test file names: plain characters only, no traversal.
_SAFE_RELPATH_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-/]*$")
_SAFE_TEST_FILENAME_RE = re.compile(r"^test_[A-Za-z0-9_]+\.py$")


def is_safe_relpath(rel: str) -> bool:
    """True if `rel` is a plain relative POSIX path with no `..` segments or shell metacharacters."""
    return bool(_SAFE_RELPATH_RE.match(rel)) and ".." not in rel.split("/")


def safe_test_filename(name: str, fallback: str) -> str:
    """Return `name` normalised to `test_<word>.py`, or `fallback` if it has any other character."""
    base = Path(name.replace("\\", "/")).name
    if not base.startswith("test_"):
        base = f"test_{base}"
    if not base.endswith(".py"):
        base += ".py"
    return base if _SAFE_TEST_FILENAME_RE.match(base) else fallback


def to_wsl_path(path: Path) -> str:
    """Convert a Windows path to its WSL2 mount path (POSIX paths pass through)."""
    p = path.resolve().as_posix()
    if len(p) >= 2 and p[1] == ":":
        return f"/mnt/{p[0].lower()}{p[2:]}"
    return p


# Every container that runs model-written code gets these limits.
DOCKER_SANDBOX_ARGS = [
    "--network", "none",
    "--pids-limit", "1024",
    "--memory", "4g",
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
]


@dataclass
class Mount:
    host: Path
    container: str
    read_only: bool = True


def docker_run_argv(
    image: str,
    command: list[str],
    mounts: list[Mount],
    env: dict[str, str],
    name: str,
) -> list[str]:
    """Build a sandboxed `docker run` argv (through WSL2 on Windows)."""
    import sys

    on_windows = sys.platform == "win32"
    argv = ["wsl", "docker"] if on_windows else ["docker"]
    argv += ["run", "--rm", "--name", name, *DOCKER_SANDBOX_ARGS]
    if not on_windows and hasattr(os, "getuid") and hasattr(os, "getgid"):
        argv += ["-u", f"{os.getuid()}:{os.getgid()}"]
    for m in mounts:
        host = to_wsl_path(m.host) if on_windows else str(m.host.resolve())
        argv += ["-v", f"{host}:{m.container}{':ro' if m.read_only else ''}"]
    for key, value in env.items():
        argv += ["-e", f"{key}={value}"]
    return [*argv, image, *command]


def docker_run(
    image: str,
    command: list[str],
    mounts: list[Mount],
    env: dict[str, str],
    timeout_s: float,
) -> subprocess.CompletedProcess[str]:
    """Run `command` in a sandboxed container; on timeout remove the container, then re-raise."""
    import sys
    import uuid

    name = f"tessera-{uuid.uuid4().hex[:12]}"
    argv = docker_run_argv(image, command, mounts, env, name)
    try:
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s)
    except subprocess.TimeoutExpired:
        docker = ["wsl", "docker"] if sys.platform == "win32" else ["docker"]
        subprocess.run([*docker, "rm", "-f", name], capture_output=True, timeout=60)
        raise


# ---------------------------------------------------------------------------
# Test result model
# ---------------------------------------------------------------------------

@dataclass
class TestResult:
    """Parsed results from one test run."""

    __test__ = False  # Prevent pytest from treating this dataclass as a test suite
    passed: bool           # overall: return code 0 and no unexpected failures
    total: int = 0
    n_passed: int = 0
    n_failed: int = 0
    n_errors: int = 0
    n_skipped: int = 0
    duration_s: float = 0.0
    return_code: int = 0
    raw_output: str = ""
    # Individual test ids — populated when parseable
    passed_ids: list[str] = field(default_factory=list)
    failed_ids: list[str] = field(default_factory=list)
    error_ids: list[str] = field(default_factory=list)
    # Failure types: "assertion" | "import_error" | "syntax_error" | "unknown"
    failure_types: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "total": self.total,
            "n_passed": self.n_passed,
            "n_failed": self.n_failed,
            "n_errors": self.n_errors,
            "n_skipped": self.n_skipped,
            "duration_s": self.duration_s,
            "return_code": self.return_code,
            "passed_ids": self.passed_ids,
            "failed_ids": self.failed_ids,
            "error_ids": self.error_ids,
            "failure_types": self.failure_types,
        }


# ---------------------------------------------------------------------------
# Result parsers (one per result_format; add more here as needed)
# ---------------------------------------------------------------------------

def _parse_pytest(output: str, return_code: int) -> TestResult:
    """Parse pytest -v text output."""
    result = TestResult(passed=(return_code == 0), return_code=return_code, raw_output=output)

    # Individual test lines: e.g. "tests/foo.py::test_bar PASSED [ 20%]" or without percentage
    line_re = re.compile(r"^(.*?)\s+(PASSED|FAILED|ERROR)(\s*\[\s*\d+%\s*\])?$")
    for line in output.splitlines():
        line = line.strip()
        m = line_re.match(line)
        if m:
            tid = m.group(1).strip()
            status = m.group(2)
            if status == "PASSED":
                result.passed_ids.append(tid)
                result.n_passed += 1
            elif status == "FAILED":
                result.failed_ids.append(tid)
                result.n_failed += 1
            elif status == "ERROR":
                result.error_ids.append(tid)
                result.n_errors += 1

    # Summary line: "5 passed, 2 failed, 1 skipped in 0.32s"
    summary_re = re.compile(
        r"(\d+) passed|(\d+) failed|(\d+) error|(\d+) skipped|in ([\d.]+)s"
    )
    for m in summary_re.finditer(output):
        if m.group(1):
            result.n_passed = max(result.n_passed, int(m.group(1)))
        if m.group(2):
            result.n_failed = max(result.n_failed, int(m.group(2)))
        if m.group(3):
            result.n_errors = max(result.n_errors, int(m.group(3)))
        if m.group(4):
            result.n_skipped = int(m.group(4))
        if m.group(5):
            result.duration_s = float(m.group(5))

    result.total = result.n_passed + result.n_failed + result.n_errors + result.n_skipped

    # Classify failure types (import_error, syntax_error, assertion, unknown)
    for line in output.splitlines():
        if "ImportError" in line or "ModuleNotFoundError" in line:
            result.failure_types.append("import_error")
        elif "SyntaxError" in line:
            result.failure_types.append("syntax_error")
        elif "AssertionError" in line:
            result.failure_types.append("assertion")

    if result.n_failed > 0 and not result.failure_types:
        result.failure_types.append("unknown")

    return result


def _parse_mocha(output: str, return_code: int) -> TestResult:
    """Parse mocha --reporter dot or spec output (npm test)."""
    result = TestResult(passed=(return_code == 0), return_code=return_code, raw_output=output)

    # "323 passing (273ms)" or "5 failing"
    m_pass = re.search(r"(\d+) passing", output)
    m_fail = re.search(r"(\d+) failing", output)
    m_pend = re.search(r"(\d+) pending", output)
    m_dur  = re.search(r"\((\d+)ms\)", output)

    if m_pass:
        result.n_passed = int(m_pass.group(1))
    if m_fail:
        result.n_failed = int(m_fail.group(1))
    if m_pend:
        result.n_skipped = int(m_pend.group(1))
    if m_dur:
        result.duration_s = int(m_dur.group(1)) / 1000.0

    result.total = result.n_passed + result.n_failed + result.n_skipped
    return result


def _parse_junit_xml(output: str, return_code: int) -> TestResult:
    """Parse JUnit XML output (placeholder; extends when needed)."""
    # For now, fall back to exit-code only
    return TestResult(passed=(return_code == 0), return_code=return_code, raw_output=output)


def _parse_text(output: str, return_code: int) -> TestResult:
    """Fallback: just use return code."""
    return TestResult(passed=(return_code == 0), return_code=return_code, raw_output=output)


_PARSERS = {
    "pytest":    _parse_pytest,
    "mocha":     _parse_mocha,
    "jest":      _parse_mocha,   # jest output is similar enough
    "junit_xml": _parse_junit_xml,
    "text":      _parse_text,
}


def parse_test_output(output: str, return_code: int, fmt: str) -> TestResult:
    """Dispatch to the right parser based on result_format from config."""
    parser = _PARSERS.get(fmt, _parse_text)
    return parser(output, return_code)


# ---------------------------------------------------------------------------
# Repo operations
# ---------------------------------------------------------------------------

def get_base_commit(repo_path: str | Path, ref: str) -> str:
    """Resolve a git ref (branch, tag, or commit hash) to a full commit hash."""
    rc, stdout, stderr = run_argv(["git", "rev-parse", ref], cwd=repo_path)
    if rc != 0:
        console.print(f"[red]✗ Cannot resolve ref '{escape(str(ref))}': {escape(stderr.strip())}[/red]")
        return ""
    return stdout.strip()


@dataclass
class FileSymbols:
    """Symbols extracted from a source file."""
    path: str
    classes: list[str] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)


def extract_file_symbols(repo_path: str | Path, rel_path: str) -> FileSymbols:
    """Extract class, function, and export symbol names from a file."""
    full_path = Path(repo_path) / rel_path
    fs = FileSymbols(path=rel_path)
    if not full_path.exists() or not full_path.is_file():
        return fs

    try:
        content = full_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return fs

    suffix = full_path.suffix.lower()
    if suffix == ".py":
        try:
            import ast
            tree = ast.parse(content)
            for node in ast.iter_child_nodes(tree):
                if isinstance(node, ast.ClassDef):
                    fs.classes.append(node.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fs.functions.append(node.name)
        except Exception:
            # Fallback regex
            for m in re.finditer(r"^class\s+([A-Za-z0-9_]+)", content, re.MULTILINE):
                fs.classes.append(m.group(1))
            for m in re.finditer(r"^(?:async\s+)?def\s+([A-Za-z0-9_]+)", content, re.MULTILINE):
                fs.functions.append(m.group(1))
    elif suffix in (".js", ".ts", ".mjs"):
        for m in re.finditer(r"class\s+([A-Za-z0-9_]+)", content):
            fs.classes.append(m.group(1))
        for m in re.finditer(r"(?:function\s+([A-Za-z0-9_]+)|(?:const|let|var)\s+([A-Za-z0-9_]+)\s*=\s*(?:function|\([^)]*\)\s*=>))", content):
            name = m.group(1) or m.group(2)
            if name:
                fs.functions.append(name)
        for m in re.finditer(r"export\s+(?:default\s+)?(?:class|function|const|let|var)\s+([A-Za-z0-9_]+)", content):
            fs.exports.append(m.group(1))

    return fs


def extract_module_outline(repo_path: str | Path, rel_path: str, max_chars: int = 4000) -> str:
    """Return AST-extracted public class/method signatures + one-line docstrings for a module."""
    import ast

    full_path = Path(repo_path) / rel_path
    if not full_path.exists():
        return ""
    text = full_path.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(text)
    except Exception:
        return text[:max_chars]

    lines_out: list[str] = []

    def _sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        args = [a.arg for a in node.args.posonlyargs + node.args.args]
        kw = [a.arg for a in node.args.kwonlyargs]
        all_a = args + (["*"] + kw if kw else [])
        return f"{node.name}({', '.join(all_a)})"

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            raw_doc = ast.get_docstring(node) or ""
            doc = raw_doc.splitlines()[0] if raw_doc else ""
            lines_out.append(f"class {node.name}:  # {doc[:90]}")
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    sub.name == "__init__" or not sub.name.startswith("_")
                ):
                    lines_out.append(f"    def {_sig(sub)}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            raw_doc = ast.get_docstring(node) or ""
            doc = raw_doc.splitlines()[0] if raw_doc else ""
            lines_out.append(f"def {_sig(node)}:  # {doc[:90]}")

    return "\n".join(lines_out)[:max_chars]


def extract_targeted_source(
    repo_path: str | Path, rel_path: str, target_symbols: list[str], max_chars: int = 45000
) -> str:
    """Return full module if <= max_chars, else header + exact AST bodies of target_symbols."""
    import ast

    full_path = Path(repo_path) / rel_path
    if not full_path.exists():
        return ""
    text = full_path.read_text(encoding="utf-8", errors="replace")
    if len(text) <= max_chars:
        return text

    src_lines = text.splitlines()
    chunks: list[str] = ["\n".join(src_lines[:100])]
    try:
        tree = ast.parse(text)
        targets_clean = {s.split(".")[-1].split("(")[0].strip() for s in target_symbols}
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in targets_clean or not targets_clean:
                    s = max(0, node.lineno - 1)
                    e = getattr(node, "end_lineno", node.lineno + 30)
                    chunks.append(f"# --- {node.name} (lines {s+1}-{e}) ---\n" + "\n".join(src_lines[s:e]))
    except Exception:
        pass
    chunks.append("# --- module tail ---\n" + "\n".join(src_lines[-80:]))
    combined = "\n\n".join(chunks)
    return combined[:max_chars]


def build_symbol_repo_map(repo_path: str | Path) -> list[FileSymbols]:
    """Return list of FileSymbols for all tracked files in the repository."""
    raw_files = build_repo_map(repo_path)
    return [extract_file_symbols(repo_path, f) for f in raw_files]


def build_repo_map(repo_path: str | Path) -> list[str]:
    """Return list of all tracked files (relative paths)."""
    rc, stdout, _ = run_cmd("git ls-files", cwd=repo_path)
    if rc != 0:
        return []
    return sorted(line.strip() for line in stdout.splitlines() if line.strip())


def detect_languages(repo_map: list[str]) -> list[str]:
    """Infer languages from tracked file extensions."""
    ext_lang: dict[str, str] = {
        ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
        ".java": "Java", ".rb": "Ruby", ".go": "Go", ".rs": "Rust",
        ".cpp": "C++", ".c": "C", ".cs": "C#", ".php": "PHP",
        ".kt": "Kotlin", ".swift": "Swift",
    }
    seen: set[str] = set()
    for f in repo_map:
        lang = ext_lang.get(Path(f).suffix.lower())
        if lang:
            seen.add(lang)
    return sorted(seen)


def run_setup(repo_path: str | Path, setup_cmd: str, timeout_s: int) -> bool:
    """Run the repo's setup command. Returns True on success."""
    if not setup_cmd:
        console.print("[dim]  no setup command — skipping[/dim]")
        return True
    console.print(f"  setup: [cyan]{setup_cmd}[/cyan]")
    rc, _, stderr = run_cmd(setup_cmd, cwd=repo_path, timeout_s=timeout_s)
    if rc != 0:
        console.print(f"[red]✗ Setup failed (exit {rc}): {stderr[:200]}[/red]")
        return False
    console.print("[green]  ✓ setup done[/green]")
    return True


def run_tests(
    repo_path: str | Path,
    test_cmd: str,
    timeout_s: int,
    result_format: str,
    extra_env: dict[str, str] | None = None,
) -> TestResult:
    """Run the test command and return a parsed TestResult."""
    if not test_cmd:
        return TestResult(passed=False, raw_output="No test_cmd set in config")
    rc, stdout, stderr = run_cmd(test_cmd, cwd=repo_path, timeout_s=timeout_s, env=extra_env)
    combined = stdout + ("\n" + stderr if stderr.strip() else "")
    return parse_test_output(combined, rc, result_format)


# ---------------------------------------------------------------------------
# Repo profile
# ---------------------------------------------------------------------------

@dataclass
class RepoProfile:
    """Everything known about the target repo after profiling."""

    repo_path: str
    base_ref: str
    base_commit: str = ""
    setup_cmd: str = ""
    test_cmd: str = ""
    result_format: str = "pytest"
    timeout_s: int = 120
    baseline: TestResult | None = None
    repo_map: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "repo_path": self.repo_path,
            "base_ref": self.base_ref,
            "base_commit": self.base_commit,
            "setup_cmd": self.setup_cmd,
            "test_cmd": self.test_cmd,
            "result_format": self.result_format,
            "timeout_s": self.timeout_s,
            "languages": self.languages,
            "repo_map_size": len(self.repo_map),
        }
        if self.baseline:
            d["baseline"] = self.baseline.to_dict()
        return d


def profile_repo(cfg: FactoryConfig) -> RepoProfile:
    """Profile the target repo. Baseline MUST be green; stops and reports if not."""
    repo_path = Path(cfg.repo.path).resolve()
    console.print(f"\n[bold]Profiling repo:[/bold] {repo_path}")

    if not repo_path.exists():
        console.print(f"[red]✗ Repo path does not exist: {repo_path}[/red]")
        return RepoProfile(repo_path=str(repo_path), base_ref=cfg.repo.base_ref)

    base_commit = get_base_commit(repo_path, cfg.repo.base_ref)
    console.print(f"  base commit : [cyan]{base_commit[:12] if base_commit else '(unresolved)'}[/cyan]")

    repo_map = build_repo_map(repo_path)
    languages = detect_languages(repo_map)
    console.print(f"  files       : {len(repo_map)} | languages: {', '.join(languages) or '?'}")

    if not run_setup(repo_path, cfg.repo.setup_cmd, cfg.repo.timeout_s):
        console.print("[red]✗ Setup failed — cannot proceed[/red]")

    console.print(f"  running baseline: [cyan]{cfg.repo.test_cmd}[/cyan]")
    baseline = run_tests(repo_path, cfg.repo.test_cmd, cfg.repo.timeout_s, cfg.repo.result_format)
    _print_test_result(baseline, "baseline")

    if not baseline.passed:
        console.print("[red bold]✗ BASELINE NOT GREEN — fix the repo before generating tasks[/red bold]")

    return RepoProfile(
        repo_path=str(repo_path),
        base_ref=cfg.repo.base_ref,
        base_commit=base_commit,
        setup_cmd=cfg.repo.setup_cmd,
        test_cmd=cfg.repo.test_cmd,
        result_format=cfg.repo.result_format,
        timeout_s=cfg.repo.timeout_s,
        baseline=baseline,
        repo_map=repo_map,
        languages=languages,
    )


def save_profile(profile: RepoProfile, path: str | Path) -> None:
    """Write profile.json to disk."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(profile.to_dict(), f, indent=2)
    console.print(f"  saved → [cyan]{p}[/cyan]")


def _print_test_result(
    r: TestResult,
    label: str,
    *,
    expect_fail: bool = False,
    min_fail_ratio: float = 0.80,
    min_fail_count: int = 1,
) -> None:
    total = r.total or (r.n_passed + r.n_failed + r.n_errors)
    failing = r.n_failed + r.n_errors
    if expect_fail:
        ratio = (failing / total) if total > 0 else 0.0
        if not r.passed and ratio >= min_fail_ratio and failing >= min_fail_count:
            console.print(
                f"  [green]✓ base fails as expected ({r.n_passed}/{total} pass) | {r.duration_s:.2f}s[/green]"
            )
        elif ratio >= 0.50:
            console.print(
                f"  [yellow]⚠ feature likely exists upstream or tests do not exercise it ({r.n_passed}/{total} pass on base) | {r.duration_s:.2f}s[/yellow]"
            )
        else:
            console.print(
                f"  [red]✗ feature likely exists upstream or tests do not exercise it ({r.n_passed}/{total} pass on base) | {r.duration_s:.2f}s[/red]"
            )
        return
    color = "green" if r.passed else "red"
    mark = "✓" if r.passed else "✗"
    console.print(
        f"  [{color}]{mark} {label}[/{color}]: "
        f"{r.n_passed} passed, {r.n_failed} failed, "
        f"{r.n_errors} errors, {r.n_skipped} skipped "
        f"| {r.duration_s:.2f}s | rc={r.return_code}"
    )


# ---------------------------------------------------------------------------
# Patch application
# ---------------------------------------------------------------------------

def apply_patch(
    patch_path: str | Path,
    repo_path: str | Path,
    *,
    check_only: bool = False,
) -> tuple[bool, str]:
    """Apply (or check) a unified diff patch.

    Returns (success, message).
    With check_only=True, uses git apply --check (no changes made).
    """
    patch_abs = str(Path(patch_path).resolve())
    flags = ["--check"] if check_only else []
    # Try with --recount first to tolerate minor line-count mismatches from LLMs
    rc, stdout, stderr = run_argv(["git", "apply", "--recount", *flags, patch_abs], cwd=repo_path)
    if rc == 0:
        return True, (stdout + stderr).strip()

    # Fallback to standard git apply
    rc, stdout, stderr = run_argv(["git", "apply", *flags, patch_abs], cwd=repo_path)
    msg = (stdout + stderr).strip()
    return (rc == 0), msg


# ---------------------------------------------------------------------------
# Git worktree management
# ---------------------------------------------------------------------------

def _force_rmtree(path: Path, retries: int = 3) -> None:
    """Remove a directory tree, clearing read-only attributes and retrying brief Windows locks."""
    import stat
    import sys
    import time

    def _on_error(func: Any, target: str, exc_info: Any = None) -> None:
        try:
            os.chmod(target, stat.S_IWRITE | stat.S_IREAD)
            func(target)
        except OSError:
            pass

    for attempt in range(retries):
        if not path.exists():
            return
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(str(path), onexc=_on_error)
            else:
                shutil.rmtree(str(path), onerror=_on_error)
        except OSError:
            pass
        if not path.exists():
            return
        if attempt < retries - 1:
            time.sleep(0.15 * (attempt + 1))


def create_worktree(
    repo_path: str | Path,
    base_commit: str,
    name: str,
    parent_dir: str | Path | None = None,
) -> Path:
    """Create an isolated git worktree at the given commit.

    Returns the path to the new worktree. Raises RuntimeError on failure.
    All task work happens inside worktrees — never modify the repo in place.
    """
    repo_path = Path(repo_path).resolve()
    if parent_dir is None:
        parent_dir = Path(tempfile.mkdtemp(prefix="tessera_wt_"))
    wt_path = Path(parent_dir) / name

    rc, _, stderr = run_argv(
        ["git", "worktree", "add", str(wt_path), base_commit, "--detach"],
        cwd=repo_path,
    )
    if rc != 0:
        raise RuntimeError(f"Failed to create worktree at {wt_path}: {stderr.strip()}")
    if os.environ.get("TESSERA_VERBOSE", "").lower() in ("1", "true", "yes"):
        console.print(f"  worktree: [cyan]{wt_path}[/cyan]")
    return wt_path


def remove_worktree(repo_path: str | Path, wt_path: str | Path) -> None:
    """Remove a git worktree cleanly (retrying read-only/locked files) and prune."""
    wt = Path(wt_path)
    rc, _, stderr = run_argv(["git", "worktree", "remove", str(wt), "--force"], cwd=repo_path)
    if wt.exists():
        _force_rmtree(wt)
    run_cmd("git worktree prune", cwd=repo_path)
    if wt.exists() and rc != 0:
        if os.environ.get("TESSERA_VERBOSE", "").lower() in ("1", "true", "yes"):
            console.print(f"[yellow]⚠ Could not remove worktree {wt}: {stderr.strip()}[/yellow]")


def list_worktrees(repo_path: str | Path) -> list[str]:
    """List all worktree paths for this repo."""
    rc, stdout, _ = run_cmd("git worktree list --porcelain", cwd=repo_path)
    if rc != 0:
        return []
    return [
        line.split(" ", 1)[1]
        for line in stdout.splitlines()
        if line.startswith("worktree ")
    ]


def capture_baseline_pass_to_pass(
    repo_path: str | Path,
    base_commit: str,
    test_cmd: str,
    docker_image: str = "",
    timeout_s: int = 180,
) -> list[str]:
    """Derive pass_to_pass.json node IDs automatically from a real baseline test run."""
    py_snippet = (
        "import json, subprocess; "
        "p = subprocess.run(['pytest', '-v', '--tb=no', '--no-header'], capture_output=True, text=True); "
        "passed = [l.strip().split(' PASSED')[0].strip() for l in p.stdout.splitlines() "
        "if ' PASSED' in l and '::' in l]; "
        "print(json.dumps(passed))"
    )
    if docker_image:
        proc = docker_run(
            docker_image,
            ["python", "-c", py_snippet],
            mounts=[],
            env={"PYTHONDONTWRITEBYTECODE": "1", "PYTEST_ADDOPTS": "-p no:cacheprovider"},
            timeout_s=timeout_s,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            last_line = proc.stdout.strip().splitlines()[-1]
            return json.loads(last_line)

    # Native fallback
    import sys

    wt_parent = Path(tempfile.mkdtemp(prefix="tessera_p2p_"))
    wt: Path | None = None
    try:
        wt = create_worktree(repo_path, base_commit, "p2p_base", parent_dir=wt_parent)
        rc, out, _ = run_argv(
            [sys.executable, "-m", "pytest", "-v", "--tb=no", "--no-header"],
            cwd=wt,
            timeout_s=timeout_s,
            env={"PYTHONPATH": str(wt)},
        )
        return [
            line.strip().split(" PASSED")[0].strip()
            for line in out.splitlines()
            if " PASSED" in line and "::" in line
        ]
    finally:
        if wt is not None:
            remove_worktree(repo_path, wt)
        _force_rmtree(wt_parent)


def synthesize_patch_from_response(
    repo_path: str | Path,
    base_commit: str,
    raw_response: str,
) -> tuple[bool, str, str]:
    """Convert standard SEARCH/REPLACE edit blocks (or <<<EDIT>>> / <<<PATCH>>> fallbacks)
    into a clean git unified diff.

    Primary format:
      FILE: src/path/to/file.py
      <<<<<<< SEARCH
      exact old lines
      =======
      new lines
      >>>>>>> REPLACE

    Returns (ok, patch_text, error_message).
    """
    edit_blocks: list[tuple[str, str, str]] = []

    # 1. Standard Aider-style SEARCH/REPLACE blocks with preceding FILE: path
    sr_pattern = re.compile(
        r"(?:FILE:\s*|File:\s*|```[a-z]*\s*\n\s*#\s*|<<<FILE\s+)([^\n`>]+?)(?:\s*>>>)?\s*\n+"
        r"(?:```[a-z]*\s*\n)?<<<<<<< SEARCH\s*\n(.*?)\n=======\s*\n(.*?)\n>>>>>>> REPLACE",
        re.DOTALL,
    )
    for m in sr_pattern.finditer(raw_response):
        fpath = m.group(1).strip().strip("`\"'")
        edit_blocks.append((fpath, m.group(2).replace("\r\n", "\n"), m.group(3).replace("\r\n", "\n")))

    # Also handle multiple SEARCH/REPLACE blocks under a single FILE: header
    if not edit_blocks and "<<<<<<< SEARCH" in raw_response:
        current_file = ""
        lines = raw_response.splitlines()
        idx = 0
        while idx < len(lines):
            ln = lines[idx].strip()
            m_f = re.match(r"^(?:FILE|File):\s*(.+)$", ln)
            if m_f:
                current_file = m_f.group(1).strip().strip("`\"'")
                idx += 1
                continue
            if ln.startswith("<<<<<<< SEARCH") and current_file:
                idx += 1
                s_lines: list[str] = []
                while idx < len(lines) and not lines[idx].strip().startswith("======="):
                    s_lines.append(lines[idx])
                    idx += 1
                idx += 1  # skip =======
                r_lines: list[str] = []
                while idx < len(lines) and not lines[idx].strip().startswith(">>>>>>> REPLACE"):
                    r_lines.append(lines[idx])
                    idx += 1
                edit_blocks.append((current_file, "\n".join(s_lines), "\n".join(r_lines)))
            idx += 1

    # 2. Fallback: <<<EDIT file="...">>> blocks
    if not edit_blocks and "<<<EDIT" in raw_response:
        chunks = re.split(r'<<<EDIT\s+file=["\']([^"\']+)["\']\s*>>>', raw_response)
        for i in range(1, len(chunks) - 1, 2):
            fpath = chunks[i].strip()
            body = chunks[i + 1]
            if "<<<FIND>>>" not in body or "<<<REPLACE>>>" not in body:
                continue
            after_find = body.split("<<<FIND>>>", 1)[1]
            find_part, _, rest = after_find.partition("<<<REPLACE>>>")
            for end_f in ("<<<END_FIND>>>", "<<<FIND>>>"):
                if end_f in find_part:
                    find_part = find_part.split(end_f, 1)[0]
            find_part = find_part.strip("\r\n")

            repl_part = rest
            for end_r in ("<<<END_REPLACE>>>", "<<<REPLACE>>>", "<<<END_EDIT>>>", "<<<END_FIND>>>"):
                if end_r in repl_part:
                    repl_part = repl_part.split(end_r, 1)[0]
            repl_part = repl_part.strip("\r\n")

            if "<<<" in find_part or "<<<" in repl_part:
                continue
            edit_blocks.append((fpath, find_part, repl_part))

    if not edit_blocks:
        # 3. Fallback: <<<PATCH>>> ... <<<END_PATCH>>> or fenced ```diff
        m = re.search(r"<<<PATCH>>>\s*(.*?)\s*<<<END_PATCH>>>", raw_response, re.DOTALL)
        if not m:
            m = re.search(r"```diff\s*\n(.*?)\n```", raw_response, re.DOTALL)
        if m:
            p = m.group(1).strip().replace("\r\n", "\n")
            if p and not p.endswith("\n"):
                p += "\n"
            return bool(p), p, "" if p else "Empty PATCH block"
        return False, "", "No SEARCH/REPLACE or PATCH blocks found in model output."

    wt_parent = Path(tempfile.mkdtemp(prefix="tessera_edit_wt_"))
    wt: Path | None = None
    try:
        wt = create_worktree(repo_path, base_commit, "edit_synth", parent_dir=wt_parent)
        for rel_file, find_str, repl_str in edit_blocks:
            rel_norm = rel_file.strip().lstrip("/")
            if not rel_norm.startswith("src/") or not is_safe_relpath(rel_norm):
                return False, "", f"Edit attempted outside src/: {rel_norm}"
            target = wt / rel_norm
            if not target.resolve().is_relative_to((wt / "src").resolve()):
                return False, "", f"Edit attempted outside src/: {rel_norm}"
            if not target.exists():
                return False, "", f"Target file does not exist: {rel_norm}"
            content = target.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            f_clean = find_str.replace("\r\n", "\n")
            r_clean = repl_str.replace("\r\n", "\n")
            if f_clean in content:
                content = content.replace(f_clean, r_clean, 1)
                target.write_text(content, encoding="utf-8", newline="\n")
            elif f_clean.strip() in content:
                content = content.replace(f_clean.strip(), r_clean.strip(), 1)
                target.write_text(content, encoding="utf-8", newline="\n")
            else:
                return False, "", f"FIND block not matched verbatim in {rel_norm}: {f_clean[:160]!r}"

        rc, diff_out, diff_err = run_cmd("git diff", cwd=wt)
        if rc != 0:
            return False, "", f"git diff failed: {diff_err}"
        diff_clean = diff_out.replace("\r\n", "\n")
        if not diff_clean.strip():
            return False, "", "Edits produced an empty git diff."
        if not diff_clean.endswith("\n"):
            diff_clean += "\n"
        return True, diff_clean, ""
    finally:
        if wt is not None:
            remove_worktree(repo_path, wt)
        _force_rmtree(wt_parent)
