# TECHNICAL_EXPLANATION.md — Tessera Coding Task Factory

**Project:** Tessera (Innodata Frontier AI Hackathon 2026, Track 1)
**Target Repository:** `pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause)
**Package Runtime:** Harbor Framework `0.25.0` inside isolated Debian Python `3.11` Docker containers

---

## 1. Core Problem & Design Philosophy

Generating code descriptions with an LLM is easy; **proving** that a generated coding benchmark task is novel, unambiguous, deterministic, regression-safe, and reliably graded in a fresh container is the hard engineering problem.

Tessera separates **proposal** (LLM-driven planning, spec authoring, patch/test synthesis, and blind solving) from **acceptance** (deterministic code gates, Dockerized Harbor validation, scoped mutation testing, upstream-novelty verification, and cross-task behavioural distinctness).

```
AST Repo Map ─▶ Coverage Grid (Module × Axis × Partner)
                     │
                     ▼
        Stage 1: instruction.md + Interface Contract
                     │
                     ▼
        Stage 2: reference.patch + tests/feature/*.py
                     │
                     ▼
  ┌──────── Cheapest-First Deterministic Gates (G1–G6) ────────┐
  │ Precheck (exec lines > 0, shape quota, test hygiene)       │
  │   → G1 clean apply → Precheck base fail ratio (>= 0.80)    │
  │   → G5 traceability → G2 fail-to-pass → G3 no regressions  │
  │   → G4 determinism (3 runs) → G6 scoped mutation (>= 70%)  │
  └──────────────────────────┬─────────────────────────────────┘
                             │ (up to 2 targeted repairs; early abort on upstream hits)
                             ▼
      Harbor 0.25.0 Package (`nop = 0.0`, `oracle = 1.0`)
                             │
                             ▼
          N1 Upstream Novelty (Click default branch)
                             │
                             ▼
     G7 Independent Blind Solver + Inconclusive Guard / `G7_audit`
                             │
                             ▼
       5×5 Cross-Task Behavioural Distinctness Matrix
```

---

## 2. Pipeline Architecture & Config Isolation

- **Config-driven target with Track 1 defaults:** Target repo and thresholds come from `config.yaml` (`./target_repo`, base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, test command, timeout `120s`, Docker image `tessera-click-hardened:cf19179`, behaviour axes, gate thresholds, budget limits); Click-specific prompts (`factory/planner.py`, `factory/generator.py`) and the Dockerfile template (`factory/packager.py`) are defaults for Track 1.
- **Portable Harbor discovery (`factory/verify.py`, `factory/generator.py`):** Invokes `harbor` from `PATH` or optional `TESSERA_HARBOR_CMD` (e.g., `wsl harbor`), with a WSL2 fallback on Windows and no user-specific paths or fixed distro flags.
- **Single LLM gateway (`factory/llm.py`):** Every LLM call goes through `call_llm(...)` with environment-variable model routing (`LLM_MODEL`, `LLM_SOLVER_MODEL`), SHA-256 disk caching (normalizing volatile durations, temp worktree paths, timestamps, ports, hex addresses, run IDs, and unordered sets), exponential backoff on `429`/timeouts, and token/cost accounting via `UsageLedger`.
- **Isolated execution:** Every git test and patch evaluation runs inside a disposable git worktree created at `base_ref`, with container execution (`docker run --network none`) for pytest suites and Harbor runs.

---

## 3. Variation & Anti-Homogeneity Strategy

Generating 5 tasks from one repository risks producing 5 cosmetic variations of "add one keyword argument and validate it." Tessera enforces substantive behavioural diversity structurally:

1. **Coverage Grid (`Module × Behaviour Axis × Interaction Partner`):** AST symbol extraction (`factory/repo.py`) pairs distinct `src/click/*.py` modules with distinct non-bugfix axes (`parameter_validation_rules`, `custom_param_type`, `option_interaction_or_precedence`, `help_formatting_behaviour`, `context_or_command_chaining`, `threshold_or_limit`, etc.) and optional cross-module partners.
2. **Hard Portfolio Quotas (`factory/cli.py`, `factory/gates_advanced.py`):**
   - At most **2** accepted tasks per actual modified `src/` module.
   - Distinct actual behaviour axes across the 5 accepted tasks.
   - At least **2** interaction-axis tasks (`option_interaction_or_precedence`, `context_or_command_chaining`).
   - At most **2** tasks of shape `single_kwarg_validation` (only **1** in the final Batch 2 set).
   - At least **3** tasks modifying behaviour across **2 or more existing features or `src/` modules**, classified deterministically from the actual `reference.patch` files and symbol hunks (`task_006`: 3 files; `task_007`: 2 files; `task_012`: 2 files).
   - At most **2** tasks using the **scoped-context pattern** (a rule that applies only inside a `with` block: the reference patch adds a context manager, `ContextVar` or `__enter__`). Once 2 are accepted, the planner and generator are told not to propose the pattern and a further one is rejected as `PortfolioQuota`. *This quota was added after Batch 2 and has not yet run in a live batch* (see below).
3. **N×N Behavioural Distinctness Matrix:** Every accepted task's feature test suite is executed against every other accepted task's reference patch on clean base worktrees. Any off-diagonal pass rejects the later overlapping task immediately. In Batch 2, the 5×5 matrix is the exact identity matrix (`diagonal = True`, 20/20 off-diagonal `False`).

**Known overlap in the submitted Batch 2 set.** Two resemblances are visible on inspection:

- `task_001` (choice aliases) and `task_012` (scoped choice availability) both change `click.Choice` in `types.py`, which the 2-per-module quota allows. They change different behaviour: `task_001` adds new *accepted input tokens* that map onto existing choices (conversion only; help and completion still show canonical values), while `task_012` *removes* choices temporarily and must keep conversion, help/metavar, error messages and shell completion consistent, across threads and async tasks. Neither task's tests pass against the other's patch (distinctness matrix).
- `task_006` (output budget for `echo`), `task_007` (scripted prompt answers) and `task_012` all use the scoped-context pattern. The shared part is the activation mechanism; the rules underneath differ: a cumulative byte limit across streams that must not block exception rendering (`task_006`), FIFO answer queues feeding `prompt`/`confirm` conversion, validation and abort (`task_007`), and a set intersection applied to every `Choice` surface (`task_012`). They touch different modules (`utils`/`exceptions`, `termui`/`core`, `types`/`globals`).

The pipeline classifies this pattern from `reference.patch` (`scoped_context_pattern` in `classify_task_shape`), which flags exactly `task_006`, `task_007` and `task_012` and none of the five Batch 1 tasks. The quota above caps it at 2 per batch for future runs. The submitted samples were **not** regenerated, because that needs a live, paid API run.

---

## 4. Validation Gates, Mutation Testing & Solver Audit

Gates execute **cheapest-first, fail-fast**:

1. **Prechecks (`Precheck_patch`, `Precheck_shape`, `Precheck_hygiene`, `Precheck_base_ratio`):**
   - Rejects empty/`src/`-zero-executable-line diffs before invoking Docker.
   - Enforces portfolio shape requirements early.
   - Bans non-hermetic test patterns (`requests`/`socket`, `time.sleep`, `isatty`, `list(set(...))`).
   - Runs feature tests natively/containerized on unmodified base (`>= 0.80` fail ratio and `>= 5` `fail_to_pass` tests required; `< 0.50` fails immediately with no repair to avoid wasting tokens on already-existing Click features).
2. **G1 (Clean Apply & Syntax):** `git apply --check` + `py_compile`.
3. **G5 (Traceability & Completeness Audit):** Every acceptance criterion (`AC1..ACn`) maps to tagged tests, zero orphan tests, all asserted error substrings/signatures appear in `instruction.md`, and zero solution leaks (`reference.patch` internals) appear in `instruction.md`.
4. **G2 (Fail-to-Pass):** Organizer checks `(a)` baseline works, `(b)` feature tests pass on patched repo, `(c)` feature tests fail cleanly on base (assertion/attribute failures, never collection-time syntax/import errors). Only tests failing on base and passing on patched enter `fail_to_pass.json`.
5. **G3 (No Regressions):** Full upstream Click Linux suite (`2,434` deterministic test node IDs from `configs/click_pass_to_pass.json`) passes with zero new failures after applying the reference patch.
6. **G4 (Determinism):** Feature suite runs `3×` with identical pass outcomes.
7. **G6 (Scoped Container Mutation):** Generates line-level mutants *only* on executable lines added under `src/` (operators across the 5 accepted tasks include `eq_to_neq`, `neq_to_eq`, `gt_to_le`, `lt_to_ge`, `is_none_flip`, `is_not_none_flip`, `not_in_flip`, `raise_remove`, `return_val_none`, `self_fail_remove`), executes them inside the Docker image with `--network none`, and requires `>= 70%` kill rate. Survivors trigger 1 targeted test-strengthening repair.
8. **Official Harbor `0.25.0` Matrix:** Packages clean task directories (no internal Tessera metadata inside the Harbor bundle) and executes official `harbor run -a nop` (`0.0`) and `harbor run -a oracle` (`1.0`).
9. **N1 (Upstream Novelty):** Fetches Click's live upstream default branch (`origin/HEAD`), verifies new symbols do not exist upstream, and confirms feature tests fail against upstream without the patch.
10. **G7 Independent Solver & Fairness Audit (`G7_audit`):**
    - A separate stronger solver model (`gpt-6.1-sol`) receives **only** `instruction.md` and relevant base `src/` files (zero tests, zero patch) with a 2-attempt budget.
    - **Inconclusive guard (post-Batch-2 pipeline fix):** A G7 result with an empty patch, a patch apply or `FIND`-block error, empty `failure_output`, or empty `attempts_log` is classified `inconclusive` (never `solver_error` or `hard`). `G7_audit` does not run; the pipeline retries the solver once and then rejects (or marks `solver inconclusive` per `solver_inconclusive_action`).
    - When concrete test execution fails (`reward < 1.0`, non-inconclusive), `G7_audit` (`gpt-6.1-terra`) classifies `(a) instruction_gap` (amends `instruction.md`, re-runs **all** gates + G7 once), `(b) overspecified_test` (relaxes unstated assertion, re-runs **all** gates + G7 once), or `(c) solver_error` (requires verbatim quotes from `instruction.md`, verified programmatically, accepting the task as `hard: solver 0.xx`).
    - **Batch 2 history & surgical edit (`task_012`):** In Batch 2, `task_002` triggered `(b) overspecified_test` and reached `1.0` after re-running all gates + solver. `task_012_types_option_inter` failed both G7 edit-synthesis attempts (`FIND block not matched verbatim`, empty patch, empty `attempts_log`, empty `failure_output`). Because Batch 2 predated the `inconclusive` pipeline fix, historical `validation_report.json` recorded `solver_error` / `hard: solver 0.00`. Post-run fairness audit also caught two tests asserting private helpers (`_effective_choices`, `_choice_availability_var`); **one surgical test edit after the fairness audit (`task_012`), logged in [MANUAL_STEPS.md](../MANUAL_STEPS.md)**, removed those private assertions while keeping all public checks. `task_012` is labeled **`solver inconclusive (patch application error; no tests were run against a solver patch)`** in [task.toml](../samples/task_012_types_option_inter/task.toml).

---

## 5. Declared Models, Assistants & Reused Open-Source Components

Full declarations are in [docs/MODELS.md](MODELS.md) (`gpt-6.1-terra` for planner/generator/repair/`G7_audit`; `gpt-6.1-sol` for blind G7 solving; Antigravity coding assistant `Gemini 4 Hydrogen`, reasoning level `high`, as reported by the team from the IDE model selector; Claude `claude.ai` chat for planning/prompt drafting/review outside the pipeline).

| Component | Version / Pin | License | Use in Tessera |
|---|---|---|---|
| **Harbor Framework (`harbor`)** | `0.25.0` | Apache-2.0 | Standardized task schema & `nop`/`oracle` Docker verifier |
| **pallets/click** | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | Target open-source repository for generated tasks |
| **flit_core** | `3.12.0` | BSD-3-Clause | Pinned build backend inside task Dockerfiles (`pip install --no-build-isolation --no-deps -e .`) |
| **uv** | CLI | Apache-2.0 / MIT | Locked environment and test execution (`uv sync --frozen --extra dev`) |
| **git** | System | GPL-2.0 | Isolated worktrees, diff synthesis, upstream `N1` checks |
| **Docker Engine & WSL2** | Docker `29.x`+ | Apache-2.0 | Hermetic container builds & cross-platform `--network none` verification |
| **Python** | `>=3.11` | PSF | Runtime and AST inspection |
| **Typer** | `>=0.9.0` | MIT | CLI entry points (`tessera` / `tess`) |
| **Pydantic** | `>=2.0.0` | MIT | Typed configuration, schemas, and validation reports |
| **Rich** | `>=13.0.0` | MIT | Terminal progress and compact summary tables |
| **PyYAML** | `>=6.0` | MIT | `config.yaml` / `configs/click.yaml` loading |
| **pytest** | `>=7.0.0` (`9.2.0` host / `9.0.2` img) | MIT | Unit tests and containerized feature/regression grading |
| **openai** | `>=3.0.0` (`3.60.0`) | Apache-2.0 | OpenAI API SDK for GPT-6 models |
| **google-genai** | `>=1.0.0` | Apache-2.0 | Google GenAI SDK |

---

## 6. Summary Results & Honest Limitations

- **Active Submission Batch (`2026-11-30__01-25-29`):** `12` candidates planned -> `5` accepted, `7` rejected (`41.7%` acceptance rate).
- **Post-audit mutation kill rate (`G6`):** **`39/41` (`95.12%` overall; `95.00%` mean across tasks: `9/9`, `1/1`, `11/11`, `12/12`, `6/8`)** (historical pre-audit Batch 2 `validation_report.json` recorded `41/41` = `100.0%` prior to the `task_012` surgical edit).
- **Container & Novelty:** `5/5` Harbor `nop=0.0` and `oracle=1.0` (verified post-edit on all 5 samples); `5/5` upstream `N1` novel; `5/5` cross-task distinct (`distinct=True`).
- **Blind Solver (`G7`):** `4/5` solved `1.0` (`task_001`, `task_002`, `task_006`, `task_007`); `1/5` (`task_012`) **`solver inconclusive (patch application error; no tests were run against a solver patch)`**.
- **Tokens & Cost (`run_summary.json`):** `56` LLM calls (`1` cache hit), `523,237` tokens (`373,012` input + `150,225` output), estimated cost **`$1.2745`** (`$0.6917` across accepted tasks + planning/rejections), wall time `3,066.51s`.
- **Known limits (full details in [docs/LIMITATIONS.md](LIMITATIONS.md)):**
  - Generator, `G7_audit` (`gpt-6.1-terra`), and `G7_solver` (`gpt-6.1-sol`) share vendor `openai`.
  - `task_002` has only `1` mutant (`1/1`) in `G6` due to its single guard branch addition.
  - On `task_012`, after removing assertions on private symbols, 2 of 8 mutants survive, both on the no-active-scope fallback path (`M02_return_val_none`, `M03_return_val_none`); mutation rate `75%`, above the `70%` threshold.
  - Offline replay of the first accepted task (`task_001_types_parameter_va`, `Cache hits: 6/6`) passes against `runs/cache_batch2` recorded at commit `3b45a54` (with `IMPLEMENTATION_SYSTEM_PROMPT` and `SOLVER_SYSTEM_PROMPT` restored to `3b45a54`); the pytest normalization-before-slicing fix (`21835fe`) is kept and unit-tested (`tests/test_llm.py`); a full 5-task offline replay was not re-proven.
