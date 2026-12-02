# Models and tools

The Participant Guide says: *"Participants may use any coding agents or models for Track 1 pipelines, provided all tools and models are declared in the technical documentation."*

This page lists every AI model, coding assistant and tool used to build and run Tessera.

**On this page:** [AI models in the pipeline](#1-ai-models-in-the-pipeline) · [AI assistants used while building](#2-ai-assistants-used-while-building-tessera) · [Frameworks and tools](#3-frameworks-and-tools)

---

## 1. AI models in the pipeline

| Role | What it does | Model | Setting | Effort and max tokens |
|---|---|---|---|---|
| **Planner, writer and repairer** | Picks tasks from the code map, writes `instruction.md`, `solution/reference.patch` and the feature tests, and fixes tasks that fail a check | `gpt-6.1-terra` | `LLM_MODEL` | `low` effort and 1,536 tokens for planning; `medium` and 16,384 for writing and repairs |
| **Fairness auditor (`G7_audit`)** | When the blind solver fails a test, decides whether the instructions were missing something (`instruction_gap`), a test was too strict (`overspecified_test`), or the solver made a mistake (`solver_error`, which must be backed by exact quotes). It never runs on inconclusive results (added after Batch 2). | `gpt-6.1-terra` | `LLM_MODEL` | `medium`, 16,384 tokens |
| **Blind solver (`G7_solver`)** | A separate, stronger model that tries to solve each task from **only** `instruction.md` and the base code, with no tests and no solution | `gpt-6.1-sol` | `LLM_SOLVER_MODEL` | `medium`, 16,384 tokens |

All three are from **OpenAI**. Model names come from environment variables, never from code.

**Notes**

- **Model IDs checked live.** `gpt-6.1-terra` and `gpt-6.1-sol` were checked against OpenAI's `/v1/models` endpoint on **29 Nov 2026** (`openai==3.60.0`).
- **Earlier test runs used Gemini.** Early trial runs on the test fixture (`ip_address_type`) used `gemini-3.5-flash` / `gemini-3.6-flash`, before we switched to OpenAI because the free Gemini quota (`20/day`) ran out.
- **Same company.** The writer and the solver are different models in separate sessions, but both are from OpenAI. See [LIMITATIONS.md](LIMITATIONS.md), item 1.
- **Costs are estimates.** All token costs logged by `factory/llm.py` and shown in reports are **estimated** from public prices in Nov 2026.

---

## 2. AI assistants used while building Tessera

These helped the team write the code. They are **not** part of the pipeline and are never called when Tessera runs.

| Assistant | What it is | Used for |
|---|---|---|
| **Antigravity** | Google Antigravity (agentic IDE) | Implementation, debugging, writing tests, verification runs and documentation |
| **Claude Code** | Anthropic Claude Code (VS Code extension) | Implementation, debugging, writing tests, verification runs and documentation |

No other AI coding assistants were used.

---

## 3. Frameworks and tools

| Tool | Version | License | Used for |
|---|---|---|---|
| **Harbor Framework** | `0.25.0` | Apache-2.0 | Running tasks in containers and the official checks (`nop` 0.0, `oracle` 1.0) |
| **Docker Engine** | `29.x`+ | Apache-2.0 | Isolated task containers; tests run with `--network none` |
| **WSL2** | Windows Subsystem for Linux 2 | Microsoft / Linux | Runs Docker and Harbor on Windows machines |
| **uv** | CLI (`>=0.5`) | Apache-2.0 / MIT | Python environment and locked installs (`uv sync --frozen --extra dev`) |
| **git** | System `git` | GPL-2.0 | Isolated worktrees at `cf19179e8e2f`, diffs, `git apply`, and the upstream N1 check |
| **flit_core** | `3.12.0` | BSD-3-Clause | Build backend pinned in each task's `environment/Dockerfile` to install Click offline (`--no-build-isolation --no-deps -e .`) |
| **Python** | `>=3.11` | PSF | Runs the pipeline and reads Click's code structure |
| **typer** | `>=0.9.0` | MIT | The `tessera` / `tess` commands |
| **pydantic** | `>=2.0.0` | MIT | Checking config, task data and check reports |
| **pytest** | `>=7.0.0` (`9.2.0` on host, `9.0.2` in containers) | MIT | Grading tasks, the fixture checks and our own tests |
| **PyYAML** | `>=6.0` | MIT | Reading `config.yaml` / `configs/click.yaml` |
| **rich** | `>=13.0.0` | MIT | Terminal output, reports and the `tessera` menu |
| **ruff** | `>=0.1.0` (`0.17.6` locked) | MIT | Development only: linting |
| **mypy** | `>=1.0.0` (`2.4.1` locked) | MIT | Development only: type checking |
| **pytest-cov** | `>=4.0.0` (`7.1.0` locked) | MIT | Development only: test coverage |
| **google-genai** | `>=1.0.0` | Apache-2.0 | Google's official client for the Gemini API |
| **openai** | `>=3.0.0` | Apache-2.0 | OpenAI's official client for the GPT-6 models (`gpt-6.1-terra`, `gpt-6.1-sol`) |
| **Rune Icons** | npm `runeicons` `0.1.0` | Apache-2.0 | Section icons in the README (`assets/icons/`) |
