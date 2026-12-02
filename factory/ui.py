"""Lightweight interactive terminal UI for Tessera (`tessera ui`).

The layout borrows from Claude Code's terminal components (header, slash menu, prompt,
tool call, todo list, diff, permission box) in Tessera's own colours. It stays light:
plain Rich output and line input, no full-screen mode, no raw keys, no animation and
no extra dependencies. Every action runs an existing `tessera` (or `pytest`) command as a
subprocess with a timeout, and everything else only reads committed files.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from importlib import metadata
from pathlib import Path
from typing import Any

from rich import box
from rich.align import Align
from rich.console import Console, Group, RenderableType
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from factory.cli import timestamped_dir
from factory.config import FactoryConfig

# Palette: Tessera pink and warm neutrals (assets/brand.json) in place of Claude's terracotta.
ACCENT = "#FF3D7F"
ACCENT_SOFT = "#FF8AB0"
TINT = "#F8E0E8"
DIVIDER = "#5C2A3E"
PAPER = "#F8F6F6"
FG = "#ECE6E8"
GRAY = "#918A8C"
MUTED = "#5E575A"
RULE = "#6E6669"
USER_BG = "on #3a3a3a"
OK = "#87d787"
BAD = "#ff5f57"
ADD_BG = "on #12301d"
DEL_BG = "on #3a1820"

EVIDENCE_DIR = Path("evidence")
DEFAULT_CONFIG = "config.yaml"
NARROW = 72
DETAIL_MAX = 60
MAX_NEW_TASKS = 10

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
    slash: str
    label: str
    needs: str
    args: tuple[str, ...]
    timeout_s: float
    confirm: str = ""
    program: str = "tessera"
    ask_count: bool = False


def build_actions(cfg: FactoryConfig) -> tuple[Action, ...]:
    """Menu entries; an empty args tuple means an in-process browser (see BROWSERS)."""
    return (
        Action("1", "/setup", "Check my setup", "", ("doctor",), 300),
        Action("2", "/results", "View recorded results", "", ("report",), 120),
        Action("3", "/samples", "Browse sample tasks", "", (), 0),
        Action("4", "/rejected", "Browse rejected tasks", "", (), 0),
        Action("5", "/tests", "Run Tessera's own tests", "", ("tests/", "-q"), 1800, program="pytest"),
        Action(
            "6",
            "/verify",
            "Verify samples (nop / oracle)",
            "Docker, Harbor",
            ("verify", cfg.output.samples_dir),
            3600,
            "Runs every sample in clean Docker containers. "
            "The recorded clean-container check took about 8 minutes for all 5.",
        ),
        Action(
            "7",
            "/replay",
            "Replay task_001 offline ($0)",
            "Docker, Harbor",
            ("run", "-n", "1", "--replay", "-o", "jobs/demo_replay"),
            3600,
            "Runs the full gate sequence for task_001 from the bundled LLM cache. No API key or cost.",
        ),
        Action(
            "8",
            "/generate",
            "Generate new tasks (live)",
            "API key, Docker, Harbor",
            ("run", "-n", "1", "-o", "jobs/ui_batch"),
            14400,
            "Calls your LLM provider with the key in .env, so it costs money: our 5-task batch cost "
            "about $0.98 and took 45 minutes. Check the key first with /setup or `uv run tessera doctor --live`.",
            ask_count=True,
        ),
    )


def with_task_count(action: Action, n: int) -> Action:
    """Copy of a generate action with its `-n` value set to n."""
    args = list(action.args)
    args[args.index("-n") + 1] = str(n)
    return replace(action, args=tuple(args))


def with_fresh_output(action: Action) -> Action:
    """Copy of an action whose `-o` folder gets the current time, so running it again never
    collides with the tasks an earlier run left there."""
    args = list(action.args)
    if "-o" not in args:
        return action
    i = args.index("-o") + 1
    args[i] = timestamped_dir(args[i])
    return replace(action, args=tuple(args))


def find_action(actions: tuple[Action, ...], choice: str) -> Action | None:
    """Match a number, a full slash name, or an unambiguous slash prefix such as `/ver`."""
    for a in actions:
        if choice in (a.key, a.slash, a.slash.lstrip("/")):
            return a
    if choice.startswith("/") and len(choice) > 1:
        matches = [a for a in actions if a.slash.startswith(choice)]
        if len(matches) == 1:
            return matches[0]
    return None


def command_text(action: Action, config_path: str) -> str:
    """The equivalent shell command, shown so judges can rerun it by hand."""
    extra = "" if config_path == DEFAULT_CONFIG or action.program != "tessera" else f" --config {config_path}"
    return f"uv run {action.program} {' '.join(action.args)}{extra}"


def action_argv(action: Action, config_path: str) -> list[str]:
    if action.program == "tessera":
        return [sys.executable, "-m", "factory.cli", *action.args, "--config", config_path]
    return [sys.executable, "-m", action.program, *action.args]


# ── data (read-only) ───────────────────────────────────────────────────────


def list_samples(cfg: FactoryConfig) -> list[Path]:
    root = Path(cfg.output.samples_dir)
    if not root.is_dir():
        return []
    return sorted(d for d in root.iterdir() if d.is_dir() and not d.name.startswith("_") and (d / "task.toml").exists())


def load_report(task_id: str, evidence_dir: Path = EVIDENCE_DIR) -> dict[str, Any] | None:
    path = evidence_dir / task_id / "validation_report.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def latest_run_summary(cfg: FactoryConfig, evidence_dir: Path = EVIDENCE_DIR) -> dict[str, Any] | None:
    """Most recent non-replay run summary from local runs/ or committed evidence/runs/."""
    paths = list(Path(cfg.output.runs_dir).glob("*/run_summary.json"))
    paths += list((evidence_dir / "runs").glob("**/run_summary.json"))
    summaries = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    real = [s for s in summaries if not s.get("replay") and s.get("run_id")]
    return max(real, key=lambda s: str(s["run_id"])) if real else None


def _version() -> str:
    try:
        return metadata.version("tessera")
    except metadata.PackageNotFoundError:
        return ""


# ── header ─────────────────────────────────────────────────────────────────


LOGO_HALF = (
    "      ██",
    " ▄▄▄  ██",
    "█████   ",
    " ▀▀▀    ",
    "    ▄██ ",
    " ▄█████ ",
    "█████▀  ",
    "▀▀▀   ██",
    "      ██",
)
LOGO_TILE_ROWS = (0, 1, 7, 8)


def render_logo() -> Align:
    """Tessera mark (assets/tessera-mark.svg) in half blocks: four petals, with the top and foot tiles in pink.

    The block is centred as a whole; centring each line would strip its trailing spaces and shift rows apart.
    """
    logo = Text(justify="left", no_wrap=True)
    for i, half in enumerate(LOGO_HALF):
        for col, ch in enumerate(half + half[::-1]):
            logo.append(ch, style=ACCENT if i in LOGO_TILE_ROWS and 6 <= col < 10 else PAPER)
        if i < len(LOGO_HALF) - 1:
            logo.append("\n")
    return Align.center(logo)


def _header_left() -> Group:
    return Group(
        render_logo(),
        Text(),
        Text("Every task earns its place.", style=ACCENT_SOFT, justify="center"),
        Text("Verified coding tasks for AI agents", style=GRAY, justify="center"),
    )


def _header_right(n_samples: int, summary: dict[str, Any] | None) -> Group:
    lines: list[RenderableType] = [
        Text("Start here", style=f"bold {ACCENT_SOFT}"),
        Text.assemble(("1  ", ACCENT), ("Check your setup", FG)),
        Text.assemble(("2  ", ACCENT), ("View recorded results", FG)),
        Text.assemble(("3  ", ACCENT), (f"Browse the {n_samples} sample tasks", FG), (" · no Docker", GRAY)),
        Rule(style=DIVIDER),
        Text("Latest run", style=f"bold {ACCENT_SOFT}"),
    ]
    if summary is None:
        lines.append(Text("No recorded runs yet.", style=GRAY))
        return Group(*lines)
    accepted, targeted, rejected = (summary.get(k, 0) for k in ("accepted", "n_targeted", "rejected"))
    lines.append(
        Text.assemble((f"{accepted} of {targeted}", OK), (" tasks accepted · ", FG), (str(rejected), BAD), (" rejected", FG))
    )
    return Group(*lines)


def render_header(n_samples: int, summary: dict[str, Any] | None, width: int) -> Panel:
    version = _version()
    title = Text.assemble(("Tessera", f"bold {ACCENT}"), (f" v{version}" if version else "", GRAY))
    left, right = _header_left(), _header_right(n_samples, summary)
    body: RenderableType
    if width < NARROW:
        body = Group(left, Rule(style=DIVIDER), right)
    else:
        grid = Table(box=box.SQUARE, show_header=False, show_edge=False, border_style=DIVIDER, expand=True, padding=(0, 2))
        grid.add_column(ratio=10)
        grid.add_column(ratio=11)
        grid.add_row(left, right)
        body = grid
    return Panel(body, title=title, title_align="left", box=box.ROUNDED, border_style=ACCENT, padding=(1, 1))


# ── slash menu, prompt, message ────────────────────────────────────────────


def render_menu(actions: tuple[Action, ...]) -> Text:
    menu = Text()
    for a in actions:
        menu.append(f"  {a.slash:<11}", style=ACCENT_SOFT)
        menu.append(f"{a.key}  ", style=ACCENT)
        menu.append(f"{a.label:<32}", style=FG)
        menu.append(f"needs {a.needs}" if a.needs else "", style=GRAY)
        menu.append("\n")
    menu.append(f"  {'/quit':<11}", style=ACCENT_SOFT)
    menu.append("q  ", style=ACCENT)
    menu.append("Quit", style=FG)
    return menu


def ask_prompt(console: Console, hint: str) -> str:
    """Claude-style composer: hint (left, in line with the menu), rule, `>` input, rule."""
    console.print(Text(f"  {hint}", style=GRAY))
    console.print(Rule(style=RULE))
    value = console.input(Text("> ", style=FG))
    console.print(Rule(style=RULE))
    return value.strip().lower()


def render_user_message(text: str, width: int) -> Text:
    line = Text.assemble(("> ", "#4e4e4e"), (text, "#ffffff"))
    line.truncate(width, overflow="ellipsis", pad=True)
    line.stylize(USER_BG)
    return line


# ── tool call ──────────────────────────────────────────────────────────────


def tool_line(name: str, arg: str, color: str = ACCENT) -> Text:
    return Text.assemble(("⏺ ", color), (name, FG), ("(", MUTED), (arg, TINT), (")", MUTED))


def result_line(message: str, ok: bool | None = None) -> Text:
    mark = "" if ok is None else ("✓ " if ok else "✗ ")
    color = GRAY if ok is None else (OK if ok else BAD)
    return Text.assemble(("  ⎿  ", MUTED), (mark, color), (message, GRAY if ok is None else color))


def run_action(console: Console, action: Action, config_path: str) -> int:
    """Run one tessera command in a child process; failures return to the menu."""
    console.print(tool_line("Bash", command_text(action, config_path)))
    argv = action_argv(action, config_path)
    start = time.monotonic()
    try:
        code = subprocess.run(argv, timeout=action.timeout_s, check=False).returncode
    except subprocess.TimeoutExpired:
        console.print(result_line(f"timed out after {action.timeout_s:.0f}s", False))
        return 124
    except KeyboardInterrupt:
        console.print(result_line("stopped with Ctrl+C", False))
        return 130
    took = f"{time.monotonic() - start:.1f}s"
    if code == 0:
        console.print(result_line(f"done in {took}", True))
    else:
        console.print(result_line(f"exited with code {code} after {took}", False))
    return code


# ── permission ─────────────────────────────────────────────────────────────


def render_permission(action: Action, config_path: str) -> Panel:
    body = Group(
        Text(command_text(action, config_path), style=FG),
        Text(action.confirm, style=GRAY),
        Text(),
        Text("Do you want to proceed?", style=FG),
        Text.assemble(("> ", ACCENT), ("1. Yes", f"bold {FG}")),
        Text.assemble(("  ", ""), ("2. No, go back", GRAY)),
    )
    title = Text(action.label, style=ACCENT)
    return Panel(body, title=title, title_align="left", box=box.ROUNDED, border_style=ACCENT, padding=(0, 2))


def confirm(console: Console, action: Action, config_path: str, ask: Ask) -> bool:
    console.print(render_permission(action, config_path))
    return ask("1 or Enter: yes · 2: no") in ("", "1", "y", "yes")


# ── todo list (gates) ──────────────────────────────────────────────────────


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
    """Gate checklist for one task, built only from its recorded validation_report.json."""
    if report is None:
        out = tool_line("Checks", task_id, GRAY)
        out.append("\n")
        out.append(result_line("no recorded validation report in evidence/"))
        return out
    accepted = bool(report.get("accepted"))
    out = tool_line("Checks", task_id, OK if accepted else BAD)
    out.append("  accepted" if accepted else "  rejected", style=OK if accepted else BAD)
    if report.get("difficulty_label"):
        out.append(f" · {report['difficulty_label']}", style=GRAY)
    for i, (label, passed, detail) in enumerate(_gate_rows(report.get("gates") or {})):
        icon, color = ("✔", OK) if passed is True else (("✘", BAD) if passed is False else ("◻", GRAY))
        out.append("\n  ⎿ " if i == 0 else "\n    ", style=GRAY)
        out.append(f"{icon} ", style=color)
        out.append(f"{label:<17}", style=f"bold {FG}" if passed is False else FG)
        out.append(detail, style=GRAY)
    note = evidence_dir / task_id / "POST_AUDIT_NOTE.md"
    if note.exists():
        out.append(f"\n  ⚠ edited after this report; see {note.as_posix()}", style="#e0af68")
    return out


# ── diff ───────────────────────────────────────────────────────────────────


@dataclass
class FileDiff:
    path: str
    rows: list[tuple[str, int | None, str]]  # (kind: add/del/ctx/gap, line number, text)
    added: int = 0
    removed: int = 0


def parse_patch(patch: str) -> list[FileDiff]:
    """Split a unified diff into per-file rows with new-file (or old-file for removals) line numbers."""
    files: list[FileDiff] = []
    old_n = new_n = 0
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            files.append(FileDiff(path=line.split(" b/", 1)[-1], rows=[]))
        elif not files or line.startswith(("---", "+++", "index ", "new file", "deleted file", "\\")):
            continue
        elif line.startswith("@@"):
            old_part, new_part = line.split()[1:3]
            old_n = int(old_part[1:].split(",")[0])
            new_n = int(new_part[1:].split(",")[0])
            if files[-1].rows:
                files[-1].rows.append(("gap", None, "⋮"))
        elif line.startswith("+"):
            files[-1].rows.append(("add", new_n, line[1:]))
            files[-1].added += 1
            new_n += 1
        elif line.startswith("-"):
            files[-1].rows.append(("del", old_n, line[1:]))
            files[-1].removed += 1
            old_n += 1
        else:
            files[-1].rows.append(("ctx", new_n, line[1:]))
            old_n += 1
            new_n += 1
    return files


def render_diff(patch: str, width: int) -> Group:
    parts: list[RenderableType] = []
    marks = {"add": ("+", OK, ADD_BG, FG), "del": ("-", BAD, DEL_BG, FG), "ctx": (" ", MUTED, "", GRAY)}
    for fd in parse_patch(patch):
        parts.append(tool_line("Update", fd.path, OK))
        parts.append(result_line(f"{fd.added} additions, {fd.removed} removals"))
        for kind, n, text in fd.rows:
            if kind == "gap":
                parts.append(Text(f"{'':>6}  ⋮", style=MUTED))
                continue
            mark, mark_color, bg, text_color = marks[kind]
            row = Text.assemble((f"{n:>6} ", MUTED), (f"{mark} ", mark_color), (text.expandtabs(4), text_color))
            row.truncate(width, overflow="ellipsis", pad=True)
            if bg:
                row.stylize(bg)
            parts.append(row)
        parts.append(Text())
    return Group(*parts)


# ── sample browser ─────────────────────────────────────────────────────────


def _read_markdown(console: Console, path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    console.print(tool_line("Read", path.as_posix()))
    console.print(result_line(f"{len(text.splitlines())} lines"))
    console.print(Markdown(text))


def _read_code(path: Path, lexer: str) -> Group:
    text = path.read_text(encoding="utf-8")
    return Group(
        tool_line("Read", path.as_posix()),
        result_line(f"{len(text.splitlines())} lines"),
        Syntax(text, lexer, theme="ansi_dark", line_numbers=True, background_color="default"),
    )


def render_tests(pkg: Path) -> Group:
    """The package's test lists (counts) and its feature test files."""
    tests = pkg / "tests"
    parts: list[RenderableType] = []
    for name, meaning in (
        ("fail_to_pass.json", "new feature tests: fail before the change, pass after it"),
        ("pass_to_pass.json", "existing Click tests that must keep passing"),
    ):
        path = tests / name
        count = len(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else 0
        parts.append(tool_line("Read", path.as_posix()))
        parts.append(result_line(f"{count} tests · {meaning}" if path.exists() else "missing", None if path.exists() else False))
    for path in sorted((tests / "feature").glob("*.py")):
        parts.append(Text())
        parts.append(_read_code(path, "python"))
    return Group(*parts)


def render_files(pkg: Path) -> Group:
    """Every file in the package with its size, then task.toml."""
    files = sorted(p for p in pkg.rglob("*") if p.is_file())
    listing = Text()
    for path in files:
        listing.append(f"    {path.relative_to(pkg).as_posix():<44}", style=FG)
        listing.append(f"{path.stat().st_size:>8,} B\n", style=GRAY)
    parts: list[RenderableType] = [tool_line("List", pkg.as_posix()), result_line(f"{len(files)} files"), listing]
    toml = pkg / "task.toml"
    if toml.exists():
        parts.append(_read_code(toml, "toml"))
    return Group(*parts)


def show_task(console: Console, pkg: Path, ask: Ask) -> None:
    console.print(render_task(pkg.name, load_report(pkg.name)))
    while True:
        choice = ask("i instructions · t tests · d reference diff · f files · b back")
        if choice in ("i", "/i"):
            _read_markdown(console, pkg / "instruction.md")
        elif choice in ("t", "/t"):
            console.print(render_tests(pkg))
        elif choice in ("f", "/f"):
            console.print(render_files(pkg))
        elif choice in ("d", "/d"):
            console.print(render_diff((pkg / "solution" / "reference.patch").read_text(encoding="utf-8"), console.width))
        elif choice in ("b", "/b", ""):
            return
        else:
            console.print(result_line("unknown choice"))


def browse_samples(console: Console, cfg: FactoryConfig, ask: Ask) -> None:
    samples = list_samples(cfg)
    if not samples:
        console.print(result_line(f"no task packages in {cfg.output.samples_dir}/", False))
        return
    while True:
        rows = Text()
        for i, pkg in enumerate(samples, 1):
            report = load_report(pkg.name)
            status = "no report" if report is None else ("accepted" if report.get("accepted") else "rejected")
            rows.append(f"  {i}  ", style=ACCENT)
            rows.append(f"{pkg.name:<36}", style=FG)
            rows.append(f"{status}\n", style=GRAY)
        console.print(rows, end="")
        choice = ask("task number · b back")
        if choice in ("b", "/b", ""):
            return
        if choice.isdigit() and 1 <= int(choice) <= len(samples):
            console.print(render_user_message(samples[int(choice) - 1].name, console.width))
            show_task(console, samples[int(choice) - 1], ask)
        else:
            console.print(result_line("unknown choice"))


# ── rejected browser ───────────────────────────────────────────────────────


def list_rejected(evidence_dir: Path = EVIDENCE_DIR) -> list[tuple[Path, dict[str, Any]]]:
    """Rejected candidates of the submitted run, each with its recorded rejected.json."""
    root = evidence_dir / "rejected"
    if not root.is_dir():
        return []
    return [
        (d, json.loads((d / "rejected.json").read_text(encoding="utf-8")))
        for d in sorted(root.iterdir())
        if (d / "rejected.json").exists()
    ]


def show_rejected(console: Console, folder: Path, info: dict[str, Any], ask: Ask) -> None:
    console.print(render_task(folder.name, {"accepted": False, "gates": info.get("gates") or {}}, folder.parent))
    console.print(Text(f"  {info.get('title', '')}", style=FG))
    console.print(result_line(" ".join(str(info.get("reason", "")).split()), False))
    while True:
        choice = ask("r requirements · d reference diff · b back")
        if choice in ("r", "/r") and (folder / "requirements.md").exists():
            _read_markdown(console, folder / "requirements.md")
        elif choice in ("d", "/d") and (folder / "reference.patch").exists():
            console.print(render_diff((folder / "reference.patch").read_text(encoding="utf-8"), console.width))
        elif choice in ("b", "/b", ""):
            return
        else:
            console.print(result_line("unknown choice"))


def browse_rejected(console: Console, cfg: FactoryConfig, ask: Ask) -> None:
    items = list_rejected()
    if not items:
        console.print(result_line(f"no rejected tasks in {(EVIDENCE_DIR / 'rejected').as_posix()}/", False))
        return
    while True:
        rows = Text()
        for i, (folder, info) in enumerate(items, 1):
            rows.append(f"  {i}  ", style=ACCENT)
            rows.append(f"{folder.name:<40}", style=FG)
            rows.append(f"failed at {info.get('first_failing_gate', '-')}\n", style=GRAY)
        console.print(rows, end="")
        choice = ask("task number · b back")
        if choice in ("b", "/b", ""):
            return
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            folder, info = items[int(choice) - 1]
            console.print(render_user_message(folder.name, console.width))
            show_rejected(console, folder, info, ask)
        else:
            console.print(result_line("unknown choice"))


BROWSERS: dict[str, Callable[[Console, FactoryConfig, Ask], None]] = {
    "/samples": browse_samples,
    "/rejected": browse_rejected,
}


def ask_task_count(ask: Ask) -> int | None:
    """How many tasks a live run should accept; None means go back."""
    answer = ask(f"how many tasks to generate? 1–{MAX_NEW_TASKS} · Enter: 1 · b back")
    if answer == "":
        return 1
    if answer.isdigit() and 1 <= int(answer) <= MAX_NEW_TASKS:
        return int(answer)
    return None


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
    console.print(render_header(len(list_samples(cfg)), latest_run_summary(cfg), console.width))

    if not interactive:
        console.print("No interactive terminal. The same actions as commands:")
        for a in actions:
            if a.args:
                console.print(f"  {command_text(a, config_path)}")
        return

    def ask(hint: str) -> str:
        return ask_prompt(console, hint)

    try:
        while True:
            console.print()
            console.print(render_menu(actions))
            choice = ask("number or /name · q to quit")
            if choice in ("q", "/q", "/quit", "quit", "exit"):
                return
            action = find_action(actions, choice)
            if action is None:
                console.print(result_line("unknown choice"))
                continue
            console.print(render_user_message(action.label, console.width))
            if not action.args:
                BROWSERS[action.slash](console, cfg, ask)
                continue
            if action.ask_count:
                count = ask_task_count(ask)
                if count is None:
                    console.print(result_line("cancelled"))
                    continue
                action = with_task_count(action, count)
            action = with_fresh_output(action)
            if not action.confirm or confirm(console, action, config_path, ask):
                run_action(console, action, config_path)
            else:
                console.print(result_line("cancelled"))
    except (EOFError, KeyboardInterrupt):
        console.print()
