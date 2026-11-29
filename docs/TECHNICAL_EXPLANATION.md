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
     G7 Independent Blind Solver + Fairness Audit (`G7_audit`)
                             │
                             ▼
       5×5 Cross-Task Behavioural Distinctness Matrix
```

---

## 2. Pipeline Architecture & Config Isolation

- **Zero hardcoded repo knowledge:** All repository specifics (`./target_repo`, base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, test command, timeout `120s`, Docker image `tessera-click-hardened:cf19179`, behaviour axes, gate thresholds, budget limits) live exclusively in `config.yaml` / `configs/click.yaml`.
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
3. **N×N Behavioural Distinctness Matrix:** Every accepted task's feature test suite is executed against every other accepted task's reference patch on clean base worktrees. Any off-diagonal pass rejects the later overlapping task immediately. In Batch 2, the 5×5 matrix is the exact identity matrix (`diagonal = True`, 20/20 off-diagonal `False`).

---

## 4. Validation Gates, Mutation Testing & Solver Audit

Gates execute **cheapest-first, fail-fast**:

1. **Prechecks (`Precheck_patch`, `Precheck_shape`, `Precheck_hygiene`, `Precheck_base_ratio`):**
   - Rejects empty/`src/`-zero-executable-line diffs before invoking Docker.
   - Enforces portfolio shape requirements early.
   - Bans non-hermetic test patterns (`requests`/`socket`, `time.sleep`, `isatty`, `list(set(...))`).
   - Runs feature tests natively/containerized on unmodified base (`>= 80%` must fail and `>= 5` `fail_to_pass` tests required; `< 50%` fails immediately with no repair to avoid wasting tokens on already-existing Click features).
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
    - When `reward < 1.0`, one structured Fairness Audit runs with verdict `(a) instruction_gap` (amends `instruction.md`, re-runs **all** gates + G7 once), `(b) overspecified_test` (relaxes unstated assertion, re-runs **all** gates + G7 once), or `(c) solver_error` (requires verbatim quotes from `instruction.md`, verified programmatically, accepting the task as `hard: solver 0.xx`).
    - In Batch 2, `task_002` triggered `(b) overspecified_test` (test required literal phrase wording not mandated by AC8) and reached `1.0` after re-running all gates + solver; `task_012` triggered `(c) solver_error` (`gpt-6.1-sol` failed SEARCH/REPLACE synthesis twice against `instruction.md`) and passed verification with `oracle = 1.0` and `G6 = 8/8` (`100%`).

---

## 5. Declared Models & Reused Open-Source Components

Full model pins are in `docs/MODELS.md` (`gpt-6.1-terra` for planner/generator/repair/audit; `gpt-6.1-sol` for blind G7 solving).

| Component | Version / Pin | License | Use in Tessera |
|---|---|---|---|
| **Harbor Framework** (`harbor`) | `0.25.0` | Apache-2.0 | Standardized task schema & `nop`/`oracle` Docker verifier |
| **pallets/click** | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | Target open-source repository for generated tasks |
| **Python** | `3.11+` (`3.13` Win / `3.12` WSL2) | PSF | Runtime and AST inspection |
| **Typer** | `>=0.9.0` (`0.29.2`) | MIT | CLI entry points (`tessera` / `tess`) |
| **Pydantic** | `>=2.0.0` (`2.14.4`) | MIT | Typed configuration, schemas, and validation reports |
| **Rich** | `>=13.0.0` (`15.0.0`) | MIT | Terminal progress and compact summary tables |
| **PyYAML** | `>=6.0` (`6.0.4`) | MIT | Repo-agnostic `config.yaml` / `configs/click.yaml` loading |
| **pytest** | `>=7.0.0` (`9.2.0` host / `9.0.2` img) | MIT | Unit tests and containerized feature/regression grading |
| **openai** | `>=3.0.0` (`3.60.0`) | Apache-2.0 | OpenAI API SDK for GPT-6 models |
| **google-genai** | `>=3.0.0` (`3.6.1`) | Apache-2.0 | Google GenAI SDK |
| **Docker Engine & WSL2 Ubuntu** | Docker `29.x` | Apache-2.0 | Hermetic container builds & cross-platform verification |

---

## 6. Summary Results & Honest Limitations

- **Active Submission Batch (`2026-11-30__01-25-29`):** `12` candidates planned -> `5` accepted, `7` rejected (`41.7%` acceptance rate); `41/41` (`100.0%`) mutants killed across accepted tasks; `5/5` Harbor `nop=0.0` and `oracle=1.0`; `5/5` cross-task distinct (`distinct=True`); `4/5` G7 solved `1.0` + `1/5` verified `hard: solver 0.00`; total estimated LLM cost `$1.2745` (`523,237` tokens, `3066.51s`).
- **Known limits (also in `docs/LIMITATIONS.md`):**
  - Generator and G7 solver use distinct model IDs (`gpt-6.1-terra` vs `gpt-6.1-sol`) from the same vendor (`openai`).
  - `task_002` yielded only 1 valid line mutant (`1/1`) in G6 because its patch addition was a single guard branch in `src/click/termui.py`.
  - Cross-platform `--replay` cache normalization before raw `pytest` tail slicing was patched in `21835fe` *after* Batch 2 ran (verified by unit test `test_normalize_before_slicing_prevents_duration_shift`), so Batch 2's pre-fix cache hits `task_001` on WSL2 and misses at `task_002`'s audit slice (`2786cd969102` vs `5fef03768d83`).
