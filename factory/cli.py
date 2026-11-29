"""Tessera CLI — `tessera` and `tess` entry points.

No repo names, paths, or language assumptions here — all driven by config.yaml.
Supports resumable runs, `--replay` mode via committed LLM cache, and full G1–G7 + N1 + Harbor validation.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from factory.config import FactoryConfig, load_config

app = typer.Typer(
    name="tessera",
    help=(
        "Tessera — turn a codebase into validated coding tasks for evaluating AI.\n\n"
        "Only ships tasks that pass proof (G1–G7, N1, and Harbor nop/oracle)."
    ),
    no_args_is_help=True,
)
console = Console()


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
        dp = _run_container_cmd("docker ps --format '{{.ID}}' >/dev/null && docker image inspect " + cfg.repo.docker_image + " >/dev/null 2>&1", timeout_s=15.0)
        docker_daemon = _run_container_cmd("docker info >/dev/null 2>&1", timeout_s=15.0).returncode == 0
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
        "Start Docker Desktop / WSL2 Docker and build the pinned target image",
    ))

    # 4. Harbor 0.25.x on PATH
    try:
        hp = _run_container_cmd('export PATH="$HOME/.local/bin:$PATH" && harbor --version', timeout_s=15.0)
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
        'Install in WSL2/Linux: pip install "harbor==0.25.*" or uv tool install harbor==0.25.0',
    ))

    # 5. Env vars (never print key values!)
    provider = os.environ.get(cfg.llm.provider_env, "")
    llm_model = os.environ.get(cfg.llm.model_env, "")
    solver_model = os.environ.get(cfg.gates.solver_model_env, "")
    key_candidates = [cfg.llm.key_env, "OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "LLM_API_KEY"]
    found_key = next((k for k in key_candidates if os.environ.get(k)), "")
    env_ok = bool(provider and llm_model and solver_model and found_key and llm_model != solver_model)
    env_detail = (
        f"provider={provider or '?'}, LLM_MODEL={llm_model or '?'}, "
        f"LLM_SOLVER_MODEL={solver_model or '?'}, key={found_key or 'MISSING'}"
        + (f" (len={len(os.environ[found_key])})" if found_key else "")
    )
    checks.append((
        "Env vars (.env)",
        env_ok,
        env_detail,
        "Set LLM_PROVIDER, LLM_MODEL, LLM_SOLVER_MODEL (distinct), and API key in .env",
    ))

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


def _format_task_row(task_id: str, rep: dict[str, Any]) -> tuple[str, str, str, str, str, str, str, str]:
    """Extract compact Rich summary columns from one task's validation_report."""
    gates = rep.get("gates", {})
    gate_marks: list[str] = []
    for short, key in [
        ("P", "Precheck_patch"),
        ("B", "Precheck_base_ratio"),
        ("G1", "G1"),
        ("G2", "G2"),
        ("G3", "G3"),
        ("G4", "G4"),
        ("G5", "G5"),
        ("G6", "G6"),
        ("H", "Harbor_official"),
        ("N1", "N1_upstream_novelty"),
        ("G7", "G7_solver"),
    ]:
        if key not in gates:
            continue
        ok = bool(gates[key].get("passed"))
        gate_marks.append(f"[green]{short}✓[/green]" if ok else f"[red]{short}✗[/red]")

    harbor = gates.get("Harbor_official", {})
    nop_r = str((harbor.get("nop") or {}).get("reward", "-"))
    ora_r = str((harbor.get("oracle") or {}).get("reward", "-"))

    g6 = gates.get("G6", {})
    if g6:
        raw_ops = g6.get("operators") or [
            o["id"].split("_", 1)[1]
            for o in (g6.get("evidence") or {}).get("outcomes", [])
            if isinstance(o, dict) and "_" in str(o.get("id", ""))
        ]
        ops = ",".join(sorted(set(raw_ops))[:3]) or "none"
        mut_str = f"{g6.get('killed', 0)}/{g6.get('mutants', 0)} ({ops})"
    else:
        mut_str = "-"

    g7 = gates.get("G7_solver", {})
    if g7:
        g7_str = f"{'✓' if g7.get('solved') else '✗'} ({g7.get('attempts', 0)} att)"
    else:
        g7_str = "-"

    run_meta = rep.get("run", {})
    cost_str = f"${float(run_meta.get('task_estimated_cost_usd', 0.0)):.4f}" if run_meta else "-"
    time_str = f"{float(run_meta.get('wall_time_s', 0.0)):.1f}s" if run_meta else "-"
    status = "[green]ACCEPTED[/green]" if rep.get("accepted") else f"[red]REJECTED ({rep.get('first_failing_gate', '?')})[/red]"
    return (task_id, status, " ".join(gate_marks) or "-", nop_r, ora_r, mut_str, g7_str, f"{cost_str} / {time_str}")


# ── run ────────────────────────────────────────────────────────────────────

@app.command()
def run(
    n: int = typer.Option(5, "-n", help="Target number of accepted tasks"),
    run_id: str = typer.Option("", "--run-id", help="Resume an existing run id"),
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    replay: bool = typer.Option(False, "--replay", help="Replay deterministically from cached LLM responses without API keys"),
    cache_dir: str = typer.Option("", "--cache-dir", help="Override LLM disk cache directory (useful with --replay)"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show temp worktree paths and raw LLM debug lines"),
) -> None:
    """Plan, generate, validate (G1–G7, N1, Harbor nop/oracle), and package N accepted tasks."""
    import sys
    import time
    import traceback
    from datetime import datetime
    from rich.table import Table
    from factory.generator import BudgetExceededError, generate_and_validate_task
    from factory.llm import UsageLedger
    from factory.packager import update_manifest
    from factory.planner import build_coverage_grid
    from factory.repo import build_symbol_repo_map, capture_baseline_pass_to_pass, run_tests

    if replay:
        os.environ["TESSERA_REPLAY"] = "1"
        console.print("[bold yellow]REPLAY MODE ENABLED (TESSERA_REPLAY=1): reading cached LLM responses only[/bold yellow]")
    if verbose:
        os.environ["TESSERA_VERBOSE"] = "1"
    else:
        os.environ.pop("TESSERA_VERBOSE", None)

    start_time = time.time()
    cfg = _load(config)
    if cache_dir:
        cfg.output.cache_dir = cache_dir

    rid = run_id or datetime.now().strftime("%Y-%m-%d__%H-%M-%S")
    run_dir = Path(cfg.output.runs_dir) / rid
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "run.log"

    orig_stdout, orig_stderr = sys.stdout, sys.stderr
    with open(log_path, "a", encoding="utf-8") as log_f:
        sys.stdout = _TeeStream(orig_stdout, log_f)
        sys.stderr = _TeeStream(orig_stderr, log_f)
        try:
            console.print(f"\n[bold]tessera run[/bold] — run_id: [cyan]{rid}[/cyan] (target accepted: {n})")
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
                console.print(f"[red bold]✗ Baseline failed ({baseline.n_failed} failed). Hint: run 'tessera doctor' or check target_repo.[/red bold]")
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

            # 2. Build or load repo map
            console.print("\n[bold]2. Mapping repository symbols...[/bold]")
            repo_map = build_symbol_repo_map(Path(cfg.repo.path))
            console.print(f"  [green]✓ Mapped {len(repo_map)} files[/green]")

            # 3. Planning: Coverage Grid
            grid_file = run_dir / "coverage_grid.json"
            if grid_file.exists():
                console.print(f"  [cyan]Resuming grid from {grid_file.name}[/cyan]")
                from factory.schemas import CoverageGrid
                grid = CoverageGrid.model_validate_json(grid_file.read_text(encoding="utf-8"))
            else:
                console.print("\n[bold]3. Generating grounded coverage grid...[/bold]")
                plan_count = min(max(n, getattr(cfg.generation, "max_candidates", n)), n * 2 + 2) if n >= 3 else n
                grid = build_coverage_grid(repo_map, cfg, n_tasks=plan_count, ledger=ledger)
                grid_file.write_text(grid.model_dump_json(indent=2), encoding="utf-8", newline="\n")

            # 4. Generation and validation loop
            console.print(f"\n[bold]4. Running candidate tasks (target {n} accepted)...[/bold]")
            accepted_count = 0
            rejected_count = 0
            accepted_tasks: list[str] = []
            rejected_tasks: list[str] = []
            rejected_reasons: dict[str, str] = {}
            accepted_artifacts: list[tuple[str, Path, Path]] = []
            task_reports: dict[str, dict[str, Any]] = {}

            try:
                for idx, plan in enumerate(grid.plans, 1):
                    if accepted_count >= n:
                        break
                    console.print(f"\n[bold cyan]── Candidate {idx}/{len(grid.plans)}: {plan.plan_id} — {plan.title} ──[/bold cyan]")
                    try:
                        accepted, pkg_path, rep = generate_and_validate_task(
                            plan=plan,
                            cfg=cfg,
                            run_id=rid,
                            baseline=baseline,
                            ledger=ledger,
                            pass_to_pass=pass_to_pass,
                        )
                        task_reports[plan.plan_id] = rep.model_dump()
                        if accepted and pkg_path is not None:
                            accepted_count += 1
                            accepted_tasks.append(plan.plan_id)
                            test_files = list((pkg_path / "tests" / "feature").glob("test_*.py"))
                            if test_files:
                                accepted_artifacts.append((plan.plan_id, pkg_path / "solution" / "reference.patch", test_files[0]))
                        else:
                            rejected_count += 1
                            rejected_tasks.append(plan.plan_id)
                            rejected_reasons[plan.plan_id] = rep.reject_reason or "unknown"
                    except BudgetExceededError:
                        raise
                    except Exception as exc:
                        rejected_count += 1
                        rejected_tasks.append(plan.plan_id)
                        rejected_reasons[plan.plan_id] = f"Runtime error: {exc}"
                        console.print(f"  [red]✗ Task error ({exc}); see {log_path} for full traceback.[/red]")
                        log_f.write(f"\n[TRACEBACK {plan.plan_id}]\n{traceback.format_exc()}\n")
            except BudgetExceededError as e:
                console.print(f"\n[red bold]⚠ Budget Limit Reached:[/red bold] {e} (hint: raise budget in config.yaml)")

            distinctness = _check_distinctness_matrix(accepted_artifacts, cfg)
            update_manifest(cfg.output.packages_dir)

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
                "distinctness": distinctness,
                "wall_time_s": round(wall_time, 2),
                "total_calls": summary["total_calls"],
                "cache_hits": summary["cache_hits"],
                "total_input_tokens": summary["total_input_tokens"],
                "total_output_tokens": summary["total_output_tokens"],
                "total_tokens": summary["total_input_tokens"] + summary["total_output_tokens"],
                "estimated_cost_usd": summary["estimated_cost_usd"],
            }
            (run_dir / "run_summary.json").write_text(json.dumps(run_summary, indent=2), encoding="utf-8", newline="\n")

            tbl = Table(title=f"Tessera Run Summary ({rid})")
            tbl.add_column("Task", no_wrap=True)
            for col in ("Outcome", "Gates", "Nop", "Oracle", "Mutants (ops)", "Solver", "Cost / Time"):
                tbl.add_column(col)
            for tid, rep in task_reports.items():
                tbl.add_row(*_format_task_row(tid, rep))
            console.print("\n")
            console.print(tbl)

            console.print(
                f"  Accepted: [green bold]{accepted_count}/{n}[/green bold] | "
                f"Rejected: [red bold]{rejected_count}[/red bold] | "
                f"Tokens: {run_summary['total_tokens']:,} | "
                f"Est. cost: ${summary['estimated_cost_usd']:.4f} | "
                f"Cache hits: {summary['cache_hits']}/{summary['total_calls']} | "
                f"Wall time: {wall_time:.1f}s"
            )
            if rejected_reasons:
                console.print("  Rejection reasons:")
                for rtid, rmsg in rejected_reasons.items():
                    console.print(f"    - [yellow]{rtid}[/yellow]: {rmsg}")

            if accepted_count < n:
                console.print(f"\n[red bold]✗ Only {accepted_count}/{n} tasks accepted. Exiting with code 1.[/red bold]")
                raise typer.Exit(code=1)
        finally:
            sys.stdout = orig_stdout
            sys.stderr = orig_stderr


# ── verify ─────────────────────────────────────────────────────────────────

@app.command()
def verify(
    package_path: Path = typer.Argument(..., help="Path to a Harbor task package folder"),
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    quick: bool = typer.Option(False, "--quick", help="Skip 3-run determinism check (1 run only)"),
    native: bool = typer.Option(False, "--native", help="Run native verification instead of container verification"),
) -> None:
    """Clean-room re-validation of one Harbor task package (G1–G4 / Harbor)."""
    cfg = _load(config)
    if not package_path.exists():
        console.print(f"[red]✗ Package path does not exist: {package_path}[/red]")
        raise typer.Exit(code=1)

    from factory.verify import verify_package

    res = verify_package(package_path, cfg, native=native, check_determinism=not quick)
    if not res.passed:
        console.print(f"[red bold]✗ Verification failed for {package_path.name}[/red bold]")
        raise typer.Exit(code=1)


# ── report ─────────────────────────────────────────────────────────────────

@app.command()
def report(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
) -> None:
    """Aggregate real metrics from run logs. Never fabricates numbers."""
    cfg = _load(config)
    runs_dir = Path(cfg.output.runs_dir)
    console.print(f"[bold]tessera report[/bold] — scanning {runs_dir}")
    if not runs_dir.exists():
        console.print("[yellow]No runs directory yet — run 'tessera run' first.[/yellow]")
        raise typer.Exit(code=0)
    for summary_file in sorted(runs_dir.glob("*/run_summary.json")):
        console.print(f"\n[cyan]{summary_file}[/cyan]")
        console.print(summary_file.read_text(encoding="utf-8"))


# ── demo ───────────────────────────────────────────────────────────────────

@app.command()
def demo(
    replay: bool = typer.Option(False, "--replay", help="Replay a real cached run (clearly labelled)"),
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config.yaml"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show verbose logs"),
) -> None:
    """Live generate+validate demo (`tessera run -n 2`)."""
    run(n=2, run_id="", config=config, replay=replay, cache_dir="", verbose=verbose)


# ── entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
