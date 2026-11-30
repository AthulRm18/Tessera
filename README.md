<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/tessera-logo-dark.svg">
    <img src="./assets/tessera-logo.svg" width="280" alt="Tessera" />
  </picture>
</p>

<h3 align="center">Automated Coding Task Factory</h3>

**Innodata Frontier AI Hackathon 2026 · Track 1 (`pallets/click` `8.5.1` · Harbor `0.25.0`)**  
**Team:** Infinite Loops

Tessera reads an open-source codebase and automatically **creates, tests, and packages realistic coding tasks** for evaluating AI coding agents in [Harbor](https://harborframework.com) (`0.25.0`). Instead of trusting whatever an AI generates, Tessera runs every task through strict automated checks (from fast syntax checks up to Docker containers and a second blind AI solver) and automatically throws away any task that fails.

---

## Verified Results (`pallets/click` @ `cf19179e8e2f` — Run `2026-11-30__01-25-29`)

| Metric | Result | What It Proves |
|---|---|---|
| **Accepted Tasks** | **5 / 5** (`12` tried, `7` auto-rejected) | Only tasks passing every gate ship ([docs/VALIDATION.md](docs/VALIDATION.md)) |
| **Harbor Container Checks (`nop` / `oracle`)** | **5 / 5** (`0.0` / `1.0`) | Untouched repo fails (`0.0`); reference fix passes (`1.0`) |
| **Mutation Testing (`G6`)** | **100.0%** (`41 / 41` broken edits caught) | Tests catch broken code, not just happy paths (`9/9`, `1/1`, `11/11`, `12/12`, `8/8`) |
| **Existing Suite Safety (`G3`)** | **2,434 / 2,434** passing | None of the 5 tasks break existing Click features |
| **Upstream Novelty (`N1`)** | **5 / 5** novel | Features do not already exist in Click's latest upstream branch |
| **Cross-Task Distinctness** | **5 / 5** unique (`0` overlaps) | Each task's tests fail on every other task's solution |
| **Blind AI Test (`G7` with `gpt-6.1-sol`)** | **4 / 5** solved (`1.0`), **1 / 5** hard (`0.00`) | Second AI tried solving from `instruction.md` alone |
| **Pipeline Tests & Security Scan** | **65 / 65** passed · **0** secrets | Verified across `871` files + full git history |
| **Total Run Cost & Time** | **\$1.2745** est. (`523,237` tok · `3,066.5s`) | Tracked automatically in `runs/click/2026-11-30__01-25-29/` |

---

## How It Works

```mermaid
flowchart LR
    A["1. Scan Codebase\n(target_repo)"] --> B["2. Pick Diverse Ideas\n(Module + Feature Type)"]
    B --> C["3. Write Spec, Fix & Tests\n(instruction.md + patch + pytest)"]
    C --> D["4. Fast Early Checks\n(Real code? >=80% fail on base?)"]
    D --> E["5. Core Proof Gates\n(Apply, Traceability, 2434 Tests, 3x Run)"]
    E --> F["6. Break & Test (G6)\n(Deliberate bugs inside Docker)"]
    F --> G["7. Harbor + Upstream (N1)\n(nop=0.0, oracle=1.0, not upstream)"]
    G --> H["8. Blind AI Solver & Audit\n(Second AI solves from spec only)"]
    H --> I["9. Distinctness & Variety Rules\n(0 overlaps, >=3 multi-module)"]
```

### What the checks mean in plain English
- **Fast Early Reject (`Prechecks`):** Immediately drops empty patches or features that already pass most tests on the untouched repo (saving time and API cost).
- **Harbor `nop` vs `oracle`:** Runs inside a clean Docker container — `nop` (no changes) must score **0.0**, and `oracle` (reference patch applied) must score **1.0**.
- **Mutation Testing (`G6`):** Deliberately breaks lines in our reference fix inside Docker (`--network none`) to prove the new tests actually catch bugs.
- **Blind AI Solver + Audit (`G7`):** A separate, stronger AI model tries to solve the task seeing *only* `instruction.md`. If it scores `< 1.0`, an audit checks whether `instruction.md` was unclear, a test checked an unstated detail, or the AI simply got it wrong (`hard`).
- **Task Variety Rules:** Blocks 5 near-identical "add one keyword option" tasks — enforces different feature types, max 2 per file, and at least 3 tasks that span 2 or more modules/features.

All repo-specific settings live only in [config.yaml](config.yaml) and [configs/click.yaml](configs/click.yaml) — no repo names or paths are hardcoded in pipeline code.

---

## Generated Sample Tasks ([`samples/`](samples/))

| Package | What Feature It Adds | Files Changed (`src/`) | Feature Type | Mutants Caught | `nop` / `oracle` | Blind AI Result |
|---|---|---|---|---:|:---:|---|
| [`task_001_types_parameter_va`](samples/task_001_types_parameter_va/) | Input-only aliases for `click.Choice` values | `types.py` | Validation rules | `9/9` (100%) | `0.0` / `1.0` | Solved `1.0` (2 tries) |
| [`task_002_termui_custom_param`](samples/task_002_termui_custom_param/) | Custom `default_formatter` display for `click.prompt` | `termui.py` | Custom parameter type | `1/1` (100%) | `0.0` / `1.0` | Solved `1.0` (after test audit fix) |
| [`task_006_utils_threshold_or`](samples/task_006_utils_threshold_or/) | Scoped `output_budget` limit for `echo` & errors | `utils.py`, `exceptions.py`, `__init__.py` | Threshold / limit (multi-module) | `11/11` (100%) | `0.0` / `1.0` | Solved `1.0` (1 try) |
| [`task_007_termui_context_or_c`](samples/task_007_termui_context_or_c/) | Scripted FIFO prompt answers via `Context.with_prompt_answers` | `termui.py`, `core.py` | Context chaining (multi-module) | `12/12` (100%) | `0.0` / `1.0` | Solved `1.0` (1 try) |
| [`task_012_types_option_inter`](samples/task_012_types_option_inter/) | Context-local `choice_availability` subset scopes | `types.py`, `globals.py` | Option interaction (multi-module) | `8/8` (100%) | `0.0` / `1.0` | `0.00` (hard: verified solver error) |

Each folder is a complete Harbor `0.25.x` task (`schema_version = "1.4"`): `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh` + `reference.patch`, and `tests/` (`test.sh`, `grade.py`, `fail_to_pass.json`, `pass_to_pass.json`, `tests/feature/`).

---

## Quickstart & Judge Verification

```bash
# 1. Install locked dependencies (requires Python 3.11+, uv, Docker, Harbor 0.25.x)
uv sync --frozen --extra dev

# 2. Run pipeline unit tests (65 offline tests, no API key needed)
uv run pytest tests/ -v

# 3. Verify all 5 sample packages in clean Docker containers (nop=0.0, oracle=1.0)
for pkg in samples/task_*; do
  uv run tessera verify "$pkg"
done

# 4. Run official Harbor 0.25.x commands directly on any sample package
harbor run -p samples/task_001_types_parameter_va -a nop -k 1 -o jobs/nop --no-delete -y
harbor run -p samples/task_001_types_parameter_va -a oracle -k 1 -o jobs/oracle --no-delete -y

# 5. Run the full generation pipeline (requires .env from .env.example)
cp .env.example .env
uv run tessera doctor
uv run tessera run -n 5
```

---

## CLI Commands

| Command | Purpose |
|---|---|
| `uv run tessera doctor` | Check Docker, target image, Harbor `0.25.x`, git, Python, env vars, and disk space |
| `uv run tessera profile` | Run baseline suite and map repository symbols |
| `uv run tessera run -n N` | Generate, validate (`G1–G7`, `N1`, Harbor), and package `N` tasks |
| `uv run tessera run --replay` | Offline replay from cached LLM responses (`TESSERA_REPLAY=1`) |
| `uv run tessera verify PATH` | Re-verify any Harbor task package inside Docker |
| `uv run tessera report` | Print real aggregated metrics from `runs/` |

---

## Documentation

| Document | Contents |
|---|---|
| [docs/TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md) | Full technical write-up: architecture, gates, mutation, variation, and results |
| [docs/VALIDATION.md](docs/VALIDATION.md) | Batch 1 & Batch 2 numbers, rejected tasks, and reproduction steps |
| [docs/MODELS.md](docs/MODELS.md) | Declared AI models (`gpt-6.1-terra`, `gpt-6.1-sol`) and tools used |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Honest engineering limits and real failure modes seen |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture decision log (`D-001`–`D-020`) |
| [docs/TASK_SCHEMA.md](docs/TASK_SCHEMA.md) | Harbor `0.25.x` package layout and grading rules |
| [docs/DEMO.md](docs/DEMO.md) | 5-minute walkthrough script and backup plan |
| [MANUAL_STEPS.md](MANUAL_STEPS.md) | Operational log (zero manual edits to generated task contents) |

---

## Reused Open-Source Components

| Component | Version | License | Purpose |
|---|---|---|---|
| **Harbor Framework** (`harbor`) | `0.25.0` | Apache-2.0 | Standardized task schema and `nop`/`oracle` Docker validation |
| **pallets/click** | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | Target open-source repository |
| **Typer** | `>=0.29.2` | MIT | CLI entry points (`tessera` / `tess`) |
| **Pydantic** | `>=2.14.4` | MIT | Typed config, metadata, and validation report contracts |
| **Rich** | `>=15.0.0` | MIT | Terminal status and compact summary tables |
| **PyYAML** | `>=6.0.4` | MIT | Configuration loading ([config.yaml](config.yaml), [configs/click.yaml](configs/click.yaml)) |
| **pytest** | `>=9.0` | MIT | Pipeline unit tests and Click feature/regression grading |
| **openai** | `>=3.60.0` | Apache-2.0 | OpenAI GPT-6 provider client |
| **google-genai** | `>=3.6.1` | Apache-2.0 | Google Gemini provider client |

---

## Team — Infinite Loops
- **Athul R Mohan** — Pipeline architecture, LLM orchestration & caching, Harbor `0.25.0` packaging, and CLI (`tessera`).
- **Gourinath Sunil** — Validation gates (`G1`–`G7`, `N1`), scoped container mutation testing, and distinctness verification.
- **Atharv Remeshan** — Target repository profiling, Docker/WSL2 containerization, technical documentation, and demo presentation.
