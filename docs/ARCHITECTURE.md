# ARCHITECTURE.md

Principle: **validate first, generate second.** The LLM proposes; deterministic gates decide.

## Pipeline
```
target_repo ─▶ PROFILE ─▶ PLAN ─▶ GENERATE ─▶ PRECHECKS ─▶ G1/G5/G2/G3/G4/G6 ─▶ PACKAGE & HARBOR ─▶ N1 ─▶ G7 (+ Inconclusive Guard / Audit) ─▶ DISTINCTNESS
                 │         │         │           │                  │                     │             │          │
             baseline   coverage  worktree   exec lines,        apply, ACs,          Harbor 0.25.0   origin/HEAD  retry once on inconclusive;
             + repo map   grid    per task   shape, hygiene,    F2P, P2P, 3x,        nop=0.0,        check        fairness audit (gpt-6.1-terra)
                                             base fail ratio    container G6         oracle=1.0                   only on real test failures
```

## Stages & Actual Module Layout
| Stage | Module | Input | Output |
|---|---|---|---|
| CLI & Run Loop | `factory/cli.py` | CLI flags, `config.yaml` | `doctor`, `profile`, `run`, `demo`, `verify`, `report`, `ui` |
| Config | `factory/config.py` | YAML + env var names | Typed `FactoryConfig` (gates, LLM, budget, output) |
| Schemas | `factory/schemas.py` | Runtime models | `TaskPlan`, `TaskMetadata`, `ValidationReport`, `G2..G7Result` |
| LLM Gateway | `factory/llm.py` | Prompts, env vars | Structured responses, SHA-256 disk cache, `UsageLedger` |
| Repo & Worktrees | `factory/repo.py` | Target repo path, commit | `profile.json`, AST symbol map, worktrees, diff synthesis, `p2p` |
| Planner | `factory/planner.py` | Repo map, axes | Diverse `(module, axis, partner)` candidate plans |
| Orchestrator & Fairness Audit | `factory/generator.py` | Candidate `TaskPlan` | Requirements, patch/test synthesis, repair loop, `Harbor_official`, Phase D `G7` + `G7_audit` |
| Core Gates | `factory/gates.py` | `GateContext`, baseline | `Precheck_patch`, `Precheck_hygiene`, `Precheck_base_ratio`, `G1`–`G4` |
| Advanced Gates | `factory/gates_advanced.py` | Spec, patch, tests | `G5`, `G6` container mutation, `Precheck_shape`, `N1`, `G7_solver`, `classify_g7_inconclusive`, `G7_audit`, distinctness |
| Packager | `factory/packager.py` | Accepted task artifacts | Clean Harbor `0.25.x` folders (`schema_version = "1.4"`) + manifest + cross-run guards |
| Clean-Room Verify | `factory/verify.py` | Packaged task dir | Container (`Harbor` `nop`/`oracle` via `PATH` or `TESSERA_HARBOR_CMD`) & native verification |

## Gates & Prechecks (cheapest-first)
- **Prechecks:** `Precheck_patch` (`>= 1` executable line added under `src/`), `Precheck_shape` (enforces multi-module/feature diversity quotas), `Precheck_hygiene` (hermetic test checks), `Precheck_base_ratio` (`>= 0.80` base failure ratio, `>= 5` failing tests; immediate reject below `0.50`).
- **Core Gates:** `G1` (clean apply + syntax), `G5` (AC traceability, symbol contract, zero leak), `G2` (fail-to-pass organizer checks `(a)/(b)/(c)`), `G3` (no baseline regressions on `2,434` Linux Click tests), `G4` (3x determinism), `G6` (container line mutation >= `0.70`, 1 repair on survivors).
- **Container & Novelty:** `Harbor_official` (`harbor run -a nop` = `0.0`, `harbor run -a oracle` = `1.0`), `N1` (`N1_upstream_novelty` against live fetched `origin/HEAD`).
- **G7 Solver & Fairness Audit (`G7_audit`):** Independent blind solver (`gpt-6.1-sol`, max 2 attempts). Post-Batch-2 pipeline fix: inconclusive results (empty patch, patch apply/`FIND` error, empty `failure_output`, or empty `attempts_log`) skip `G7_audit`, retry the solver once, and reject (or mark `solver inconclusive` per `solver_inconclusive_action`); concrete test failures run `G7_audit` (`gpt-6.1-terra`) with verdicts `instruction_gap`, `overspecified_test`, or quote-verified `solver_error`.

## Repository layout (actual)
```
Tessera/
├── README.md  AGENTS.md  PLAN.md  MANUAL_STEPS.md
├── config.yaml  configs/click.yaml  configs/click_pass_to_pass.json
├── .env.example  pyproject.toml  uv.lock
├── docs/                  # TECHNICAL_EXPLANATION, VALIDATION, MODELS, LIMITATIONS, DEMO, ARCHITECTURE, DECISIONS, TASK_SCHEMA, ORGANIZER_BRIEF, OPEN_QUESTIONS, REQUIREMENTS, SUBMISSION_CHECKLIST
├── factory/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── schemas.py
│   ├── llm.py
│   ├── repo.py
│   ├── planner.py
│   ├── generator.py
│   ├── gates.py
│   ├── gates_advanced.py
│   ├── packager.py
│   ├── ui.py              # `tessera ui` menu over existing commands (D-026)
│   └── verify.py
├── scripts/secret_scan.py
├── tests/                 # pipeline's own offline pytest suite and fixtures
├── samples/               # 5 accepted Harbor packages committed for submission
├── runs/                  # per-run logs and caches (gitignored)
├── packages/              # generated packages output (gitignored)
├── evidence/              # per-task validation reports and matrices (gitignored)
└── target_repo/           # clean Click checkout at cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

## Key design choices
1. **Worktrees, not copies.** Each evaluation runs in an isolated `git worktree` at `base_ref`.
2. **Fail-to-pass as core proof.** Feature tests fail on base and pass with `reference.patch`.
3. **Mutation scoped to added lines.** Line-level mutants inside `--network none` Docker.
4. **Independent solver with inconclusive guard.** Blind solve gives a difficulty signal without test leakage; patch synthesis crashes no longer trigger audit acceptance.
5. **Behavioural distinctness.** `N×N` cross-patch test execution drops overlapping tasks.
6. **Disk caching.** All LLM prompts are normalized and SHA-256 cached for resumable runs and offline `--replay` of `task_001`.
7. **Config-driven target.** Target repo and thresholds come from `config.yaml` / `configs/click.yaml`; Click-specific prompts and a Dockerfile template are defaults for Track 1.
8. **Out of scope (deliberately).** Web UI (the `tessera ui` terminal menu only wraps existing CLI commands), hosted service, database, queues, multi-language mutation frameworks, vector stores.
