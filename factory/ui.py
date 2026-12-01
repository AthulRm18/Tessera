"""Lightweight interactive terminal UI for Tessera (`tessera ui`).

Plain Rich output plus line input: no full-screen mode, no raw keys, no extra dependencies.
Every action runs an existing `tessera` command as a subprocess with a timeout, and the
sample browser only reads committed files (packages and their recorded validation reports).
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console, Group
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text

from factory.config import FactoryConfig

ACCENT = "#6D5BFF"  # Tessera mark colour (assets/tessera-mark.svg)
EVIDENCE_DIR = Path("evidence")
DEFAULT_CONFIG = "config.yaml"
DETAIL_MAX = 64

GATE_LABELS = {
    "G1": "G1 apply",
    "G5": "G5 traceability",
    "G2": "G2 fail→pass",
    "G3": "G3 regressions",
    "G4": "G4 determinism",
    "G6": "G6 mutation",
    "Harbor_official": "Harbor",
    "N1_upstream_novelty": "N1 novelty",
    "G7_solver": "G7 blind solver",
    "G7_audit": "G7 audit",
    "G7_solver_post_audit": "G7 after audit",
}

Ask = Callable[[str], str]


@dataclass(frozen=True)
class Action:
    key: str
    label: str
    needs: str
    args: tuple[str, ...]
    timeout_s: float


def build_actions(cfg: FactoryConfig) -> tuple[Action, ...]:
    """Menu entries; an empty args tuple means the in-process sample browser."""
    return (
        Action("1", "Check my setup", "nothing", ("doctor",), 300),
        Action("2", "View recorded results", "nothing", ("report",), 120),
        Action("3", "Browse sample tasks", "nothing", (), 0),
        Action("4", "Verify samples (nop / oracle)", "Docker, Harbor", ("verify", cfg.output.samples_dir), 3600),
        Action(
            "5",
            "Replay task_001 offline ($0)",
            "Docker, Harbor, target_repo",
            ("run", "-n", "1", "--replay", "-o", "jobs/demo_replay"),
            3600,
        ),
    )


def command_text(action: Action, config_path: str) -> str:
    """The equivalent shell command, shown so judges can rerun it by hand."""
    extra = "" if config_path == DEFAULT_CONFIG else f" --config {config_path}"
    return f"uv run tessera {' '.join(action.args)}{extra}"


# ── rendering ──────────────────────────────────────────────────────────────


def render_header(cfg: FactoryConfig, n_samples: int) -> Panel:
    title = Text.assemble(("◆ ", ACCENT), ("Tessera", "bold"), ("  coding task factory", "dim"))
    meta = Text(f"repo {cfg.repo.path} @ {cfg.repo.base_ref[:12]} · {n_samples} sample tasks", style="dim")
    hint = Text("type a number and press Enter · q to quit", style="dim italic")
    return Panel(Group(title, Text(), meta, hint), box=box.ROUNDED, border_style=ACCENT, expand=False, padding=(0, 2))


def render_menu(actions: tuple[Action, ...]) -> Text:
    menu = Text()
    for a in actions:
        menu.append(f"  {a.key}  ", style=f"bold {ACCENT}")
        menu.append(f"{a.label:<34}")
        menu.append(f"needs {a.needs}\n", style="dim")
    menu.append("  q  ", style=f"bold {ACCENT}")
    menu.append("Quit")
    return menu


def _result_line(ok: bool, message: str) -> Text:
    return Text.assemble(("  ⎿  ", "dim"), ("✓ " if ok else "✗ ", "green" if ok else "red"), message)


def _short(value: Any) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= DETAIL_MAX else text[: DETAIL_MAX - 1] + "…"


def _gate_detail(name: str, gate: dict[str, Any]) -> str:
    if name == "G6":
        return f"{gate.get('killed', 0)}/{gate.get('mutants', 0)} mutants caught"
    if name == "Harbor_official":
        nop = (gate.get("nop") or {}).get("reward", "-")
        oracle = (gate.get("oracle") or {}).get("reward", "-")
        return f"nop {nop} · oracle {oracle}"
    if name.startswith("G7_solver"):
        return _short(gate.get("notes"))
    if name == "G7_audit":
        return _short(gate.get("verdict"))
    evidence = gate.get("evidence")
    return _short(evidence) if isinstance(evidence, str) else ""


def _gate_rows(gates: dict[str, Any]) -> list[tuple[str, bool | None, str]]:
    prechecks = [g for k, g in gates.items() if k.startswith("Precheck_")]
    rows: list[tuple[str, bool | None, str]] = []
    if prechecks:
        ok = all(g.get("passed") is not False for g in prechecks)
        rows.append(("Prechecks", ok, f"{len(prechecks)} early checks"))
    for name, gate in gates.items():
        if name in GATE_LABELS and isinstance(gate, dict):
            rows.append((GATE_LABELS[name], gate.get("passed"), _gate_detail(name, gate)))
    return rows


def render_task(task_id: str, report: dict[str, Any] | None, evidence_dir: Path = EVIDENCE_DIR) -> Text:
    """Gate tree for one task, built only from its recorded validation_report.json."""
    out = Text.assemble(("● ", ACCENT), (task_id, "bold"))
    if report is None:
        out.append("\n  ⎿  no recorded validation report in evidence/", style="yellow")
        return out
    accepted = bool(report.get("accepted"))
    out.append("  accepted" if accepted else "  rejected", style="green" if accepted else "red")
    if report.get("difficulty_label"):
        out.append(f" · {report['difficulty_label']}", style="dim")
    rows = _gate_rows(report.get("gates") or {})
    for i, (label, passed, detail) in enumerate(rows):
        branch = "└" if i == len(rows) - 1 else "├"
        mark, style = ("✓", "green") if passed is True else (("✗", "red") if passed is False else ("·", "dim"))
        out.append(f"\n  {branch} {label:<17}", style="dim")
        out.append(f"{mark} ", style=style)
        out.append(detail)
    note = evidence_dir / task_id / "POST_AUDIT_NOTE.md"
    if note.exists():
        out.append(f"\n  ⚠ edited after this report; see {note.as_posix()}", style="yellow")
    return out


# ── data ───────────────────────────────────────────────────────────────────


def list_samples(cfg: FactoryConfig) -> list[Path]:
    root = Path(cfg.output.samples_dir)
    if not root.is_dir():
        return []
    return sorted(d for d in root.iterdir() if d.is_dir() and not d.name.startswith("_") and (d / "task.toml").exists())


def load_report(task_id: str, evidence_dir: Path = EVIDENCE_DIR) -> dict[str, Any] | None:
    path = evidence_dir / task_id / "validation_report.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ── actions ────────────────────────────────────────────────────────────────


def run_action(console: Console, action: Action, config_path: str) -> int:
    """Run one tessera command in a child process; failures return to the menu."""
    console.print(Text.assemble(("● ", ACCENT), (command_text(action, config_path), "bold")))
    argv = [sys.executable, "-m", "factory.cli", *action.args, "--config", config_path]
    try:
        code = subprocess.run(argv, timeout=action.timeout_s, check=False).returncode
    except subprocess.TimeoutExpired:
        console.print(_result_line(False, f"timed out after {action.timeout_s:.0f}s"))
        return 124
    except KeyboardInterrupt:
        console.print(_result_line(False, "stopped with Ctrl+C"))
        return 130
    console.print(_result_line(code == 0, "done" if code == 0 else f"exited with code {code}"))
    return code


def show_task(console: Console, pkg: Path, ask: Ask) -> None:
    console.print(render_task(pkg.name, load_report(pkg.name)))
    while True:
        choice = ask("i instructions · d reference diff · b back")
        if choice == "i":
            console.print(Markdown((pkg / "instruction.md").read_text(encoding="utf-8")))
        elif choice == "d":
            patch = (pkg / "solution" / "reference.patch").read_text(encoding="utf-8")
            console.print(Syntax(patch, "diff", theme="ansi_dark", word_wrap=True))
        elif choice in ("b", ""):
            return


def browse_samples(console: Console, cfg: FactoryConfig, ask: Ask) -> None:
    samples = list_samples(cfg)
    if not samples:
        console.print(_result_line(False, f"no task packages in {cfg.output.samples_dir}/"))
        return
    while True:
        console.print()
        for i, pkg in enumerate(samples, 1):
            report = load_report(pkg.name)
            status = "no report" if report is None else ("accepted" if report.get("accepted") else "rejected")
            console.print(Text.assemble((f"  {i}  ", f"bold {ACCENT}"), f"{pkg.name:<36}", (status, "dim")))
        choice = ask("task number · b back")
        if choice in ("b", ""):
            return
        if choice.isdigit() and 1 <= int(choice) <= len(samples):
            show_task(console, samples[int(choice) - 1], ask)
        else:
            console.print("  ⎿  unknown choice", style="dim")


# ── entry ──────────────────────────────────────────────────────────────────


def main(
    cfg: FactoryConfig,
    config_path: str,
    console: Console | None = None,
    interactive: bool | None = None,
) -> None:
    console = console or Console()
    actions = build_actions(cfg)
    if interactive is None:
        interactive = sys.stdin.isatty() and console.is_terminal
    console.print(render_header(cfg, len(list_samples(cfg))))

    if not interactive:
        console.print("No interactive terminal. The same actions as commands:")
        for a in actions:
            if a.args:
                console.print(f"  {command_text(a, config_path)}")
        return

    def ask(hint: str) -> str:
        return console.input(Text.assemble(("› ", f"bold {ACCENT}"), (hint, "dim"), " ")).strip().lower()

    try:
        while True:
            console.print()
            console.print(render_menu(actions))
            choice = ask("choose")
            if choice in ("q", "quit", "exit"):
                return
            action = next((a for a in actions if a.key == choice), None)
            if action is None:
                console.print("  ⎿  unknown choice", style="dim")
            elif action.args:
                run_action(console, action, config_path)
            else:
                browse_samples(console, cfg, ask)
    except (EOFError, KeyboardInterrupt):
        console.print()
