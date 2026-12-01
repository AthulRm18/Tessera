<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/tessera-logo-dark.svg">
    <img src="./assets/tessera-logo.svg" width="280" alt="Tessera" />
  </picture>
</p>

<h3 align="center">Automated Coding Task Factory</h3>

<p align="center">
  Turn an open-source codebase into <b>validated, Harbor-ready coding tasks</b> for evaluating AI coding agents.
</p>

<p align="center">
  <img alt="Harbor 0.25.0" src="https://img.shields.io/badge/Harbor-0.25.0-FF3D7F?style=flat-square">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-918A8C?style=flat-square&logo=python&logoColor=white">
  <img alt="Target pallets/click 8.5.1" src="https://img.shields.io/badge/target-pallets%2Fclick%208.5.1-918A8C?style=flat-square">
  <img alt="Pipeline tests 151 passed" src="https://img.shields.io/badge/pipeline%20tests-151%20passed-2ea44f?style=flat-square">
  <img alt="Accepted tasks 5 of 5" src="https://img.shields.io/badge/accepted%20tasks-5%2F5-2ea44f?style=flat-square">
</p>

<p align="center">
  <b>Innodata Frontier AI Hackathon 2026 · Track 1</b> · Team <b>Infinite Loops</b>
</p>

<p align="center">
  <a href="#check-everything-in-one-command">One-command check</a> ·
  <a href="#verified-results">Results</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#generated-sample-tasks">Samples</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#cli-commands">CLI</a> ·
  <a href="#documentation">Docs</a> ·
  <a href="#team">Team</a>
</p>

---

Tessera reads an open-source codebase and automatically **creates, tests, and packages realistic coding tasks** for evaluating AI coding agents in [Harbor](https://harborframework.com) (`0.25.0`). Instead of trusting whatever an AI generates, Tessera runs every task through strict automated checks (from fast syntax checks up to Docker containers and a second blind AI solver) and automatically rejects any candidate that fails.

## Check Everything in One Command

On any Linux host with Docker (no Python, Harbor or API key needed), from the repository root:

```bash
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" \
  python:3.12-slim bash scripts/clean_container_check.sh
```

It installs everything into a bare `python:3.12-slim` container, clones Click at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, builds the pinned task image, then runs `tessera doctor`, the pipeline unit tests and the official Harbor `nop` / `oracle` checks on all 5 packages in [`samples/`](samples/). Expected: `doctor` all PASS, all tests passed, and `nop = 0.0` / `oracle = 1.0` for every task. Network is used for setup only. Details and caveats: [Run in a fresh Linux container](#quickstart).

## Verified Results

> [!NOTE]
> **`pallets/click` @ `cf19179e8e2f` · Batch 3, run `2026-12-01__10-07-37`.** All metrics below come from `evidence/task_*/validation_report.json` and [`evidence/runs/batch3/run_summary.json`](evidence/runs/batch3/run_summary.json). The 5 packages in `samples/` are exactly what the pipeline produced: **zero manual edits**. Earlier batches are archived under [`evidence/runs/`](evidence/runs/) (Batch 2 needed one manual test edit; see [MANUAL_STEPS.md](MANUAL_STEPS.md)).

| Metric | Result | What It Proves |
|---|---|---|
| **Accepted Tasks** | **5 / 5** (`9` candidates, `4` auto-rejected) | Only tasks passing every gate ship ([docs/VALIDATION.md](docs/VALIDATION.md)) |
| **Harbor Container Checks (`nop` / `oracle`)** | **5 / 5** (`0.0` / `1.0`) | Untouched repo fails (`0.0`); reference fix passes (`1.0`). Re-verified independently with `tessera verify` |
| **Mutation Testing (`G6`)** | **`35 / 36` (`97.2%` overall, `98.3%` mean)** | `11/11`, `4/4`, `11/12`, `3/3`, `6/6` |
| **Existing Suite Safety (`G3`)** | **2,434 / 2,434** passing | None of the 5 tasks break existing Click features |
| **Upstream Novelty (`N1`)** | **5 / 5** novel | Features do not already exist in Click's latest upstream branch |
| **Cross-Task Distinctness** | **5 / 5** unique (`0` overlaps) | Each task's tests fail on every other task's solution |
| **Blind AI Solver (`G7` with `gpt-6.1-sol`)** | **5 / 5** solved (`1.0`, all on the first attempt) | The instructions alone are enough to solve every task |
| **Variety** | **5** behaviour axes · **3** multi-module tasks · **0** scoped `with`-block tasks | Tasks differ in behaviour, not wording |
| **Pipeline Unit Tests & Secret Scan** | **151 / 151** offline passed · **0** secrets | Verified across `tests/` + working tree/git history scan |
| **Total Run Cost & Time** | **\$0.9832** est. (`446,215` tok · `2,673s`) | `46` calls (`2` hits); accepted tasks `$0.4735` (`203,228` tok) |

---

## How It Works

```mermaid
flowchart LR
    A["1. Scan Codebase<br/>(target_repo)"] --> B["2. Pick Diverse Ideas<br/>(Module + Feature Type)"]
    B --> C["3. Write Spec, Fix & Tests<br/>(instruction.md + patch + pytest)"]
    C --> D["4. Fast Early Checks<br/>(Real code? >=80% fail on base?)"]
    D --> E["5. Core Proof Gates<br/>(Apply, Traceability, 2434 Tests, 3x Run)"]
    E --> F["6. Break & Test (G6)<br/>(Deliberate bugs inside Docker)"]
    F --> G["7. Harbor + Upstream (N1)<br/>(nop=0.0, oracle=1.0, not upstream)"]
    G --> H["8. Blind AI Solver + Guard/Audit<br/>(Retry on inconclusive; audit test failures)"]
    H --> I["9. Distinctness & Variety Rules<br/>(0 overlaps, >=3 multi-module)"]
```

### What the checks mean in plain English

| Check | What it does |
|---|---|
| **Fast Early Reject** (`Prechecks`) | Immediately drops empty patches or features that already pass most tests on the untouched repo (saving time and API cost), and tests that rely on private helpers which only the reference solution introduces and `instruction.md` never declares (`Precheck_interface`). |
| **Harbor `nop` vs `oracle`** | Runs inside a clean Docker container: `nop` (no changes) must score **0.0**, and `oracle` (reference patch applied) must score **1.0**. |
| **Mutation Testing** (`G6`) | Deliberately breaks lines in our reference fix inside Docker (`--network none`) to prove the new tests catch broken code. |
| **Blind AI Solver + Inconclusive Guard** (`G7`) | A separate model tries to solve the task seeing *only* `instruction.md`. Empty/synthesis-error solver results are classified `inconclusive` (never `solver_error` or `hard`), skip the fairness audit, and retry once before rejecting (or marking `solver inconclusive` per config); concrete test failures run `G7_audit` (`gpt-6.1-terra`). |
| **Task Variety Rules** | Enforces distinct feature axes, max 2 tasks per `src/` file, at least 3 tasks spanning 2+ modules or features, and at most 2 tasks built as a scoped `with`-block rule. See [docs/TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md#3-variation--anti-homogeneity-strategy). |

Target repo and thresholds come from [config.yaml](config.yaml) and [configs/click.yaml](configs/click.yaml); Click-specific prompts and a Dockerfile template are defaults for Track 1.

---

## Generated Sample Tasks

All five accepted packages live in [`samples/`](samples/).

| Package | What Feature It Adds | Files Changed (`src/`) | Feature Type | Mutants Caught | `nop` / `oracle` | Blind AI Result |
|---|---|---|---|---:|:---:|---|
| [`task_001_types_parameter_va`](samples/task_001_types_parameter_va/) | `aliases=` for `click.Choice`: extra input words that map to existing choices | `types.py` | Validation rules | `11/11` (100%) | `0.0` / `1.0` | Solved `1.0` (1 try) |
| [`task_002_termui_custom_param`](samples/task_002_termui_custom_param/) | `max_invalid_attempts=` for `click.prompt`: stop re-asking after N rejected values | `termui.py` | Custom parameter type | `4/4` (100%) | `0.0` / `1.0` | Solved `1.0` (1 try) |
| [`task_003_decorators_option_inter`](samples/task_003_decorators_option_inter/) | `@exclusive_options(...)` decorator for mutually exclusive options | `decorators.py`, `core.py`, `__init__.py` | Option interaction (multi-module) | `11/12` (92%) | `0.0` / `1.0` | Solved `1.0` (1 try) |
| [`task_007_globals_idempotency`](samples/task_007_globals_idempotency/) | `get_context_chain()` plus help text written once per key and context chain | `globals.py`, `formatting.py` | Idempotency (multi-module) | `3/3` (100%) | `0.0` / `1.0` | Solved `1.0` (1 try) |
| [`task_009_exceptions_context_or_c`](samples/task_009_exceptions_context_or_c/) | Type errors in chained subcommands name the failing command's path | `exceptions.py`, `types.py` | Context / command chaining (multi-module) | `6/6` (100%) | `0.0` / `1.0` | Solved `1.0` (1 try) |

<details>
<summary><b>What's inside each package</b></summary>

Each folder is a complete Harbor `0.25.x` task (`schema_version = "1.4"`):

```text
task_XXX_.../
├── instruction.md
├── task.toml
├── environment/Dockerfile
├── solution/
│   ├── solve.sh
│   └── reference.patch
└── tests/
    ├── test.sh
    ├── grade.py
    ├── fail_to_pass.json
    ├── pass_to_pass.json
    └── feature/
```

</details>

---

## Quickstart

**Prerequisites:** Python `3.11+` for Tessera (Harbor `0.25.0` itself needs Python `3.12+`), `uv`, `git`, `Docker`, and `Harbor 0.25.0` (resolved from `PATH`, or via optional `TESSERA_HARBOR_CMD`, e.g. `TESSERA_HARBOR_CMD="wsl harbor"`).

> [!TIP]
> **No API key needed to verify.** `tessera doctor`, `pytest`, `tessera verify samples/`, `tessera report`, Harbor `nop`/`oracle`, and `tessera run -n 1 --replay` of the archived Batch 2 `task_001` (using bundled `evidence/demo_cache_task001/`, recorded at commit `3b45a54`; verified again on 1 Dec, `Cache hits: 6/6`) all work out of the box with **no `.env` and `OPENAI_API_KEY` empty (`$0`)** (a full 5-task offline replay is not claimed). Live generation (`tessera doctor --live` / `tessera run`) requires your own API key in `.env`.

> [!IMPORTANT]
> **Network at Docker build time only.** Building task containers via `environment/Dockerfile` downloads `pallets/click` at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` from GitHub. All feature, regression, and mutation tests then run **offline (`--network none`)**. Each `task.toml` keeps Harbor's default `network_mode = "public"` because Harbor 0.25's local Docker driver refuses `no-network` ([D-017](docs/DECISIONS.md)); no test needs the network, and the agent cannot fetch the solution because the features are not upstream (`N1`).

> [!WARNING]
> **Windows:** `.gitattributes` keeps task files LF so they run in Linux containers. Committed evidence paths reach 170 characters, so clone into a short folder or use `git clone -c core.longpaths=true ...`.

```bash
# 1. Start in your home folder (avoids read-only dirs such as /mnt/c/WINDOWS/system32), clone Tessera, and prepare target_repo
cd ~
git clone https://github.com/AthulRm18/Tessera.git
cd Tessera
git clone https://github.com/pallets/click.git target_repo
git -C target_repo checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

# 2. Build the pinned Click image used by the G2-G6 and N1 checks (same Dockerfile as every task package)
docker build -t tessera-click-hardened:cf19179 samples/task_001_types_parameter_va/environment

# 3. Install locked dependencies and verify environment ($0, no .env needed)
uv sync --frozen --extra dev
uv run tessera doctor

# 4. Run offline pipeline unit tests ($0)
uv run pytest tests/ -v

# 5. Verify all 5 sample packages in clean Docker containers in one command (nop=0.0, oracle=1.0)
uv run tessera verify samples/

# 6. View committed real validation metrics & per-task evidence ($0)
uv run tessera report

# 7. Offline replay of archived Batch 2's first accepted task (task_001, cached at commit 3b45a54) into a fresh dir ($0)
uv run tessera run -n 1 --replay -o jobs/demo_replay

# 8. Full live generation (requires your own API key in .env copied from .env.example)
#    -o writes runs, packages, samples and evidence into a separate folder and leaves samples/ untouched
#    (Batch 3: 9 candidates, 5 accepted, $0.98, ~45 min)
cp .env.example .env
uv run tessera doctor --live
uv run tessera run -n 5 -o jobs/my_batch
```

<details>
<summary><b>Run in a fresh Linux container</b></summary>

To check the setup from nothing (no Python packages, Harbor or Docker CLI preinstalled), run [scripts/clean_container_check.sh](scripts/clean_container_check.sh) inside a bare `python:3.12-slim` container from the repository root on a Linux host with Docker:

```bash
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock   -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" python:3.12-slim bash scripts/clean_container_check.sh
```

The script installs `git`, the Docker CLI with the Compose and Buildx plugins, `uv` and `harbor==0.25.*`; clones Click at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` into `target_repo`; builds the pinned image; then runs `tessera doctor`, `pytest` and `tessera verify samples/`. It needs network access for setup only.

- Use Python `3.12+`: `harbor==0.25.*` has no release for Python 3.11.
- Mount the repository and `/tmp` at the **same paths** as on the host. Tessera and Harbor start sibling containers through the host Docker daemon, which resolves bind-mount paths on the host.

Verified on 1 Dec 2026 with the Batch 3 samples (Docker `29.3.1`, WSL2 Ubuntu host): `doctor` all PASS, `151 passed`, and `nop=0.0` / `oracle=1.0` for all 5 samples in `480s` ([evidence/clean_container/verify_2026-12-01_batch3.log](evidence/clean_container/verify_2026-12-01_batch3.log)). Earlier runs with the Batch 2 samples: `verify_2026-12-01.log` (`132 passed`, `333s`) and `verify_2026-11-30.log` (`120 passed`, `497s`).

</details>

---

## CLI Commands

| Command | Purpose |
|---|---|
| `uv run tessera ui` | Interactive menu (`/setup`, `/results`, `/samples`, `/verify`, `/replay`; type a number, name or prefix, then Enter): setup check, recorded results, sample browser (gates, instructions, diff), verify and offline replay. Each action shows its equivalent command; Docker actions ask first. Needs an interactive terminal, otherwise it prints the commands and exits. |
| `uv run tessera doctor` | Check Docker, target image, Harbor `0.25.x`, git, Python, disk space (use `--live` to require API keys) |
| `uv run tessera profile` | Run baseline suite and map repository symbols |
| `uv run tessera run -n N [-o DIR]` | Generate, validate (`G1–G7`, `N1`, Harbor), and package `N` tasks (with `-o`, into `DIR` instead of `samples/`) |
| `uv run tessera run -n 1 --replay -o DIR` | Offline replay of archived Batch 2 `task_001` using bundled `evidence/demo_cache_task001/` (`TESSERA_REPLAY=1`) |
| `uv run tessera verify PATH` | Re-verify one package or an entire directory (`samples/`) inside Docker |
| `uv run tessera report` | Render real metrics tables from local `runs/` and committed `evidence/` |

---

## Documentation

| Document | Contents |
|---|---|
| [docs/TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md) | Full technical write-up: architecture, gates, mutation, variation, and results |
| [docs/VALIDATION.md](docs/VALIDATION.md) | Batch 1, 2 and 3 numbers, rejected tasks, and reproduction steps |
| [docs/MODELS.md](docs/MODELS.md) | Declared AI models, coding assistants, and system tools used |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Honest engineering limits (mutant counts, the one surviving mutant, shared model vendor) and real failure modes |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture decision log (`D-001`–`D-031`) |
| [docs/TASK_SCHEMA.md](docs/TASK_SCHEMA.md) | Harbor `0.25.x` package layout and grading rules |
| [docs/DEMO.md](docs/DEMO.md) | 5-minute walkthrough script and offline replay command (figures still from Batch 2) |
| [MANUAL_STEPS.md](MANUAL_STEPS.md) | Operational log: no edits to the Batch 3 samples; Batch 2 history (one surgical `task_012` test edit, now archived) |

---

## Reused Open-Source Components

| Component | Version | License | Purpose |
|---|---|---|---|
| **Harbor Framework** (`harbor`) | `0.25.0` | Apache-2.0 | Standardized task schema and `nop`/`oracle` Docker validation |
| **pallets/click** | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | Target open-source repository |
| **flit_core** | `3.12.0` | BSD-3-Clause | PEP 517 build backend pinned in task Dockerfiles |
| **Typer** | `>=0.9.0` | MIT | CLI entry points (`tessera` / `tess`) |
| **Pydantic** | `>=2.0.0` | MIT | Typed config, metadata, and validation report contracts |
| **Rich** | `>=13.0.0` | MIT | Terminal status, compact summary tables and the `tessera ui` menu |
| **PyYAML** | `>=6.0` | MIT | Configuration loading ([config.yaml](config.yaml), [configs/click.yaml](configs/click.yaml)) |
| **pytest** | `>=7.0.0` | MIT | Pipeline unit tests and Click feature/regression grading |
| **openai** | `>=3.0.0` | Apache-2.0 | OpenAI GPT-6 provider client |
| **google-genai** | `>=1.0.0` | Apache-2.0 | Google Gemini provider client |
| **brainless** component registry | n/a (design reference) | MIT | Layout reference for `tessera ui` ([D-027](docs/DECISIONS.md)); layouts recreated in Rich, no code copied |
| **Figtree** (font) | Bold 700 | SIL OFL 1.1 | Wordmark in [assets/](assets/), outlined to paths (no font file is shipped) |

---

## Team

**Infinite Loops**

| Member | Contributions |
|---|---|
| **Athul R Mohan** | Core pipeline architecture (`factory/`), LLM cache & ledger, CLI (`tessera`), validation gates (`G1`–`G7`, `N1`), Batch 1 & Batch 2 runs/evidence, cross-platform Windows fixes, and README/assets (`Athul`, `Athul R Mohan`, and `AthulRm18`; `4` logo commits co-authored with `copilot-swe-agent[bot]`). |
| **Atharv Remeshan** | Container & sandbox security hardening (`D-022`, `tests/test_security.py`), AST private-API gate `Precheck_interface` (`D-023`, `tests/test_private_api.py`), scoped-context quota (`D-024`, `tests/test_scoped_context_quota.py`), fresh-container verification ([scripts/clean_container_check.sh](scripts/clean_container_check.sh)), `.gitattributes` LF enforcement, `task.toml`/scaffold cleanup (`1c149af`), and the Batch 3 run (`2026-12-01__10-07-37`) promoted to `samples/` with its re-verification and the one-command check (D-029). |
| **Gourinath Sunil** | Validation review, testing support, and presentation/demo preparation (collaborated alongside primary repository workstations; `0` separate git commits). |
