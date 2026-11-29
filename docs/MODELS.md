# docs/MODELS.md — Declared Models & Tools Register

> **Requirement:** Official Hackathon PDF specifies: "Participants may use any coding agents or models for Track 1 pipelines, provided all tools and models are declared in the technical documentation."

This document declares all LLMs, coding agents, and tools used by the Tessera pipeline.

---

## 1. Declared Model Roles in Tessera

| Role | Env Var | Pinned Model ID | Date Verified | Reasoning Effort | Provider | Purpose |
|---|---|---|---|---|---|---|
| **Planner / Generator / Repair** | `LLM_MODEL` | `gpt-6.1-terra` | 2026-11-29 | `low` (planner, 1,536 max tok), `medium` (generator & repair, 16,384 max tok) | OpenAI | Grounds coverage grid in AST symbols, writes `instruction.md`, `solution/reference.patch`, feature tests, and repairs gate failures. |
| **Independent Solver (G7)** | `LLM_SOLVER_MODEL` | `gpt-6.1-sol` | 2026-11-29 | `medium` (16,384 max tok) | OpenAI | Distinct, stronger model for blind solvability verification; sees **ONLY** `instruction.md` and base repo (zero test/patch leakage). |

*Note on Model Independence & Pricing Estimates:*
- Exact model IDs `gpt-6.1-terra` and `gpt-6.1-sol` were verified live against OpenAI's `/v1/models` endpoint on **29 Nov 2026** (`openai==3.60.0`; neither model returned a separate dated alias in `/v1/models`). Earlier fixture reality-check runs (`ip_address_type`) used `gemini-3.5-flash` / `gemini-3.6-flash`.
- **Vendor overlap note:** Both `LLM_MODEL` (`gpt-6.1-terra`) and `LLM_SOLVER_MODEL` (`gpt-6.1-sol`) currently use OpenAI (distinct model weights/sessions, shared vendor) because free-tier Gemini daily quota (`20/day`) was exhausted and no Anthropic credits were configured; documented in [docs/LIMITATIONS.md](LIMITATIONS.md).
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
