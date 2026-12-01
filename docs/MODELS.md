# docs/MODELS.md — Declared Models & Tools Register

> **Requirement:** Official Hackathon PDF specifies: "Participants may use any coding agents or models for Track 1 pipelines, provided all tools and models are declared in the technical documentation."

This document declares all LLMs, coding assistants, and tools used in building and running Tessera.

---

## 1. Declared Model Roles in Tessera (Automated Pipeline)

| Role | Env Var | Pinned Model ID | Date Verified | Reasoning Effort | Provider | Purpose |
|---|---|---|---|---|---|---|
| **Planner / Generator / Repair** | `LLM_MODEL` | `gpt-6.1-terra` | 2026-11-29 | `low` (planner, 1,536 max tok), `medium` (generator & repair, 16,384 max tok) | OpenAI | Grounds coverage grid in AST symbols, writes `instruction.md`, `solution/reference.patch`, feature tests, and repairs gate failures. |
| **Fairness Auditor (`G7_audit`)** | `LLM_MODEL` | `gpt-6.1-terra` | 2026-11-29 | `medium` (16,384 max tok) | OpenAI | Audits concrete G7 solver test failures (`instruction_gap`, `overspecified_test`, or quote-verified `solver_error`). Never runs on inconclusive patch/synthesis failures under the post-Batch-2 guard. |
| **Independent Solver (`G7_solver`)** | `LLM_SOLVER_MODEL` | `gpt-6.1-sol` | 2026-11-29 | `medium` (16,384 max tok) | OpenAI | Distinct, stronger model for blind solvability verification; sees **ONLY** `instruction.md` and base repo (zero test/patch leakage). |

*Notes on Model Independence, Historical Runs & Pricing Estimates:*
- Exact model IDs `gpt-6.1-terra` and `gpt-6.1-sol` were verified live against OpenAI's `/v1/models` endpoint on **29 Nov 2026** (`openai==3.60.0`). Earlier fixture reality-check runs (`ip_address_type`) used `gemini-3.5-flash` / `gemini-3.6-flash` before switching to OpenAI due to free-tier Gemini daily quota (`20/day`).
- **Vendor overlap note:** Both `LLM_MODEL` (`gpt-6.1-terra`) and `LLM_SOLVER_MODEL` (`gpt-6.1-sol`) currently use OpenAI (distinct model weights/sessions, shared vendor); documented in [docs/LIMITATIONS.md](LIMITATIONS.md).
- All token cost figures logged by `factory/llm.py` and CLI reports are **estimated** using Nov 2026 public rates.

---

## 2. Declared External AI Coding Assistants & Tools Used During Development

| Assistant / Tool | Model / Interface | Automated Pipeline Member? | Usage |
|---|---|---|---|
| **Antigravity** | Google Antigravity (agentic IDE) | No (developer assistant) | Used during development for implementation, debugging, test authoring, verification runs, and documentation. |
| **Claude Code** | Anthropic Claude Code (VS Code extension) | No (developer assistant) | Used during development for implementation, debugging, test authoring, verification runs, and documentation. |

No other AI coding assistants were used.

---

## 3. Declared Frameworks, Runtimes & System Tools

| Tool / Framework | Version | License | Role in Pipeline / Build |
|---|---|---|---|
| **Harbor Framework (`harbor`)** | `0.25.0` | Apache-2.0 | Task execution, container isolation, and official validation matrix (`nop` 0.0, `oracle` 1.0). |
| **Docker Engine** | `29.x`+ | Apache-2.0 | Standardized hermetic task containerization (`--network none` test execution). |
| **WSL2** | Windows Subsystem for Linux 2 | Microsoft / Linux | Hosts Linux Docker daemon and Harbor CLI execution on Windows developer workstations. |
| **uv** | CLI (`>=0.5`) | Apache-2.0 / MIT | Python virtual environment and locked dependency management (`uv sync --frozen --extra dev`). |
| **git** | System `git` | GPL-2.0 | Isolated worktrees at `cf19179e8e2f`, diff synthesis, `git apply`, and upstream `N1` novelty checks. |
| **flit_core** | `3.12.0` | BSD-3-Clause | PEP 517 build backend pinned inside task `environment/Dockerfile` to install Click cleanly offline (`--no-build-isolation --no-deps -e .`). |
| **Python** | `>=3.11` | PSF | Pipeline runtime, AST symbol extraction, and CLI orchestrator. |
| **typer** | `>=0.9.0` | MIT | CLI interface (`tessera` / `tess`). |
| **pydantic** | `>=2.0.0` | MIT | Strict schema validation, task metadata, and gate result contracts. |
| **pytest** | `>=7.0.0` (`9.2.0` host / `9.0.2` container) | MIT | Test runner for Click tasks, fixture gates, and internal unit tests. |
| **PyYAML** | `>=6.0` | MIT | Configuration loader (`config.yaml` / `configs/click.yaml`). |
| **rich** | `>=13.0.0` | MIT | Terminal rendering and run reporting. |
| **ruff** | `>=0.1.0` (`0.17.6` locked) | MIT | Dev only: linting. |
| **mypy** | `>=1.0.0` (`2.4.1` locked) | MIT | Dev only: static type checking. |
| **pytest-cov** | `>=4.0.0` (`7.1.0` locked) | MIT | Dev only: test coverage reporting. |
| **google-genai** | `>=1.0.0` | Apache-2.0 | Official Google GenAI SDK for Gemini API integration. |
| **openai** | `>=3.0.0` | Apache-2.0 | Official OpenAI Python SDK for GPT-6 (`gpt-6.1-terra`, `gpt-6.1-sol`) roles. |
