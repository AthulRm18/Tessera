# Tessera — Coding Task Factory

Turn a real codebase into **solvable, testable, meaningfully different** feature-development tasks for evaluating AI coding systems (Innodata Frontier AI Hackathon 2026, Track 1 — `pallets/click` `8.5.1`).

## One-Command Setup & Run
```bash
# Setup (locked dependencies from uv.lock)
uv sync --frozen

# Configure credentials locally (never commit .env) and verify environment
cp .env.example .env
uv run tessera doctor

# Run pipeline
uv run tessera run -n 5
```

## Commands
| Command | Purpose |
|---|---|
| `uv run tessera doctor` | Verify Docker, Harbor 0.25.x, git, Python, env vars, and disk space |
| `uv run tessera profile` | Profile target repo, run baseline tests, build AST repo map |
| `uv run tessera run -n N` | Plan, generate, validate (`G1–G7`, `N1`, Harbor `nop`/`oracle`), and package `N` tasks |
| `uv run tessera run --replay` | Offline deterministic replay using cached LLM responses |
| `uv run tessera verify PATH` | Clean-room re-validation of one Harbor task package |
| `uv run tessera report` | Aggregate real metrics from run logs |

## Documentation map
| File | Read it for |
|---|---|
| `AGENTS.md` | Rules for every coding agent and teammate |
| `PLAN.md` | Phases, dates, owners, progress tracker |
| `docs/REQUIREMENTS.md` | Problem statement, judging criteria, submission contents |
| `docs/ARCHITECTURE.md` | Pipeline design and repo layout |
| `docs/TASK_SCHEMA.md` | Task package format |
| `docs/VALIDATION.md` | Gate definitions, metrics, results (FILL) |
| `docs/LIMITATIONS.md` | Honest limits |
| `docs/DEMO.md` | Demo script and backup plan |
| `docs/DECISIONS.md` | Design decision log |
| `docs/OPEN_QUESTIONS.md` | Unknowns to resolve after registration |
| `docs/SUBMISSION_CHECKLIST.md` | Final pre-submit checklist |
| `MANUAL_STEPS.md` | Log of any manual intervention |

## Reused open-source components (FILL)
List every library or tool reused, with licence.

## Team (FILL)
Names and roles.
