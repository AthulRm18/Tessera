# VALIDATION.md

Validation is half the score. This file defines every gate precisely and holds the **real** verified results from `tessera run`, `tessera verify`, `tessera report`, and manual Harbor `0.25.0` runs.

## Acceptance rule
A task is accepted only if **Prechecks + G1–G6 + Harbor `nop`/`oracle` + N1 + Distinctness/Shape quotas pass**, AND either **G7 solver reaches reward `1.0`** or the **G7 Fairness Audit verifies verdict `solver_error` with verbatim quotes in `instruction.md`** (after `(a) instruction_gap` or `(b) overspecified_test` triggers one full gate + solver re-run).

## Gate definitions
- **Precheck_patch / Precheck_hygiene / Precheck_shape:** Require `>= 1` executable line added under `src/`, ban non-hermetic patterns (network/sleep/tty/unordered sets), and enforce shape diversity quotas (`<= 2` single-kwarg tasks, `>= 3` multi-feature/module tasks).
- **Precheck_base_ratio:** Run feature tests on unmodified base (`>= 0.80` fail ratio and `>= 5` `fail_to_pass` tests required; `< 0.50` immediate reject with zero repair).
- **G1 Clean apply:** `git apply --check` + `py_compile` syntax check.
- **G5 Traceability & Completeness:** Every AC maps to tagged tests, zero orphan tests, asserted signatures/error matches appear in `instruction.md`, zero solution leakage.
- **G2 Fail-to-pass:** Organizer checks `(a)` base works, `(b)` feature tests pass with reference patch, `(c)` feature tests fail without feature (never import/syntax errors).
- **G3 No regressions:** All `2,434` baseline Linux `click` tests pass (`pass_to_pass.json`).
- **G4 Determinism:** `3/3` identical passes on feature tests.
- **G6 Scoped Mutation check:** Mutates only lines added under `src/` inside container (`--network none`), threshold `0.70`, 1 repair on survivors.
- **Harbor Official (`0.25.0`):** `harbor run -a nop` -> `0.0`, `harbor run -a oracle` -> `1.0`.
- **N1 Upstream Novelty:** Verifies new symbols absent and feature tests fail on live fetched `origin/HEAD` without patch.
- **G7 Independent Solve & Fairness Audit (`G7_audit`):** Separate stronger model (`gpt-6.1-sol`, 2 attempts) sees only `instruction.md` and base `src/`. Partial solves (`< 1.0`) run one structured audit (`instruction_gap` / `overspecified_test` / `solver_error`).

## Distinctness & Clean-Room Verify
- **Cross-task distinctness (`5×5`):** Every accepted task's feature tests must fail against every other accepted task's patch (`diagonal = True`, `off-diagonal = False`).
- **Clean-room verify (`tessera verify PACKAGE`):** Validates Harbor schema + runs `nop` (`0.0`) and `oracle` (`1.0`) in Docker from the package folder alone.

---

## Results (Real Runs Only)

### Run Summary Comparison
| Metric | Archived Batch 1 | Active Submission Batch 2 |
|---|---|---|
| **Run ID** | `2026-11-30__00-24-41` (`evidence/runs/batch1/`) | `2026-11-30__01-25-29` (`packages/click/`, `samples/`) |
| **Repo & Base Commit** | `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| **Tasks Planned / Accepted / Rejected** | 5 / 5 / 0 (100.0% — prior to shape & fairness audit rules) | 12 / 5 / 7 (41.7% acceptance rate) |
| **Mean G6 Mutation Kill Rate** | 96.7% (`7/7`, `5/5`, `12/12`, `5/5`, `10/12`) | **100.0%** (`9/9`, `1/1`, `11/11`, `12/12`, `8/8`) |
| **Harbor Official `nop` / `oracle`** | 5/5 passed (`0.0` / `1.0`) | **5/5 passed (`0.0` / `1.0`)** |
| **N1 Upstream Novelty** | 5/5 passed | **5/5 passed** |
| **G7 Independent Solver (`gpt-6.1-sol`)** | 2/5 solved (`1.0`, `1.0`, `0.96`, `0.9375`, `0.875`) | **4/5 solved (`1.0`), 1/5 `hard: solver 0.00` (verified `solver_error`)** |
| **Overlapping Pairs Found** | 0 (`5×5` diagonal = True) | **0 (`5×5` diagonal = True)** |
| **Total Tokens / Est. Cost / Wall Time** | 310,602 tok / `$0.4314` / `1609.8s` | 523,237 tok / `$1.2745` / `3066.5s` |

### Per-Task Breakdown (Active Submission Batch 2 — `2026-11-30__01-25-29`)
| Task ID | Modules Changed (`src/`) | Axis & Shape | Repairs | G6 Mutants | Harbor `nop`/`ora` | G7 Solver & Audit | Est. Cost / Time |
|---|---|---|---:|---:|:---:|---|---:|
| `task_001_types_parameter_va` | `src/click/types.py` | `parameter_validation_rules` (`single_feature`) | 1 | `9/9` (100%) | `0.0` / `1.0` | `1.0` (2 att) | `$0.1454` / `261.1s` |
| `task_002_termui_custom_param` | `src/click/termui.py` | `custom_param_type` (`single_kwarg_validation`) | 0 | `1/1` (100%) | `0.0` / `1.0` | `1.0` (1 att after `overspecified_test` audit) | `$0.1316` / `379.9s` |
| `task_006_utils_threshold_or` | `src/click/utils.py`, `exceptions.py`, `__init__.py` | `threshold_or_limit` (`multi_feature_or_module`) | 1 | `11/11` (100%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.1309` / `242.5s` |
| `task_007_termui_context_or_c` | `src/click/termui.py`, `core.py` | `context_or_command_chaining` (`multi_feature_or_module`) | 0 | `12/12` (100%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.1038` / `184.2s` |
| `task_012_types_option_inter` | `src/click/types.py`, `globals.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | 1 | `8/8` (100%) | `0.0` / `1.0` | `0.00` (2 att, `solver_error` audit verified quotes -> `hard: solver 0.00`) | `$0.1801` / `335.8s` |

### Rejected Candidates (Batch 2 — Logged in `evidence/rejected/` & `runs/click/2026-11-30__01-25-29/`)
- `task_003_decorators_option_inter`, `task_010_exceptions_option_inter`, `task_011_core_option_inter`: Rejected at `Precheck_patch` (`Reference patch adds no executable lines under src/`).
- `task_004_core_help_formatt`: Rejected at `Precheck_base_ratio` (`ratio=0.50 < 0.80`, `8/16` failed on base).
- `task_005_shell_completion_context_or_c`: Rejected at `Precheck_shape` (`single_kwarg_validation` disallowed once portfolio quota required multi-feature tasks).
- `task_008_globals_option_inter`: Rejected at `G2` (`7/8` feature tests failed on reference patch after 2 repairs).
- `task_009_shell_completion_option_inter`: Rejected at `Precheck_base_ratio` (`base_fail_ratio=0.39 < 0.50`, `7/18` failed on base, immediate reject with zero repair).

---

## How to reproduce
```bash
# 1. Setup dependencies & check environment
uv sync --frozen --extra dev
uv run tessera doctor

# 2. Verify all 5 sample Harbor task packages cleanly
for t in task_001_types_parameter_va task_002_termui_custom_param task_006_utils_threshold_or task_007_termui_context_or_c task_012_types_option_inter; do
  uv run tessera verify "samples/$t"
done

# 3. Official Harbor 0.25.0 validation (in Linux / WSL2 with Docker running)
harbor run -p samples/task_001_types_parameter_va -a nop -k 1 -o jobs/verify_nop --no-delete -y
harbor run -p samples/task_001_types_parameter_va -a oracle -k 1 -o jobs/verify_oracle --no-delete -y

# 4. Run full live batch generation (requires LLM API key in .env)
uv run tessera run -n 5 --cache-dir runs/cache_batch2

# 5. View aggregated real metrics from run logs
uv run tessera report
```
