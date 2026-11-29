# Tessera — Coding Task Factory

Turn a real codebase into **solvable, testable, meaningfully different** feature-development tasks for evaluating AI coding systems (Innodata Frontier AI Hackathon 2026, Track 1 — `pallets/click` `8.5.1`).

## One-Command Setup & Run
```bash
# Setup (locked dependencies from uv.lock, including pytest dev extra)
uv sync --frozen --extra dev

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
| `PLAN.md` | Phases, milestones, and progress tracker |
| `docs/REQUIREMENTS.md` | Problem statement, judging criteria, submission contents |
| `docs/ARCHITECTURE.md` | Pipeline design and repo layout |
| `docs/TECHNICAL_EXPLANATION.md` | Complete technical write-up: gates, mutation, variation strategy, solver audit |
| `docs/TASK_SCHEMA.md` | Harbor 0.25.x task package format |
| `docs/VALIDATION.md` | Gate definitions, Batch 1 & Batch 2 real metrics, reproduction commands |
| `docs/MODELS.md` | Declared LLM roles, pinned models, and tools register |
| `docs/LIMITATIONS.md` | Honest engineering limits and observed failure modes |
| `docs/DEMO.md` | 5-minute walkthrough demo script and backup plan |
| `docs/DECISIONS.md` | Design decision log (`D-001`–`D-020`) |
| `docs/SUBMISSION_CHECKLIST.md` | Final pre-submit verification checklist |
| `MANUAL_STEPS.md` | Log of any operational/manual steps (zero manual edits to generated tasks) |

## Reused open-source components
| Component | Version | License | Purpose |
|---|---|---|---|
| **Harbor Framework** (`harbor`) | `0.25.0` | Apache-2.0 | Containerized task schema and official `nop`/`oracle` validation |
| **pallets/click** | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | Target open-source repository |
| **Typer** | `>=0.29.2` | MIT | CLI entry points (`tessera` / `tess`) |
| **Pydantic** | `>=2.14.4` | MIT | Typed config, metadata, and validation report contracts |
| **Rich** | `>=15.0.0` | MIT | Console formatting and compact summary tables |
| **PyYAML** | `>=6.0.4` | MIT | Configuration loading (`config.yaml`, `configs/click.yaml`) |
| **pytest** | `>=9.0` | MIT | Pipeline unit tests and Click feature/regression grading |
| **openai** | `>=3.60.0` | Apache-2.0 | OpenAI GPT-6 provider client |
| **google-genai** | `>=3.6.1` | Apache-2.0 | Google Gemini provider client |

## Team — Infinite Loops
- **Athul R Mohan** — Pipeline architecture, LLM orchestration & caching, Harbor 0.25.0 packaging, and CLI (`tessera`).
- **Gourinath Sunil** — Validation gates (`G1`–`G7`, `N1`), scoped container mutation testing, and distinctness verification.
- **Atharv Remeshan** — Target repository profiling, Docker/WSL2 containerization, technical documentation, and demo presentation.
