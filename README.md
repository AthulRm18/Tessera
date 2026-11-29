# Tessera — Automated Coding Task Factory

**Innodata Frontier AI Hackathon 2026 · Track 1 (`pallets/click` `8.5.1` · Harbor `0.25.0`)**  
**Team:** Infinite Loops

Tessera turns a target repository into **solvable, hermetic, behaviourally distinct** feature-development tasks packaged for [Harbor](https://harborframework.com) (`0.25.0`). Instead of trusting LLM output, Tessera enforces **cheapest-first deterministic validation**: any candidate failing early checks, regressions, mutation testing, upstream novelty, or cross-task distinctness is rejected automatically.

---

## Verified Results (`pallets/click` @ `cf19179e8e2f` — Run `2026-11-30__01-25-29`)

| Metric | Result | Evidence |
|---|---:|---|
| **Accepted Tasks** | **5 / 5** (`12` candidates, `7` auto-rejected) | [docs/VALIDATION.md](docs/VALIDATION.md) |
| **Harbor `0.25.0` Matrix (`nop` / `oracle`)** | **5 / 5** (`0.0` / `1.0`) | [samples/](samples/) |
| **G6 Scoped Mutation Kill Rate** | **100.0%** (`41 / 41` mutants killed) | `9/9`, `1/1`, `11/11`, `12/12`, `8/8` |
| **G3 Upstream Regression Protection** | **2,434 / 2,434** passing | `tests/pass_to_pass.json` |
| **N1 Upstream Novelty (`origin/HEAD`)** | **5 / 5** novel (absent upstream) | `validation_report.json` |
| **Cross-Task Behavioural Distinctness** | **5 × 5 diagonal** (`0` overlapping pairs) | [docs/VALIDATION.md](docs/VALIDATION.md) |
| **G7 Blind Solver (`gpt-6.1-sol`)** | **4 / 5** solved (`1.0`), **1 / 5** `hard: solver 0.00` | Verified `solver_error` audit |
| **Pipeline Unit Tests & Security Scan** | **65 / 65** passed · **0** secrets (`871` files + git log) | `uv run pytest tests/ -v` |
| **Total Run Cost & Time** | **\$1.2745** est. (`523,237` tok · `3,066.5s`) | `runs/click/2026-11-30__01-25-29/` |

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["AST Repo Map\n(target_repo)"] --> B["Coverage Grid\n(Module x Axis x Partner)"]
    B --> C["Stage 1 & 2\n(instruction.md + patch + tests)"]
    C --> D["Prechecks & G1\n(src/ exec lines, shape, hygiene, base fail >=80%)"]
    D --> E["G5 / G2 / G3 / G4\n(Traceability, F2P, 2434 regressions, 3x determinism)"]
    E --> F["G6 Mutation\n(Docker --network none, >=70% kill)"]
    F --> G["Harbor 0.25.0 + N1\n(nop=0.0, oracle=1.0, upstream check)"]
    G --> H["G7 Blind Solver & Audit\n(gpt-6.1-sol + fairness verdict)"]
    H --> I["5x5 Distinctness & Portfolio Quotas\n(>=3 multi-module, <=2 single-kwarg)"]
```

- **Fail-fast & self-repairing:** Up to 2 targeted repairs on recoverable gate failures; immediate rejection (`0` repairs) when a feature already exists upstream (`base_fail_ratio < 0.50`) or adds zero executable `src/` lines.
- **Anti-homogeneity quotas:** Enforces distinct behaviour axes, at most 2 tasks per `src/` module, at least 2 interaction-axis tasks, at most 2 single-kwarg tasks, and at least 3 tasks modifying `>= 2` existing features or `src/` modules.
- **Zero repo hardcoding:** All repo settings live in [config.yaml](config.yaml) / [configs/click.yaml](configs/click.yaml).

---

## Generated Harbor Sample Packages ([`samples/`](samples/))

| Package | Summary | `src/` Modules Changed | Axis & Shape | G6 Mutants | `nop` / `oracle` | G7 Solver & Audit |
|---|---|---|---|---:|:---:|---|
| [`task_001_types_parameter_va`](samples/task_001_types_parameter_va/) | Input-only aliases for `click.Choice` values | `types.py` | `parameter_validation_rules` (`single_feature`) | `9/9` (100%) | `0.0` / `1.0` | `1.0` (2 attempts) |
| [`task_002_termui_custom_param`](samples/task_002_termui_custom_param/) | `default_formatter` callback on `click.prompt` | `termui.py` | `custom_param_type` (`single_kwarg_validation`) | `1/1` (100%) | `0.0` / `1.0` | `1.0` (1 att after `overspecified_test` audit) |
| [`task_006_utils_threshold_or`](samples/task_006_utils_threshold_or/) | Scoped `output_budget` for `echo` & `OutputLimitExceeded` | `utils.py`, `exceptions.py`, `__init__.py` | `threshold_or_limit` (`multi_feature_or_module`) | `11/11` (100%) | `0.0` / `1.0` | `1.0` (1 attempt) |
| [`task_007_termui_context_or_c`](samples/task_007_termui_context_or_c/) | Scoped scripted prompt queues via `Context.with_prompt_answers` | `termui.py`, `core.py` | `context_or_command_chaining` (`multi_feature_or_module`) | `12/12` (100%) | `0.0` / `1.0` | `1.0` (1 attempt) |
| [`task_012_types_option_inter`](samples/task_012_types_option_inter/) | Context-local `choice_availability` scope for `Choice` | `types.py`, `globals.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | `8/8` (100%) | `0.0` / `1.0` | `0.00` (2 att; `solver_error` audit verified quotes -> `hard: solver 0.00`) |

Each package strictly follows Harbor `0.25.x` (`schema_version = "1.4"`): `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh` + `reference.patch`, and `tests/` (`test.sh`, `grade.py`, `fail_to_pass.json`, `pass_to_pass.json`, `tests/feature/`).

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
| `uv run tessera profile` | Run baseline suite and build AST symbol map |
| `uv run tessera run -n N` | Plan, generate, validate (`G1–G7`, `N1`, Harbor), and package `N` tasks |
| `uv run tessera run --replay` | Offline replay from disk cache (`TESSERA_REPLAY=1`) |
| `uv run tessera verify PATH` | Clean-room Harbor container re-validation of a package |
| `uv run tessera report` | Print real aggregated metrics from `runs/` |

---

## Documentation

| Document | Contents |
|---|---|
| [docs/TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md) | Architecture, gate design, mutation testing, variation strategy, and results |
| [docs/VALIDATION.md](docs/VALIDATION.md) | Batch 1 & Batch 2 metrics, per-task breakdown, rejected tasks, reproduction steps |
| [docs/MODELS.md](docs/MODELS.md) | Declared model roles (`gpt-6.1-terra`, `gpt-6.1-sol`) and tools register |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Honest engineering limits and observed failure modes |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture decision log (`D-001`–`D-020`) |
| [docs/TASK_SCHEMA.md](docs/TASK_SCHEMA.md) | Harbor `0.25.x` package layout and grading contract |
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
