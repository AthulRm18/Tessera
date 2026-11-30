"""Task planner — generates deterministic coverage grid grounded in real repo symbols.

Builds a balanced grid over (module × behaviour_axis × interaction_partner) from the repo map.
Enforces:
- Zero duplicate (module, axis, partner) cells.
- Maximum 2 tasks from the same module in a selection.
- Tasks span distinct behaviour axes across the selection.
- Cheapest adequate model configured (`LLM_PLANNER_MODEL`, falling back to `LLM_MODEL`).
- Strictly reads only the target repository's AST/repo map and config.yaml (never external shortlists).
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from factory.config import FactoryConfig, LLMConfig
from factory.llm import UsageLedger, call_llm
from factory.repo import FileSymbols
from factory.schemas import CoverageGrid, TaskPlan

console = Console()

PLAN_SYSTEM_PROMPT = """You are a senior software engineer designing realistic feature-development coding tasks for an AI coding benchmark.
Given an existing source code module, its AST symbol signatures, and a targeted behaviour axis:
Propose a realistic, grounded NEW feature or behaviour extension that does NOT already exist in the base repository.
Constraints:
- Only propose NEW features or behaviour extensions; NEVER propose bug fixes, cleanups, logging-only tweaks, or docs-only changes.
- Reference ONLY real symbols that exist in the module under `target_symbols`.
- Cite a verbatim 1-4 line `quoted_excerpt` from the module source showing current behaviour, and explicitly state `missing_behaviour` (what is currently NOT supported).
- List any brand-new public symbol or keyword parameter names in `proposed_new_symbols` so we can verify they do not already exist upstream.
- Propose concrete, deterministic, testable behaviour; NO network I/O, external credentials, or wall-clock timing dependence.
- Respond ONLY with a valid JSON object matching the requested schema.
"""


def _select_source_modules(repo_map: list[FileSymbols]) -> list[FileSymbols]:
    """Filter repo map down to primary non-private source modules with real symbols."""
    has_src_tree = any(fs.path.replace("\\", "/").startswith("src/") for fs in repo_map)
    source_modules: list[FileSymbols] = []
    for fs in repo_map:
        path_norm = fs.path.replace("\\", "/")
        path_lower = path_norm.lower()
        name = Path(path_norm).name
        # Exclude tests, examples, docs, scripts, setup wrappers, and private files
        if any(skip in path_lower for skip in ["test", "setup.py", "conftest", "docs", "scripts", "examples"]):
            continue
        if has_src_tree and not path_lower.startswith("src/"):
            continue
        if name == "__init__.py" or name.startswith("_"):
            continue
        # Module must define meaningful public classes or functions
        pub_classes = [c for c in fs.classes if not c.startswith("_")]
        pub_funcs = [fn for fn in fs.functions if not fn.startswith("_")]
        if len(pub_classes) + len(pub_funcs) >= 2 or fs.exports:
            source_modules.append(fs)

    # Sort deterministically by symbol richness (more public classes+funcs first), tie-broken by path
    source_modules.sort(
        key=lambda m: (-(len(m.classes) + len(m.functions) + len(m.exports)), m.path)
    )
    return source_modules


def _find_existing_proposed_symbols(
    repo_path: Path,
    module_path: str,
    proposed_symbols: list[str],
    repo_map: list[FileSymbols] | None = None,
) -> list[str]:
    """Cheap grep/AST check: detect proposed 'new' public names already present at base."""
    if not proposed_symbols:
        return []
    import re

    mod_file = repo_path / module_path
    mod_text = mod_file.read_text(encoding="utf-8", errors="ignore") if mod_file.exists() else ""

    known_top: set[str] = set()
    if repo_map:
        for fs in repo_map:
            known_top.update(fs.classes)
            known_top.update(fs.functions)
            known_top.update(fs.exports)

    collisions: list[str] = []
    for raw in proposed_symbols:
        sym = str(raw).strip().split("(")[0].strip()
        if not sym:
            continue
        if "." in sym:
            owner, member = sym.rsplit(".", 1)
            owner = owner.split(".")[-1].strip()
            member = member.strip()
            if mod_text and member:
                # Check if def member( or self.member or parameter member= already exists near class owner
                class_m = re.search(rf"class\s+{re.escape(owner)}\b.*?(?=\nclass\s|\Z)", mod_text, re.DOTALL)
                scope = class_m.group(0) if class_m else mod_text
                if re.search(rf"\bdef\s+{re.escape(member)}\s*\(", scope) or re.search(
                    rf"\b{re.escape(member)}\s*[:=]", scope
                ):
                    collisions.append(sym)
        else:
            if sym in known_top:
                collisions.append(sym)
            elif mod_text and re.search(rf"^(?:class|def|async\s+def)\s+{re.escape(sym)}\b", mod_text, re.MULTILINE):
                collisions.append(sym)
    return collisions


def plan_task_with_llm(
    plan_id: str,
    module: FileSymbols,
    axis: str,
    partner: FileSymbols | None,
    llm_cfg: LLMConfig,
    ledger: UsageLedger | None = None,
    cache_dir: Path | str | None = None,
    prior_titles: list[str] | None = None,
    repo_path: Path | str = "target_repo",
    require_multi_feature: bool = False,
    disallow_single_kwarg: bool = False,
    disallow_scoped_context: bool = False,
) -> TaskPlan:
    """Ground a (module, axis, partner) grid cell into a concrete TaskPlan using LLM."""
    existing_symbols = [
        f"class {c}" for c in sorted(module.classes) if not c.startswith("_")
    ] + [
        f"def {fn}" for fn in sorted(module.functions) if not fn.startswith("_")
    ] + [
        f"export {e}" for e in sorted(module.exports) if not e.startswith("_")
    ]

    partner_path = partner.path if partner else None
    avoid_str = ""
    if prior_titles:
        avoid_str = f"Avoid overlapping with already planned tasks: {', '.join(prior_titles)}\n"

    shape_guidance = ""
    if disallow_single_kwarg:
        shape_guidance += (
            "- SHAPE CONSTRAINT: Do NOT propose 'add one keyword parameter with validation'. "
            "Instead change runtime interaction, precedence, formatting, state transition, or chaining behaviour on existing APIs/features.\n"
        )
    if disallow_scoped_context:
        shape_guidance += (
            "- PATTERN CONSTRAINT: Do NOT propose a scoped rule that is active only inside a `with` block "
            "(context manager, ContextVar or similar context-local state); enough accepted tasks already use that pattern.\n"
        )
    if require_multi_feature:
        shape_guidance += (
            "- MULTI-FEATURE / MULTI-MODULE REQUIREMENT: The task MUST change behaviour across 2 or more "
            "existing features or source modules (e.g. integrating both Module and Interaction Partner Module under src/).\n"
        )

    repo_root = Path(repo_path)
    outline = ""
    partner_outline = ""
    if (repo_root / module.path).exists():
        from factory.repo import extract_module_outline
        outline = extract_module_outline(repo_root, module.path, max_chars=2600)
        if partner_path and (repo_root / partner_path).exists():
            partner_outline = extract_module_outline(repo_root, partner_path, max_chars=1800)

    prompt = (
        f"Module: {module.path}\n"
        f"Existing Public Symbols & Signatures (DO NOT re-propose behaviour/params already present!):\n"
        f"{outline or ', '.join(existing_symbols[:18])}\n\n"
        + (f"Interaction Partner Outline ({partner_path}):\n{partner_outline}\n\n" if partner_outline else "")
        + f"Targeted Behaviour Axis: {axis}\n"
        f"Interaction Partner Module: {partner_path or 'None (isolated within module)'}\n"
        f"{avoid_str}"
        f"{shape_guidance}\n"
        "Return a JSON object with:\n"
        '{\n'
        '  "title": "<short descriptive NEW feature title>",\n'
        '  "description": "<clear description of the NEW feature/behaviour rule and expected CLI/API contract>",\n'
        '  "target_symbols": ["<1-3 real existing symbol names in this module>"],\n'
        '  "quoted_excerpt": "<verbatim 1-4 line excerpt from the module signatures/code showing current behaviour>",\n'
        '  "missing_behaviour": "<one clear sentence stating what is NOT supported today>",\n'
        '  "proposed_new_symbols": ["<any new public classes, functions, methods, or keyword parameters introduced>"]\n'
        '}\n'
    )

    data = call_llm(
        messages=[
            {"role": "system", "content": PLAN_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        provider_env=llm_cfg.provider_env,
        model_env=llm_cfg.model_env,
        ledger=ledger,
        cache_dir=cache_dir,
        max_tokens=1536,
        temperature=llm_cfg.temperature,
        expect_json=True,
        reasoning_effort=getattr(llm_cfg, "planner_reasoning_effort", "low"),
    )

    title = data.get("title", f"Feature on {Path(module.path).stem} ({axis})")
    description = data.get("description", f"Add {axis} behavior to {module.path}")
    target_symbols = data.get("target_symbols", [])
    quoted_excerpt = str(data.get("quoted_excerpt", "") or "")
    missing_behaviour = str(data.get("missing_behaviour", "") or "")
    proposed_symbols = [str(s) for s in (data.get("proposed_new_symbols") or []) if s]

    return TaskPlan(
        plan_id=plan_id,
        module=module.path,
        behaviour_axis=axis,
        interaction_partner=partner_path,
        title=title,
        description=description,
        target_symbols=target_symbols,
        quoted_excerpt=quoted_excerpt,
        missing_behaviour=missing_behaviour,
        proposed_symbols=proposed_symbols,
        require_multi_feature=require_multi_feature,
        disallow_single_kwarg=disallow_single_kwarg,
        disallow_scoped_context=disallow_scoped_context,
    )


INTERACTION_AXES = ("option_interaction_or_precedence", "context_or_command_chaining")


def iter_candidate_cells(
    repo_map: list[FileSymbols],
    cfg: FactoryConfig,
) -> list[tuple[FileSymbols, str, FileSymbols | None]]:
    """Generate a deterministic ordered stream of unique (module, axis, partner) cells.

    Orders non-interaction and interaction axes so that >=2 interaction cells appear early
    while cycling cleanly across distinct modules and axes.
    """
    source_modules = _select_source_modules(repo_map)
    if not source_modules:
        source_modules = [m for m in repo_map if "test" not in m.path.lower()] or repo_map

    axes = list(cfg.generation.behaviour_axes)
    cells: list[tuple[FileSymbols, str, FileSymbols | None]] = []
    seen: set[tuple[str, str, str | None]] = set()

    # Round 1 & 2: prioritize spreading axes first (including both interaction axes), then cross-products
    for round_idx in range(len(axes)):
        for mod_i, module in enumerate(source_modules):
            ax = axes[(mod_i + round_idx * 3) % len(axes)]
            partner: FileSymbols | None = None
            if len(source_modules) > 1 and (ax in INTERACTION_AXES or (mod_i + round_idx) % 2 == 1):
                partner_idx = (mod_i + 1 + round_idx) % len(source_modules)
                if source_modules[partner_idx].path != module.path:
                    partner = source_modules[partner_idx]
            p_path = partner.path if partner else None
            key = (module.path, ax, p_path)
            if key not in seen:
                seen.add(key)
                cells.append((module, ax, partner))
    return cells


def build_coverage_grid(
    repo_map: list[FileSymbols],
    cfg: FactoryConfig,
    n_tasks: int | None = None,
    ledger: UsageLedger | None = None,
) -> CoverageGrid:
    """Build a deterministic coverage grid (module × axis × partner).

    Guarantees:
    - Each (module, axis, partner) cell is unique.
    - Tasks span distinct modules and distinct axes first (max 2 tasks per module).
    """
    target_n = n_tasks or cfg.generation.n_tasks
    all_cells = iter_candidate_cells(repo_map, cfg)
    axes = list(cfg.generation.behaviour_axes)
    module_counts: dict[str, int] = {}
    used_axes: set[str] = set()
    grid_plans: list[TaskPlan] = []
    prior_titles: list[str] = []

    console.print(
        f"[bold]Building coverage grid[/bold]: targeting {target_n} tasks "
        f"(max 2 per module, distinct axes)"
    )

    plan_idx = 1
    for pass_strict_axes in (True, False):
        for module, chosen_axis, partner in all_cells:
            if len(grid_plans) >= target_n:
                break
            if module_counts.get(module.path, 0) >= 2:
                continue
            if pass_strict_axes and chosen_axis in used_axes and len(used_axes) < len(axes):
                continue

            partner_path = partner.path if partner else None
            used_axes.add(chosen_axis)
            module_counts[module.path] = module_counts.get(module.path, 0) + 1
            plan_id = f"task_{plan_idx:03d}_{Path(module.path).stem}_{chosen_axis[:12]}"

            console.print(
                f"  Planning {plan_id}: [cyan]{module.path}[/cyan] × "
                f"[magenta]{chosen_axis}[/magenta] (partner: {partner_path or 'none'})"
            )

            plan = plan_task_with_llm(
                plan_id=plan_id,
                module=module,
                axis=chosen_axis,
                partner=partner,
                llm_cfg=cfg.llm,
                ledger=ledger,
                cache_dir=cfg.output.cache_dir,
                prior_titles=prior_titles,
                repo_path=cfg.repo.path,
            )
            collisions = _find_existing_proposed_symbols(
                Path(cfg.repo.path),
                module.path,
                plan.proposed_symbols,
                repo_map=repo_map,
            )
            if collisions:
                console.print(
                    f"  [yellow]Dropped plan {plan_id}: proposed symbols already exist at base ({collisions})[/yellow]"
                )
                continue
            prior_titles.append(plan.title)
            grid_plans.append(plan)
            plan_idx += 1

        if len(grid_plans) >= target_n:
            break

    grid = CoverageGrid(plans=grid_plans)
    console.print(f"[green]✓ Generated {len(grid.plans)} unique, grounded plans in coverage grid[/green]")
    return grid
