"""Tessera CLI — `tessera` and `tess` entry points.

No repo names, paths, or language assumptions here — all driven by config.yaml.
Supports resumable runs, `--replay` mode via committed LLM cache, and full G1–G7 + N1 + Harbor validation.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape

from factory.config import FactoryConfig, load_config

app = typer.Typer(
    name="tessera",
    help=(
        "Tessera — turn a codebase into validated coding tasks for evaluating AI.\n\n"
        "Only ships tasks that pass proof (G1–G7, N1, and Harbor nop/oracle)."
    ),
    epilog=(
        "Tessera is installed inside the project's .venv, so run every command as "
        "`uv run tessera <command>` (for example `uv run tessera doctor`), "
        "or activate .venv first."
    ),
    no_args_is_help=False,
)
console = Console()


def _interactive_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


@app.callback(invoke_without_command=True)
def _main(ctx: typer.Context) -> None:
    """Emit UTF-8 so status glyphs print on legacy Windows consoles (cp1252).

    Bare `tessera` opens the menu for a person at a terminal and prints help for scripts.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if ctx.invoked_subcommand is not None:
        return
    if _interactive_terminal():
        ui(config="config.yaml")
    else:
        typer.echo(ctx.get_help())
    raise typer.Exit()


def _image_build_hint(cfg: FactoryConfig) -> str:
    """Return the command that builds cfg.repo.docker_image from a committed package Dockerfile."""
    dockerfiles = sorted(Path(cfg.output.samples_dir).glob("*/environment/Dockerfile"))
    context = dockerfiles[0].parent.as_posix() if dockerfiles else f"{cfg.output.samples_dir}/<task>/environment"
    return f"Start Docker, then run: docker build -t {cfg.repo.docker_image} {context}"


def _live_llm_env(cfg: FactoryConfig) -> tuple[bool, str]:
    """Whether env vars allow live generation: real provider, distinct models, an API key. Never prints key values."""
    provider = os.environ.get(cfg.llm.provider_env, "")
    llm_model = os.environ.get(cfg.llm.model_env, "")
    solver_model = os.environ.get(cfg.gates.solver_model_env, "")
    key_candidates = [cfg.llm.key_env, "OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "LLM_API_KEY"]
    found_key = next((k for k in key_candidates if os.environ.get(k)), "")
    ok = bool(provider and provider.lower() != "mock" and llm_model and solver_model and found_key and llm_model != solver_model)
    detail = (
        f"provider={provider or '?'}, LLM_MODEL={llm_model or '?'}, "
        f"LLM_SOLVER_MODEL={solver_model or '?'}, "
        + (f"{found_key}=set" if found_key else "not set (optional for verify/--replay; needed only for live generation)")
    )
    return ok, detail


def _resolve_config_path(config: str) -> str:
    if Path(config).exists():
        return config
    if config == "config.yaml" and Path("configs/click.yaml").exists():
        return "configs/click.yaml"
    return config


def _load(config_path: str) -> FactoryConfig:
    resolved = _resolve_config_path(config_path)
    cfg = load_config(resolved)
    console.print(f"[dim]config: {resolved} | repo: {cfg.repo.path} | n_tasks: {cfg.generation.n_tasks}[/dim]")
    return cfg


def _check_distinctness_matrix(
    accepted_task_dirs: list[tuple[str, Path, Path]],
    cfg: FactoryConfig,
) -> dict[str, Any]:
    """Run each accepted task's feature tests against every other accepted task's patch."""
    if len(accepted_task_dirs) < 2:
        return {"checked": False, "reason": "Fewer than 2 accepted tasks"}

    import shutil
    import tempfile
    from factory.gates import _run_feature_tests, GateContext
    from factory.repo import apply_patch, create_worktree, remove_worktree

    console.print("\n[bold]5. Cross-task behavioural distinctness check[/bold]")
    repo_root = Path(cfg.repo.path).resolve()
    matrix: dict[str, dict[str, bool]] = {}
    distinct = True

    for patch_id, patch_path, _ in accepted_task_dirs:
        matrix[patch_id] = {}
        parent = Path(tempfile.mkdtemp(prefix="tessera_dist_"))
        wt: Path | None = None
        try:
            wt = create_worktree(repo_root, cfg.repo.base_ref, "dist_wt", parent_dir=parent)
            apply_patch(patch_path, wt)
            for test_id, _, test_path in accepted_task_dirs:
                ctx = GateContext(
                    repo_path=repo_root,
                    base_commit=cfg.repo.base_ref,
                    patch_path=patch_path,
                    feature_test_paths=[test_path],
                    regression_test_paths=[],
                    test_cmd=cfg.repo.test_cmd,
                    result_format=cfg.repo.result_format,
                    timeout_s=cfg.repo.timeout_s,
                    docker_image=cfg.repo.docker_image,
                )
                tr = _run_feature_tests(ctx, wt)
                passed = tr.passed and tr.n_failed == 0
                matrix[patch_id][test_id] = passed
                if patch_id == test_id and not passed:
                    distinct = False
                elif patch_id != test_id and passed:
                    distinct = False
        finally:
            if wt is not None:
                try:
                    remove_worktree(repo_root, wt)
                except Exception:
                    pass
            shutil.rmtree(parent, ignore_errors=True)

    color = "green" if distinct else "red"
    console.print(f"  [{color}]Distinctness diagonal={distinct}: {matrix}[/{color}]")
    return {"checked": True, "distinct": distinct, "matrix": matrix}


# ── doctor ─────────────────────────────────────────────────────────────────

@app.command()
def doctor(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    live: bool = typer.Option(False, "--live", help="Require LLM API key/model env vars for live generation"),
) -> None:
    """Verify Docker, Harbor 0.25.x, git, Python, env vars, and disk space before running."""
    import shutil
    import subprocess
    import sys
    from rich.table import Table
    from factory.llm import load_dotenv_if_present
    from factory.verify import _run_container_cmd

    load_dotenv_if_present()
    cfg = _load(config)

    checks: list[tuple[str, bool, str, str]] = []

    # 1. Python >= 3.11
    py_ok = sys.version_info >= (3, 11)
    checks.append((
        "Python >= 3.11",
        py_ok,
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "Install Python 3.11+ via uv",
    ))

    # 2. Git & target repo base_commit
    git_bin = shutil.which("git") is not None
    repo_root = Path(cfg.repo.path)
    repo_ok = False
    repo_detail = "git not found"
    if git_bin and repo_root.exists():
        p = subprocess.run(
            ["git", "rev-parse", "--verify", f"{cfg.repo.base_ref}^{{commit}}"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        repo_ok = p.returncode == 0
        repo_detail = f"{cfg.repo.path} @ {p.stdout.strip()[:12]}" if repo_ok else (p.stderr.strip() or "missing commit")
    elif git_bin:
        repo_detail = f"missing dir: {cfg.repo.path}"
    checks.append((
        "Git & target repo",
        git_bin and repo_ok,
        repo_detail,
        f"Ensure git is installed and {cfg.repo.path} is checked out with commit {cfg.repo.base_ref[:12]}",
    ))

    # 3. Docker running + target image present
    try:
        dp = _run_container_cmd("docker ps --format '{{.ID}}' >/dev/null && docker image inspect " + shlex.quote(cfg.repo.docker_image) + " >/dev/null 2>&1", timeout_s=60.0)
        docker_daemon = _run_container_cmd("docker info >/dev/null 2>&1", timeout_s=60.0).returncode == 0
        image_ok = dp.returncode == 0 if cfg.repo.docker_image else docker_daemon
        docker_detail = (
            f"daemon ok, image {cfg.repo.docker_image} ready"
            if (docker_daemon and image_ok)
            else ("daemon unreachable" if not docker_daemon else f"image missing: {cfg.repo.docker_image}")
        )
    except Exception as exc:
        docker_daemon, image_ok = False, False
        docker_detail = str(exc)
    checks.append((
        "Docker & target image",
        docker_daemon and image_ok,
        docker_detail,
        _image_build_hint(cfg) if cfg.repo.docker_image else "Start Docker Desktop / WSL2 Docker",
    ))

    # 4. Harbor 0.25.x on PATH or via TESSERA_HARBOR_CMD
    try:
        import subprocess
        from factory.verify import build_harbor_subprocess_cmd
        hp = subprocess.run(build_harbor_subprocess_cmd(["--version"]), capture_output=True, text=True, timeout=15.0)
        h_out = (hp.stdout + hp.stderr).strip()
        harbor_ok = hp.returncode == 0 and ("0.25." in h_out or h_out != "")
        harbor_detail = h_out.splitlines()[-1] if h_out else "harbor not found"
        if hp.returncode == 0 and "0.25." not in h_out:
            harbor_ok = False
            harbor_detail = f"expected 0.25.x, got {harbor_detail}"
    except Exception as exc:
        harbor_ok = False
        harbor_detail = str(exc)
    checks.append((
        "Harbor 0.25.x",
        harbor_ok,
        harbor_detail,
        'Install "harbor==0.25.*" (uv tool install harbor==0.25.0) or remove mismatched Windows harbor to use WSL2 0.25.*',
    ))

    # 5. Env vars (never print key values or key properties!)
    env_ok, env_detail = _live_llm_env(cfg)

    # 6. Disk space >= 2.0 GB
    usage = shutil.disk_usage(Path.cwd())
    free_gb = usage.free / (1024 ** 3)
    disk_ok = free_gb >= 2.0
    checks.append((
        "Disk space (>=2 GB)",
        disk_ok,
        f"{free_gb:.1f} GB free",
        "Free up disk space or prune unused Docker containers/images",
    ))

    table = Table(title="Tessera Doctor")
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Details")
    table.add_column("Fix Hint")

    all_ok = True
    for name, ok, detail, hint in checks:
        all_ok = all_ok and ok
        status = "[green]✓ PASS[/green]" if ok else "[red]✗ FAIL[/red]"
        table.add_row(name, status, detail, "" if ok else hint)

    # Show Env vars row: required under --live, optional/informational for verify & --replay
    if env_ok:
        table.add_row("Env vars (live LLM)", "[green]✓ PASS[/green]", env_detail, "")
    elif live:
        all_ok = False
        table.add_row("Env vars (live LLM)", "[red]✗ FAIL[/red]", env_detail, "Copy .env.example to .env and set API key & distinct models")
    else:
        table.add_row("Env vars (live LLM)", "[cyan]ℹ OPTIONAL[/cyan]", env_detail, "Copy .env.example to .env only for live 'uv run tessera run'")

    console.print(table)
    if not all_ok:
        console.print("[red bold]Doctor found issues. Fix failed checks before running.[/red bold]")
        raise typer.Exit(code=1)
    console.print("[green bold]✓ Environment ready.[/green bold]")


# ── profile ────────────────────────────────────────────────────────────────

@app.command()
def profile(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
) -> None:
    """Detect stack, run baseline tests, build repo map. Baseline MUST be green."""
    cfg = _load(config)
    from factory.repo import profile_repo, save_profile

    prof = profile_repo(cfg)
    out_dir = Path(cfg.output.runs_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    save_profile(prof, out_dir / "profile.json")


class _TeeStream:
    """Mirror stdout/stderr to a run.log file (stripping ANSI codes) without changing console formatting."""

    def __init__(self, primary: Any, log_file: Any) -> None:
        import re as _re
        self._primary = primary
        self._log_file = log_file
        self._ansi_re = _re.compile(r"\x1b\[[0-9;]*[mGKHF]")

    def write(self, data: str) -> int:
        self._primary.write(data)
        self._log_file.write(self._ansi_re.sub("", data))
        return len(data)

    def flush(self) -> None:
        self._primary.flush()
        self._log_file.flush()

    def isatty(self) -> bool:
        return bool(getattr(self._primary, "isatty", lambda: False)())

    def __getattr__(self, name: str) -> Any:
        return getattr(self._primary, name)


def _format_task_row(task_id: str, rep: dict[str, Any]) -> tuple[str, str, str, str, str, str, str, str, str]:
    """Extract ultra-compact Rich summary columns that fit 80-100+ columns without ellipsis."""
    gates = rep.get("gates", {})
    if rep.get("accepted"):
        g7_solved = bool(gates.get("G7_solver", {}).get("solved", False))
        d_label = str(rep.get("difficulty_label") or "")
        gates_str = "[green]G1-G7 ✓[/green]" if g7_solved else (
            "[yellow]G1-G7h✓[/yellow]" if d_label.startswith("hard") else "[green]G1-N1 ✓[/green]"
        )
    else:
        fail_g = rep.get("first_failing_gate", "?")
        short_fail = {
            "Precheck_patch": "Patch✗",
            "Precheck_shape": "Shape✗",
            "Precheck_scope": "Scope✗",
            "Precheck_hygiene": "Hyg✗",
            "Precheck_patch_hygiene": "PHyg✗",
            "Precheck_interface": "Iface✗",
            "Precheck_base_ratio": "Base✗",
            "G1": "G1✗",
            "G2": "G1✓ G2✗",
            "G3": "G1-G2✓ G3✗",
            "G4": "G1-G3✓ G4✗",
            "G5": "G1-G4✓ G5✗",
            "G6": "G1-G5✓ G6✗",
            "Harbor_official": "G1-G6✓ H✗",
            "N1_upstream_novelty": "G1-H✓ N1✗",
            "G7_solver": "G1-N1✓ G7✗",
            "G7_audit": "G1-N1✓ Aud✗",
            "PortfolioQuota": "Quota✗",
            "Distinctness": "Dist✗",
        }.get(str(fail_g), f"{fail_g}✗")
        gates_str = f"[red]{short_fail}[/red]"

    harbor = gates.get("Harbor_official", {})
    nop_r = str((harbor.get("nop") or {}).get("reward", "-"))
    ora_r = str((harbor.get("oracle") or {}).get("reward", "-"))

    g6 = gates.get("G6", {})
    mut_str = f"{g6.get('killed', 0)}/{g6.get('mutants', 0)}" if g6 else "-"

    g7 = gates.get("G7_solver", {})
    audit = gates.get("G7_audit", {})
    if g7:
        att = g7.get("attempts", 0)
        if g7.get("solved"):
            g7_str = f"1.0({att})*" if audit.get("ran") else f"1.0({att})"
        else:
            best_r = max(
                [float(a.get("reward", 0.0)) for a in (g7.get("evidence") or {}).get("attempts_log", []) if isinstance(a, dict)]
                + [float((g7.get("evidence") or {}).get("grading", {}).get("reward", 0.0))]
            )
            d_label = str(rep.get("difficulty_label") or "")
            g7_str = f"h:{best_r:.2f}" if d_label.startswith("hard") else f"{best_r:.2f}({att})"
    else:
        g7_str = "-"

    run_meta = rep.get("run", {})
    cost_str = f"${float(run_meta.get('task_estimated_cost_usd', 0.0)):.3f}" if run_meta else "-"
    time_str = f"{float(run_meta.get('wall_time_s', 0.0)):.0f}s" if run_meta else "-"
    res_str = "[green]PASS[/green]" if rep.get("accepted") else "[red]FAIL[/red]"
    return (task_id, res_str, gates_str, nop_r, ora_r, mut_str, g7_str, cost_str, time_str)


def render_run_summary_table(task_reports: dict[str, dict[str, Any]], run_id: str) -> Any:
    """Build compact summary Rich Table designed to fit 80 and 100 columns with no ellipsis."""
    from rich.table import Table
    from rich import box

    tbl = Table(title=f"Tessera Summary ({run_id})", box=box.SIMPLE_HEAD, padding=(0, 1))
    tbl.add_column("Task", overflow="fold", min_width=14, no_wrap=False)
    tbl.add_column("Res", no_wrap=True)
    tbl.add_column("Gates", no_wrap=True)
    tbl.add_column("Nop", justify="right", no_wrap=True)
    tbl.add_column("Ora", justify="right", no_wrap=True)
    tbl.add_column("Mut", justify="right", no_wrap=True)
    tbl.add_column("Solv", no_wrap=True)
    tbl.add_column("Cost", justify="right", no_wrap=True)
    tbl.add_column("Time", justify="right", no_wrap=True)
    for tid, rep in task_reports.items():
        tbl.add_row(*_format_task_row(tid, rep))
    return tbl


def _check_pair_distinctness(
    new_item: tuple[str, Path, Path],
    accepted_items: list[tuple[str, Path, Path]],
    cfg: FactoryConfig,
) -> tuple[bool, str]:
    """Incrementally verify new_item neither satisfies nor is satisfied by any previously accepted task."""
    if not accepted_items:
        return True, "ok"

    import tempfile
    from factory.gates import GateContext, _run_feature_tests
    from factory.repo import _force_rmtree, apply_patch, create_worktree, remove_worktree

    new_id, new_patch, new_test = new_item
    repo_root = Path(cfg.repo.path).resolve()

    # 1. Existing accepted tests must NOT pass on base + new_patch
    parent = Path(tempfile.mkdtemp(prefix="tessera_dist_"))
    wt: Path | None = None
    try:
        wt = create_worktree(repo_root, cfg.repo.base_ref, "dist_new", parent_dir=parent)
        apply_patch(new_patch, wt)
        for prev_id, _, prev_test in accepted_items:
            ctx = GateContext(
                repo_path=repo_root,
                base_commit=cfg.repo.base_ref,
                patch_path=new_patch,
                feature_test_paths=[prev_test],
                regression_test_paths=[],
                test_cmd=cfg.repo.test_cmd,
                result_format=cfg.repo.result_format,
                timeout_s=cfg.repo.timeout_s,
                docker_image=cfg.repo.docker_image,
            )
            tr = _run_feature_tests(ctx, wt)
            if tr.passed and tr.n_failed == 0:
                return False, f"{new_id} patch unexpectedly satisfied {prev_id} feature tests"
    finally:
        if wt is not None:
            try:
                remove_worktree(repo_root, wt)
            except Exception:
                pass
        _force_rmtree(parent)

    # 2. new_test must NOT pass on base + prev_patch
    for prev_id, prev_patch, _ in accepted_items:
        parent2 = Path(tempfile.mkdtemp(prefix="tessera_dist_"))
        wt2: Path | None = None
        try:
            wt2 = create_worktree(repo_root, cfg.repo.base_ref, "dist_prev", parent_dir=parent2)
            apply_patch(prev_patch, wt2)
            ctx2 = GateContext(
                repo_path=repo_root,
                base_commit=cfg.repo.base_ref,
                patch_path=prev_patch,
                feature_test_paths=[new_test],
                regression_test_paths=[],
                test_cmd=cfg.repo.test_cmd,
                result_format=cfg.repo.result_format,
                timeout_s=cfg.repo.timeout_s,
                docker_image=cfg.repo.docker_image,
            )
            tr2 = _run_feature_tests(ctx2, wt2)
            if tr2.passed and tr2.n_failed == 0:
                return False, f"{new_id} tests unexpectedly passed on {prev_id} patch"
        finally:
            if wt2 is not None:
                try:
                    remove_worktree(repo_root, wt2)
                except Exception:
                    pass
            _force_rmtree(parent2)

    return True, "ok"


# ── run ────────────────────────────────────────────────────────────────────

def _holds_earlier_tasks(out_root: Path) -> bool:
    """True when an output folder already has packaged tasks, which a new run must not overwrite."""
    return any(
        (out_root / sub).is_dir() and any(p.is_dir() for p in (out_root / sub).iterdir())
        for sub in ("packages", "samples")
    )


def timestamped_dir(base: str) -> str:
    """A new output folder name for every run, e.g. jobs/demo_replay_20261202-143005.

    A base that already ends in such a time has it replaced, not repeated."""
    import re
    from datetime import datetime

    stem = re.sub(r"_\d{8}-\d{6}$", "", base)
    return f"{stem}_{datetime.now():%Y%m%d-%H%M%S}"


@app.command()
def run(
    n: int = typer.Option(5, "-n", help="Target number of accepted tasks"),
    run_id: str = typer.Option("", "--run-id", help="Resume an existing run id"),
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    replay: bool = typer.Option(False, "--replay", help="Replay deterministically from cached LLM responses without API keys"),
    cache_dir: str = typer.Option("", "--cache-dir", help="Override LLM disk cache directory (useful with --replay)"),
    output_dir: str = typer.Option("", "--output-dir", "-o", help="Write runs, packages, samples, and evidence into a fresh isolated directory"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show temp worktree paths and raw LLM debug lines"),
    unsafe_native: bool = typer.Option(
        False,
        "--unsafe-native",
        help="Allow running model-written code directly on this machine when repo.docker_image is empty",
    ),
) -> None:
    """Plan, generate, validate (G1–G7, N1, Harbor nop/oracle), and package N accepted tasks."""
    if output_dir and not run_id and _holds_earlier_tasks(Path(output_dir)):
        console.print(
            f"[red]{escape(output_dir)} already holds tasks from an earlier run, and Tessera never overwrites them. "
            f"Choose a new folder with -o (for example -o {escape(timestamped_dir(output_dir))}), "
            "or delete this one first.[/red]"
        )
        raise typer.Exit(1)
    import shutil
    import sys
    import time
    import traceback
    from datetime import datetime
    from factory.generator import BudgetExceededError, _persist_rejection, generate_and_validate_task
    from factory.llm import UsageLedger
    from factory.packager import (
        _read_owners,
        _write_owner,
        guard_package_deletion,
        guard_package_write,
        update_manifest,
    )
    from factory.planner import (
        INTERACTION_AXES,
        _find_existing_proposed_symbols,
        iter_candidate_cells,
        plan_task_with_llm,
    )
    from factory.repo import build_symbol_repo_map, capture_baseline_pass_to_pass, run_tests
    from factory.schemas import CoverageGrid, TaskPlan, ValidationReport

    if replay:
        os.environ["TESSERA_REPLAY"] = "1"
        console.print("[bold yellow]REPLAY MODE ENABLED (TESSERA_REPLAY=1): reading cached LLM responses only[/bold yellow]")
    else:
        os.environ.pop("TESSERA_REPLAY", None)
    if verbose:
        os.environ["TESSERA_VERBOSE"] = "1"
    else:
        os.environ.pop("TESSERA_VERBOSE", None)

    start_time = time.time()
    cfg = _load(config)
    if not cfg.repo.docker_image and not unsafe_native:
        console.print(
            "[red]repo.docker_image is empty, so generated patches and tests would run directly on this "
            "machine. Set repo.docker_image (see `uv run tessera doctor`) or pass --unsafe-native to accept that.[/red]"
        )
        raise typer.Exit(1)
    if not replay:
        env_ok, env_detail = _live_llm_env(cfg)
        if not env_ok:
            console.print(
                f"[red]Live generation needs a real LLM provider, two distinct models and an API key ({env_detail}). "
                "Copy .env.example to .env and fill it in (check with `uv run tessera doctor --live`), "
                "or use `uv run tessera run -n 1 --replay` to replay cached responses at $0.[/red]"
            )
            raise typer.Exit(1)
    if cache_dir:
        cfg.output.cache_dir = cache_dir
    elif replay:
        cpath = Path(cfg.output.cache_dir)
        bundled_demo_cache = Path("evidence/demo_cache_task001")
        has_local_cache = cpath.is_dir() and any(cpath.glob("*.json"))
        if bundled_demo_cache.is_dir() and any(bundled_demo_cache.glob("*.json")):
            bundled_keys = {p.name for p in bundled_demo_cache.glob("*.json")}
            cpath_has_demo = cpath.is_dir() and bundled_keys.issubset({p.name for p in cpath.glob("*.json")})
            if not has_local_cache or (n == 1 and not cpath_has_demo):
                cfg.output.cache_dir = str(bundled_demo_cache)
                console.print(f"  [cyan]Using bundled replay cache: {bundled_demo_cache}[/cyan]")

    if replay:
        pinned_gen = (getattr(cfg.llm, "model_pinned", "") or "").split()[0]
        pinned_sol = (getattr(cfg.gates, "solver_model_pinned", "") or "").split()[0]
        inferred_prov = (
            "openai"
            if "OPENAI" in cfg.llm.key_env.upper()
            else ("gemini" if "GEMINI" in cfg.llm.key_env.upper() else "anthropic")
        )
        if pinned_gen:
            os.environ.setdefault(cfg.llm.provider_env, inferred_prov)
            os.environ.setdefault(cfg.llm.model_env, pinned_gen)
        if pinned_sol:
            os.environ.setdefault(cfg.gates.solver_provider_env, inferred_prov)
            os.environ.setdefault(cfg.gates.solver_model_env, pinned_sol)

    rid = run_id or datetime.now().strftime("%Y-%m-%d__%H-%M-%S")
    if output_dir:
        out_root = Path(output_dir)
        cfg.output.runs_dir = str(out_root / "runs")
    run_dir = Path(cfg.output.runs_dir) / rid
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "run.log"

    orig_stdout, orig_stderr = sys.stdout, sys.stderr
    with open(log_path, "a", encoding="utf-8") as log_f:
        sys.stdout = _TeeStream(orig_stdout, log_f)
        sys.stderr = _TeeStream(orig_stderr, log_f)
        try:
            max_candidates = max(n, getattr(cfg.generation, "max_candidates", 12))
            console.print(f"\n[bold]tessera run[/bold] — run_id: [cyan]{rid}[/cyan] (target accepted: {n}, max candidates: {max_candidates})")
            console.print(f"  repo: {cfg.repo.path} (base_ref: {cfg.repo.base_ref[:12]}) | log: {log_path}")
            console.print(f"  budget: max {cfg.budget.max_tokens_per_run:,} tok | max est. ${cfg.budget.max_cost_per_run:.2f} run / ${cfg.budget.max_cost_per_task:.2f} task")

            ledger = UsageLedger(ledger_path=run_dir / "ledger.json")

            # 1. Baseline verification on base repo
            console.print("\n[bold]1. Verifying baseline tests & pass_to_pass nodes...[/bold]")
            if cfg.repo.docker_image and cfg.repo.result_format == "pytest":
                from factory.gates import _run_docker_pytest
                from factory.repo import parse_test_output
                rc_b, out_b, err_b = _run_docker_pytest(Path(cfg.repo.path), cfg.repo.docker_image, cfg.repo.test_cmd, cfg.repo.timeout_s)
                baseline = parse_test_output(out_b + ("\n" + err_b if err_b.strip() else ""), rc_b, cfg.repo.result_format)
            else:
                baseline = run_tests(Path(cfg.repo.path), cfg.repo.test_cmd, cfg.repo.timeout_s, cfg.repo.result_format)
            if not baseline.passed:
                console.print(f"[red bold]✗ Baseline failed ({baseline.n_failed} failed). Hint: run 'uv run tessera doctor' or check target_repo.[/red bold]")
                raise typer.Exit(code=1)
            console.print(f"  [green]✓ Baseline passed: {baseline.n_passed} tests ({baseline.duration_s:.1f}s)[/green]")

            p2p_cache_file = run_dir / "pass_to_pass.json"
            if p2p_cache_file.exists():
                pass_to_pass = json.loads(p2p_cache_file.read_text(encoding="utf-8"))
                console.print(f"  [cyan]✓ Loaded {len(pass_to_pass)} pass_to_pass node IDs[/cyan]")
            else:
                pass_to_pass = capture_baseline_pass_to_pass(
                    repo_path=cfg.repo.path,
                    base_commit=cfg.repo.base_ref,
                    test_cmd=cfg.repo.test_cmd,
                    docker_image=cfg.repo.docker_image,
                    timeout_s=cfg.repo.timeout_s + 60,
                )
                p2p_cache_file.write_text(json.dumps(pass_to_pass, indent=2) + "\n", encoding="utf-8", newline="\n")
                console.print(f"  [green]✓ Derived {len(pass_to_pass)} pass_to_pass node IDs[/green]")

            # 2. Build repo map
            console.print("\n[bold]2. Mapping repository symbols...[/bold]")
            repo_map = build_symbol_repo_map(Path(cfg.repo.path))
            console.print(f"  [green]✓ Mapped {len(repo_map)} files[/green]")

            # 3. Dynamic candidate generation & Section 5 constraints loop
            grid_file = run_dir / "coverage_grid.json"
            all_cells = iter_candidate_cells(repo_map, cfg)
            planned_history: list[TaskPlan] = []
            if grid_file.exists():
                console.print(f"  [cyan]Resuming grid from {grid_file.name}[/cyan]")
                planned_history = CoverageGrid.model_validate_json(grid_file.read_text(encoding="utf-8")).plans

            console.print(f"\n[bold]3. Planning & validating candidates (target {n}, max {max_candidates})...[/bold]")
            accepted_count = 0
            rejected_count = 0
            accepted_tasks: list[str] = []
            rejected_tasks: list[str] = []
            rejected_reasons: dict[str, str] = {}
            accepted_artifacts: list[tuple[str, Path, Path]] = []
            task_reports: dict[str, dict[str, Any]] = {}
            accepted_mod_counts: dict[str, int] = {}
            accepted_axes: set[str] = set()
            accepted_interactions = 0
            accepted_single_kwarg = 0
            accepted_multi_feature = 0
            max_single_kwarg = 2
            accepted_scoped_context = 0
            max_scoped_context = 2
            min_interactions = 2 if n >= 5 else (1 if n >= 3 else 0)
            min_multi_feature = 3 if n >= 5 else max(0, n - 2)
            used_cells: set[tuple[str, str, str | None]] = set()
            prior_titles: list[str] = []

            if output_dir:
                out_root = Path(output_dir)
                target_packages_dir = out_root / "packages"
                target_samples_dir = out_root / "samples"
                target_evidence_dir = out_root / "evidence"
            elif replay:
                target_packages_dir = run_dir / "packages"
                target_samples_dir = run_dir / "samples"
                target_evidence_dir = run_dir / "evidence"
                console.print(
                    f"  [yellow]Replay guard:[/yellow] preserving samples/ and packages/; writing replay outputs under {run_dir}"
                )
            else:
                target_packages_dir = Path(cfg.output.packages_dir)
                target_samples_dir = Path(cfg.output.samples_dir)
                target_evidence_dir = Path("evidence")
                existing_owners = _read_owners(target_packages_dir)
                has_foreign_packages = target_packages_dir.exists() and any(
                    d.is_dir() and (d / "task.toml").exists() and existing_owners.get(d.name, "") != rid
                    for d in target_packages_dir.iterdir()
                    if not d.name.startswith("_")
                )
                if has_foreign_packages:
                    target_packages_dir = target_packages_dir / "_replays" / rid
                    target_samples_dir = target_samples_dir / "_replays" / rid
                    target_evidence_dir = run_dir / "evidence"

            def _next_plan(candidate_num: int) -> TaskPlan | None:
                if candidate_num <= len(planned_history):
                    pl = planned_history[candidate_num - 1]
                    used_cells.add((pl.module, pl.behaviour_axis, pl.interaction_partner))
                    prior_titles.append(pl.title)
                    return pl

                slots_left = n - accepted_count
                need_interaction_now = slots_left <= max(0, min_interactions - accepted_interactions)
                need_multi_feature_now = slots_left <= max(0, min_multi_feature - accepted_multi_feature)
                disallow_kwarg = (accepted_single_kwarg >= max_single_kwarg) or need_multi_feature_now

                for module, axis, partner in all_cells:
                    p_path = partner.path if partner else None
                    key = (module.path, axis, p_path)
                    if key in used_cells:
                        continue
                    if accepted_mod_counts.get(module.path, 0) >= 2:
                        continue
                    if axis in accepted_axes and len(accepted_axes) < len(cfg.generation.behaviour_axes):
                        continue
                    if need_interaction_now and axis not in INTERACTION_AXES:
                        continue
                    if need_multi_feature_now and partner is None and len(all_cells) > candidate_num:
                        continue

                    used_cells.add(key)
                    plan_id = f"task_{candidate_num:03d}_{Path(module.path).stem}_{axis[:12]}"
                    console.print(
                        f"  Planning {plan_id}: [cyan]{module.path}[/cyan] × "
                        f"[magenta]{axis}[/magenta] (partner: {p_path or 'none'})"
                    )
                    pl = plan_task_with_llm(
                        plan_id=plan_id,
                        module=module,
                        axis=axis,
                        partner=partner,
                        llm_cfg=cfg.llm,
                        ledger=ledger,
                        cache_dir=cfg.output.cache_dir,
                        prior_titles=prior_titles,
                        repo_path=cfg.repo.path,
                        require_multi_feature=need_multi_feature_now,
                        disallow_single_kwarg=disallow_kwarg,
                        disallow_scoped_context=accepted_scoped_context >= max_scoped_context,
                    )
                    collisions = _find_existing_proposed_symbols(
                        Path(cfg.repo.path), module.path, pl.proposed_symbols, repo_map=repo_map
                    )
                    if collisions:
                        console.print(f"  [yellow]Dropped plan {plan_id}: symbols already exist ({collisions})[/yellow]")
                        continue
                    prior_titles.append(pl.title)
                    planned_history.append(pl)
                    grid_file.write_text(CoverageGrid(plans=planned_history).model_dump_json(indent=2), encoding="utf-8", newline="\n")
                    return pl
                return None

            try:
                for cand_num in range(1, max_candidates + 1):
                    if accepted_count >= n:
                        break
                    plan = _next_plan(cand_num)
                    if plan is None:
                        console.print("  [yellow]No more valid grid cells matching module/axis constraints.[/yellow]")
                        break

                    console.print(f"\n[bold cyan]── Candidate {cand_num}/{max_candidates}: {plan.plan_id} — {escape(plan.title)} ──[/bold cyan]")
                    try:
                        accepted, pkg_path, rep = generate_and_validate_task(
                            plan=plan,
                            cfg=cfg,
                            run_id=rid,
                            baseline=baseline,
                            ledger=ledger,
                            pass_to_pass=pass_to_pass,
                            packages_dir=target_packages_dir,
                            evidence_dir=target_evidence_dir,
                        )
                        if accepted and pkg_path is not None:
                            test_files = list((pkg_path / "tests" / "feature").glob("test_*.py"))
                            new_item = (plan.plan_id, pkg_path / "solution" / "reference.patch", test_files[0])
                            dist_ok, dist_reason = _check_pair_distinctness(new_item, accepted_artifacts, cfg)
                            if not dist_ok:
                                rep.accepted = False
                                rep.first_failing_gate = "Distinctness"
                                rep.reject_reason = dist_reason
                                _persist_rejection(run_dir / plan.plan_id, plan, rep, cfg, evidence_dir=target_evidence_dir)
                                guard_package_deletion(pkg_path, rid, evidence_dir=target_evidence_dir)
                                shutil.rmtree(pkg_path, ignore_errors=True)
                                task_reports[plan.plan_id] = rep.model_dump()
                                rejected_count += 1
                                rejected_tasks.append(plan.plan_id)
                                rejected_reasons[plan.plan_id] = dist_reason
                                continue

                            # Enforce portfolio diversity quotas based on ACTUAL changed src/ files & shape
                            act_mod = rep.actual_module or plan.module
                            act_axis = rep.actual_axis or plan.behaviour_axis
                            is_kw = rep.task_shape == "single_kwarg_validation"
                            is_multi = bool(rep.changes_multi_feature_or_module)
                            slots_left_after = n - (accepted_count + 1)
                            needed_multi_after = max(0, min_multi_feature - (accepted_multi_feature + (1 if is_multi else 0)))
                            needed_inter_after = max(0, min_interactions - (accepted_interactions + (1 if act_axis in INTERACTION_AXES else 0)))

                            quota_err = ""
                            if accepted_mod_counts.get(act_mod, 0) >= 2:
                                quota_err = f"Actual module '{act_mod}' already reached max 2 tasks"
                            elif is_kw and accepted_single_kwarg >= max_single_kwarg:
                                quota_err = f"Single-kwarg validation quota ({max_single_kwarg}) already filled"
                            elif rep.scoped_context_pattern and accepted_scoped_context >= max_scoped_context:
                                quota_err = f"Scoped-context pattern quota ({max_scoped_context}) already filled"
                            elif slots_left_after < needed_multi_after:
                                quota_err = (
                                    f"Insufficient remaining slots ({slots_left_after}) to reach "
                                    f"min {min_multi_feature} multi-feature/module tasks"
                                )
                            elif slots_left_after < needed_inter_after:
                                quota_err = (
                                    f"Insufficient remaining slots ({slots_left_after}) to reach "
                                    f"min {min_interactions} interaction-axis tasks"
                                )
                            if quota_err:
                                rep.accepted = False
                                rep.first_failing_gate = "PortfolioQuota"
                                rep.reject_reason = quota_err
                                _persist_rejection(run_dir / plan.plan_id, plan, rep, cfg, evidence_dir=target_evidence_dir)
                                guard_package_deletion(pkg_path, rid, evidence_dir=target_evidence_dir)
                                shutil.rmtree(pkg_path, ignore_errors=True)
                                task_reports[plan.plan_id] = rep.model_dump()
                                rejected_count += 1
                                rejected_tasks.append(plan.plan_id)
                                rejected_reasons[plan.plan_id] = quota_err
                                continue

                            task_reports[plan.plan_id] = rep.model_dump()
                            accepted_count += 1
                            accepted_tasks.append(plan.plan_id)
                            accepted_artifacts.append(new_item)
                            accepted_mod_counts[act_mod] = accepted_mod_counts.get(act_mod, 0) + 1
                            accepted_axes.add(act_axis)
                            if act_axis in INTERACTION_AXES:
                                accepted_interactions += 1
                            if is_kw:
                                accepted_single_kwarg += 1
                            if rep.scoped_context_pattern:
                                accepted_scoped_context += 1
                            if is_multi:
                                accepted_multi_feature += 1
                        else:
                            task_reports[plan.plan_id] = rep.model_dump()
                            rejected_count += 1
                            rejected_tasks.append(plan.plan_id)
                            rejected_reasons[plan.plan_id] = rep.reject_reason or "unknown"
                    except BudgetExceededError:
                        raise
                    except Exception as exc:
                        rejected_count += 1
                        rejected_tasks.append(plan.plan_id)
                        rejected_reasons[plan.plan_id] = f"Runtime error: {exc}"
                        task_reports[plan.plan_id] = ValidationReport(
                            task_id=plan.plan_id,
                            accepted=False,
                            first_failing_gate="Error",
                            reject_reason=str(exc),
                        ).model_dump()
                        console.print(f"  [red]✗ Task error ({exc}); see {log_path} for full traceback.[/red]")
                        log_f.write(f"\n[TRACEBACK {plan.plan_id}]\n{traceback.format_exc()}\n")
            except BudgetExceededError as e:
                console.print(f"\n[red bold]⚠ Budget Limit Reached:[/red bold] {escape(str(e))} (hint: raise budget in config.yaml)")

            distinctness = _check_distinctness_matrix(accepted_artifacts, cfg)
            update_manifest(target_packages_dir)

            # Copy accepted Harbor packages cleanly to samples/ (with cross-run overwrite guard)
            target_samples_dir.mkdir(parents=True, exist_ok=True)
            for tid in accepted_tasks:
                src_pkg = target_packages_dir / tid
                dst_pkg = target_samples_dir / tid
                if src_pkg.exists():
                    guard_package_write(target_samples_dir, tid, rid, evidence_dir=target_evidence_dir)
                    if dst_pkg.exists():
                        shutil.rmtree(dst_pkg, ignore_errors=True)
                    shutil.copytree(src_pkg, dst_pkg)
                    _write_owner(target_samples_dir, tid, rid)

            coverage_table = []
            for pl in planned_history:
                if pl.plan_id not in task_reports:
                    continue
                t_rep = task_reports[pl.plan_id]
                act_mod = t_rep.get("actual_module") or pl.module
                act_axis = t_rep.get("actual_axis") or pl.behaviour_axis
                act_partner = t_rep.get("actual_partner") if t_rep.get("actual_files_changed") else pl.interaction_partner
                audit_v = (t_rep.get("gates", {}).get("G7_audit") or {}).get("verdict", "")
                coverage_table.append({
                    "task_id": pl.plan_id,
                    "module": act_mod,
                    "behaviour_axis": act_axis,
                    "interaction_partner": act_partner,
                    "actual_files_changed": t_rep.get("actual_files_changed") or [],
                    "task_shape": t_rep.get("task_shape") or "",
                    "changes_multi_feature_or_module": bool(t_rep.get("changes_multi_feature_or_module", False)),
                    "difficulty_label": t_rep.get("difficulty_label") or "",
                    "audit_verdict": audit_v,
                    "accepted": pl.plan_id in accepted_tasks,
                    "status": "ACCEPTED" if pl.plan_id in accepted_tasks else f"REJECTED ({rejected_reasons.get(pl.plan_id, 'n/a')})",
                })
            ev_root = target_evidence_dir
            ev_root.mkdir(parents=True, exist_ok=True)
            (ev_root / "coverage_table.json").write_text(json.dumps(coverage_table, indent=2) + "\n", encoding="utf-8", newline="\n")
            (ev_root / "distinctness_matrix.json").write_text(json.dumps(distinctness, indent=2) + "\n", encoding="utf-8", newline="\n")

            wall_time = time.time() - start_time
            summary = ledger.summary()
            run_summary = {
                "run_id": rid,
                "replay": replay,
                "repo": cfg.repo.path,
                "base_commit": cfg.repo.base_ref,
                "n_targeted": n,
                "accepted": accepted_count,
                "rejected": rejected_count,
                "accepted_tasks": accepted_tasks,
                "rejected_tasks": rejected_tasks,
                "rejected_reasons": rejected_reasons,
                "coverage_table": coverage_table,
                "distinctness": distinctness,
                "packages_dir": str(target_packages_dir),
                "samples_dir": str(target_samples_dir),
                "wall_time_s": round(wall_time, 2),
                "total_calls": summary["total_calls"],
                "cache_hits": summary["cache_hits"],
                "total_input_tokens": summary["total_input_tokens"],
                "total_output_tokens": summary["total_output_tokens"],
                "total_tokens": summary["total_input_tokens"] + summary["total_output_tokens"],
                "estimated_cost_usd": summary["estimated_cost_usd"],
            }
            (run_dir / "run_summary.json").write_text(json.dumps(run_summary, indent=2), encoding="utf-8", newline="\n")

            console.print("\n")
            console.print(render_run_summary_table(task_reports, rid))
            cost_label = (
                "Cost: replayed from cache, no API cost"
                if replay
                else f"Est. cost: ${summary['estimated_cost_usd']:.4f}"
            )
            console.print(
                f"  Accepted: [green bold]{accepted_count}/{n}[/green bold] | "
                f"Rejected: [red bold]{rejected_count}[/red bold] | "
                f"Tokens: {run_summary['total_tokens']:,} | "
                f"{cost_label} | "
                f"Cache hits: {summary['cache_hits']}/{summary['total_calls']} | "
                f"Wall time: {wall_time:.1f}s"
            )
            if rejected_reasons:
                log_f.write("\nRejection reasons:\n")
                console.print("  Rejection reasons:")
                for rtid, rmsg in rejected_reasons.items():
                    console.print(f"    - [yellow]{rtid}[/yellow]: {escape(str(rmsg))}")
                    log_f.write(f"  - {rtid}: {rmsg}\n")

            # Write detailed mutant operators & gate log to run.log
            log_f.write("\nDetailed Gate / Mutant Operators Summary:\n")
            for tid, rep in task_reports.items():
                g6 = rep.get("gates", {}).get("G6", {})
                ops = g6.get("operators") or []
                audit = rep.get("gates", {}).get("G7_audit", {})
                log_f.write(
                    f"  {tid}: accepted={rep.get('accepted')} repairs={rep.get('repairs')} "
                    f"shape={rep.get('task_shape')} files={rep.get('actual_files_changed')} "
                    f"label={rep.get('difficulty_label') or '-'} audit={audit.get('verdict') or '-'} ops={ops}\n"
                )

            if accepted_count < n:
                console.print(f"\n[red bold]✗ Only {accepted_count}/{n} tasks accepted. Exiting with code 1.[/red bold]")
                raise typer.Exit(code=1)
        finally:
            sys.stdout = orig_stdout
            sys.stderr = orig_stderr


# ── verify ─────────────────────────────────────────────────────────────────

@app.command()
def verify(
    package_path: Path = typer.Argument(..., help="Path to a Harbor task package folder or parent directory (e.g. samples/)"),
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    quick: bool = typer.Option(False, "--quick", help="Skip 3-run determinism check (1 run only)"),
    native: bool = typer.Option(False, "--native", help="Verify natively instead of in Docker (runs the package's patch and tests on this machine)"),
) -> None:
    """Clean-room re-validation of one Harbor task package or all packages inside a directory."""
    from rich.table import Table
    from factory.verify import verify_package

    cfg = _load(config)
    if not package_path.exists():
        console.print(f"[red]✗ Package path does not exist: {package_path}[/red]")
        raise typer.Exit(code=1)

    if (package_path / "task.toml").exists():
        targets = [package_path]
    else:
        targets = sorted(
            d for d in package_path.iterdir()
            if d.is_dir() and not d.name.startswith("_") and (d / "task.toml").exists()
        )
        if not targets:
            console.print(f"[red]✗ No Harbor task packages (containing task.toml) found in {package_path}[/red]")
            raise typer.Exit(code=1)

    results = []
    for pkg_dir in targets:
        res = verify_package(pkg_dir, cfg, native=native, check_determinism=not quick)
        results.append(res)

    if len(targets) > 1:
        tbl = Table(title=f"Verification Summary ({len(results)} packages)")
        tbl.add_column("Task", style="bold")
        tbl.add_column("Mode")
        tbl.add_column("Structure")
        tbl.add_column("Checks")
        tbl.add_column("Result")
        for r in results:
            mode = "Harbor Docker" if r.container_verified else "Native Git"
            struct_s = "[green]✓[/green]" if r.structural_check else "[red]✗[/red]"
            chk_s = "nop=0.0, oracle=1.0" if (r.container_verified and r.passed) else (
                f"G1={'✓' if r.g1_passed else '✗'} G2={'✓' if r.g2_passed else '✗'} G3={'✓' if r.g3_passed else '✗'}"
            )
            res_s = "[green bold]PASS[/green bold]" if r.passed else "[red bold]FAIL[/red bold]"
            tbl.add_row(r.task_id, mode, struct_s, chk_s, res_s)
        console.print("\n")
        console.print(tbl)

    failed = [r for r in results if not r.passed]
    if failed:
        names = ", ".join(r.task_id for r in failed)
        console.print(f"[red bold]✗ Verification failed for: {names}[/red bold]")
        raise typer.Exit(code=1)


# ── report ─────────────────────────────────────────────────────────────────

@app.command()
def report(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    raw_json: bool = typer.Option(False, "--json", help="Print full raw run_summary.json files"),
) -> None:
    """Aggregate real metrics from run logs and committed evidence. Never fabricates numbers."""
    from rich import box
    from rich.table import Table

    cfg = _load(config)
    runs_dir = Path(cfg.output.runs_dir)
    summary_files: list[tuple[str, Path]] = []
    if runs_dir.exists():
        for sf in sorted(runs_dir.glob("*/run_summary.json")):
            summary_files.append(("local", sf))
    ev_runs = Path("evidence/runs")
    if ev_runs.exists():
        for sf in sorted(ev_runs.glob("*/run_summary.json")):
            summary_files.append(("evidence", sf))
        for sf in sorted(ev_runs.glob("*/run/run_summary.json")):
            summary_files.append(("evidence", sf))

    console.print(f"[bold]tessera report[/bold] — {len(summary_files)} recorded run summary file(s)")
    if not summary_files:
        console.print("[yellow]No run summaries found in runs/ or evidence/runs/.[/yellow]")
        raise typer.Exit(code=0)

    if raw_json:
        for _, sf in summary_files:
            console.print(f"\n[cyan]{sf}[/cyan]")
            console.print(sf.read_text(encoding="utf-8"))
        return

    tbl = Table(title="Tessera Run Summaries (Real Recorded Data)", box=box.SIMPLE_HEAD, padding=(0, 1))
    tbl.add_column("Src", style="dim", no_wrap=True)
    tbl.add_column("Run ID", style="bold", overflow="fold", min_width=19)
    tbl.add_column("Acc/Rej", no_wrap=True)
    tbl.add_column("Dist", no_wrap=True)
    tbl.add_column("Tokens", no_wrap=True)
    tbl.add_column("Est.Cost", no_wrap=True)
    tbl.add_column("Time", no_wrap=True)
    for src, sf in summary_files:
        d = json.loads(sf.read_text(encoding="utf-8"))
        dist = "5x5 ✓" if (d.get("distinctness") or {}).get("distinct") else "-"
        cost_val = float(d.get("estimated_cost_usd", 0.0))
        cost_s = "replayed" if d.get("replay") else f"${cost_val:.4f}"
        src_s = "evid" if src == "evidence" else src
        tbl.add_row(
            src_s,
            str(d.get("run_id", sf.parent.name)),
            f"{d.get('accepted', 0)}/{d.get('n_targeted', 0)} (r{d.get('rejected', 0)})",
            dist,
            f"{int(d.get('total_tokens', 0)):,}",
            cost_s,
            f"{float(d.get('wall_time_s', 0.0)):.0f}s",
        )
    console.print(tbl)

    # Also summarize per-task evidence reports if present
    ev_reports = sorted(Path("evidence").glob("task_*/validation_report.json"))
    if ev_reports:
        t_tbl = Table(title="Committed Sample Evidence (`evidence/task_*/`)", box=box.SIMPLE_HEAD, padding=(0, 1))
        t_tbl.add_column("Task ID", style="bold", overflow="fold")
        t_tbl.add_column("Shape", overflow="fold")
        t_tbl.add_column("G6 Mutants", overflow="fold")
        t_tbl.add_column("Nop/Ora", no_wrap=True)
        t_tbl.add_column("Solver / Status", overflow="fold")
        for vp in ev_reports:
            d = json.loads(vp.read_text(encoding="utf-8"))
            tid = d["task_id"]
            g6 = (d.get("gates") or {}).get("G6") or {}
            harbor = (d.get("gates") or {}).get("Harbor_official") or {}
            nop_r = (harbor.get("nop") or {}).get("reward", "-")
            ora_r = (harbor.get("oracle") or {}).get("reward", "-")
            g7 = (d.get("gates") or {}).get("G7_solver") or {}
            mut_s = f"{g6.get('killed', 0)}/{g6.get('mutants', 0)} ({float(g6.get('kill_rate', 0.0)):.0%})"
            solv_s = d.get("difficulty_label") or ("1.0 (solved)" if g7.get("solved") else str(g7.get("notes", "-")))
            t_tbl.add_row(tid, str(d.get("task_shape", "-")), mut_s, f"{nop_r} / {ora_r}", solv_s)
        console.print(t_tbl)


# ── demo ───────────────────────────────────────────────────────────────────

@app.command()
def demo(
    replay: bool = typer.Option(False, "--replay", help="Replay a real cached task offline (task_001)"),
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    output_dir: str = typer.Option("", "--output-dir", "-o", help="Output directory (default: a new jobs/demo_replay_<time> folder)"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show verbose logs"),
) -> None:
    """Demo command (`--replay` runs task_001 offline at $0; live runs generate 1 task)."""
    output_dir = output_dir or timestamped_dir("jobs/demo_replay")
    run(
        n=1,
        run_id="",
        config=config,
        replay=replay,
        cache_dir="",
        output_dir=output_dir,
        verbose=verbose,
        unsafe_native=False,
    )


# ── ui ─────────────────────────────────────────────────────────────────────

@app.command()
def ui(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
) -> None:
    """Interactive menu (also opened by bare `tessera`): setup, results, accepted and rejected tasks, tests, verify, replay, generate."""
    from factory.ui import main

    resolved = _resolve_config_path(config)
    main(load_config(resolved), resolved)


# ── entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
