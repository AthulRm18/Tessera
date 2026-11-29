# docs/MODELS.md — Declared Models & Tools Register

> **Requirement:** Official Hackathon PDF specifies: "Participants may use any coding agents or models for Track 1 pipelines, provided all tools and models are declared in the technical documentation."

This document declares all LLMs, coding agents, and tools used by the Tessera pipeline.

---

## 1. Declared Model Roles in Tessera

| Role | Default Model | Provider | Temperature | Max Tokens | Purpose |
|---|---|---|---|---|---|
| **Planner** | `gpt-6-luna` | OpenAI | 0.2 | 4,096 | Cheapest adequate model (`$0.10/1M` in, `$0.50/1M` out); grounds coverage grid `(module × axis × partner)` in real AST symbols. |
| **Generator** | `gpt-6.1-terra` | OpenAI | 0.2 | 16,384 | Mid-tier OpenAI model (`$1.00/1M` in, `$5.00/1M` out, `reasoning_effort=low`); produces `instruction.md`, reference patches (`solve.sh`), and feature test suites. |
| **Repair Agent** | `gpt-6.1-terra` | OpenAI | 0.2 | 16,384 | Automated repair loop: consumes structured gate failure feedback (git apply, pytest tracebacks, mutation survivors). |
| **Independent Solver (G7)** | `gpt-6.1-sol` | OpenAI | 0.2 | 16,384 | Stronger, distinct model (`$2.00/1M` in, `$10.00/1M` out, `reasoning_effort=low`) for solvability verification; sees **ONLY** `instruction.md` and base repo (zero test/patch leakage). |
| **Alternative Providers** | `gemini-3.5-flash` / `claude-sonnet-4-20250514` | Google Gemini / Anthropic | 0.2 | 8,192 | Supported via `LLM_PROVIDER` / `LLM_SOLVER_PROVIDER` env overrides with zero code changes. |

*Note on Model Independence & Pricing Estimates:*
- OpenAI model IDs (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`) were verified live against the OpenAI API on 29 Nov 2026 (`openai==3.60.0`, `reasoning_effort=low`). Earlier `ip_address_type` reality-check fixture testing used Google Gemini (`gemini-3.5-flash` / `gemini-3.6-flash`).
- G7 solver uses a separate, stronger model (`LLM_SOLVER_MODEL=gpt-6.1-sol`, distinct from `LLM_MODEL=gpt-6.1-terra`) and isolated prompt session from the generator. Provider-agnostic wiring allows switching any role via environment variables.
- All token cost figures logged by `factory/llm.py` and CLI reports are explicitly labeled **estimated** using Nov 2026 public rates (`openai.com/pricing`, `ai.google.dev/pricing`, `anthropic.com/pricing`).

---

## 2. Declared Frameworks & Core Tools

| Tool / Framework | Version | License | Role in Pipeline |
|---|---|---|---|
| **Harbor Framework** | `0.25.x` | Apache-2.0 | Task execution, container isolation, and official validation matrix (`nop` 0.0, `oracle` 1.0). |
| **Docker Engine** | `29.x`+ | Apache-2.0 | Standardized hermetic task containerization. |
| **Python** | `>=3.11` | PSF | Pipeline runtime and CLI orchestrator. |
| **typer** | `>=0.9.0` | MIT | CLI interface (`tessera` / `tess`). |
| **pydantic** | `>=2.0.0` | MIT | Strict schema validation, task metadata, and gate result contracts. |
| **pytest** | `>=7.0.0` | MIT | Test runner for Click tasks, fixture gates, and internal unit tests. |
| **PyYAML** | `>=6.0` | MIT | Configuration loader (`configs/click.yaml`). |
| **rich** | `>=13.0.0` | MIT | Terminal rendering and run reporting. |
| **google-genai** | `>=3.0.0` | Apache-2.0 | Official Google GenAI SDK for Gemini API integration. |
| **openai** | `>=3.0.0` | Apache-2.0 | Official OpenAI Python SDK for GPT-6 (`luna`, `terra`, `sol`) roles. |
