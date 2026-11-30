# VALIDATION.md

Validation is half the score. This file defines every gate precisely and holds the **real** verified results recomputed from `evidence/*/validation_report.json`, `runs/click/2026-11-30__01-25-29/run_summary.json`, and post-audit Docker re-verification (`task_012`).

## Acceptance rule
A task is accepted only if **Prechecks + G1–G6 + Harbor `nop`/`oracle` + N1 + Distinctness/Shape quotas pass**, AND either **G7 solver reaches reward `1.0`** or **G7 Fairness Audit verifies verdict `solver_error` with verbatim quotes in `instruction.md`** (after `(a) instruction_gap` or `(b) overspecified_test` triggers one full gate + solver re-run).

Under the post-Batch-2 `inconclusive` pipeline fix (`classify_g7_inconclusive`), a G7 result with an empty patch, patch apply/`FIND`-block error, empty `failure_output`, or empty `attempts_log` is classified `inconclusive`, skips `G7_audit`, retries the solver once, and then rejects (or marks `solver inconclusive` if configured). Batch 2 (`2026-11-30__01-25-29`) predates that fix.

## Gate definitions
- **Precheck_patch / Precheck_hygiene / Precheck_shape:** Require `>= 1` executable line added under `src/`, ban non-hermetic patterns (network/sleep/tty/unordered sets), and enforce shape diversity quotas (`<= 2` single-kwarg tasks, `>= 3` multi-feature/module tasks).
- **Precheck_interface:** Parses feature tests (AST) and rejects any use of a private `_name` of the target package that only the reference patch introduces and `instruction.md` does not declare (imports, attribute access, `getattr`/`monkeypatch` by name). Private names that already exist at the base commit are recorded as warnings. Added after Batch 2: it rejects the pre-audit `task_012` tests and accepts all 5 submitted samples, with one warning for `task_006` (`click.utils._default_text_stdout`, monkeypatched to simulate a missing stdout). See `tests/test_private_api.py`.
- **Precheck_base_ratio:** Run feature tests on unmodified base (`>= 0.80` fail ratio and `>= 5` `fail_to_pass` tests required; `< 0.50` immediate reject with zero repair).
- **G1 Clean apply:** `git apply --check` + `py_compile` syntax check.
- **G5 Traceability & Completeness:** Every AC maps to tagged tests, zero orphan tests, asserted signatures/error matches appear in `instruction.md`, zero solution leakage.
- **G2 Fail-to-pass:** Organizer checks `(a)` base works, `(b)` feature tests pass with reference patch, `(c)` feature tests fail without feature (never import/syntax errors).
- **G3 No regressions:** All `2,434` baseline Linux `click` tests pass (`pass_to_pass.json`).
- **G4 Determinism:** `3/3` identical passes on feature tests.
- **G6 Scoped Mutation check:** Mutates only lines added under `src/` inside container (`--network none`), threshold `0.70`, 1 repair on survivors.
- **Harbor Official (`0.25.0`):** `harbor run -a nop` -> `0.0`, `harbor run -a oracle` -> `1.0`.
- **N1 Upstream Novelty:** Verifies new symbols absent and feature tests fail on live fetched `origin/HEAD` without patch.
- **G7 Independent Solve & Fairness Audit (`G7_audit`):** Separate stronger model (`gpt-6.1-sol`, 2 attempts) sees only `instruction.md` and base `src/`. Real test failures (`< 1.0`, non-inconclusive) run `G7_audit` (`gpt-6.1-terra`).

## Distinctness & Clean-Room Verify
- **Cross-task distinctness (`5×5`):** Every accepted task's feature tests must fail against every other accepted task's patch (`diagonal = True`, `off-diagonal = False`).
- **Clean-room verify (`tessera verify PACKAGE`):** Validates Harbor schema + runs `nop` (`0.0`) and `oracle` (`1.0`) in Docker from the package folder alone.

---

## Results (Recomputed from `evidence/*/validation_report.json` + Post-Audit Re-Run)

### Run Summary Comparison
| Metric | Archived Batch 1 | Active Submission Batch 2 (`2026-11-30__01-25-29`) |
|---|---|---|
| **Run ID** | `2026-11-30__00-24-41` (`evidence/runs/batch1/`) | `2026-11-30__01-25-29` (`samples/`) |
| **Repo & Base Commit** | `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| **Tasks Planned / Accepted / Rejected** | 5 / 5 / 0 (prior to shape & audit rules) | **12 / 5 / 7 (`41.7%` acceptance rate)** |
| **G6 Mutation Kill Rate (Batch Totals & Mean)** | `39/41` (`95.12%`), mean `96.7%` | **Post-audit: `39/41` (`95.12%`), mean `95.00%`** (`9/9`, `1/1`, `11/11`, `12/12`, `6/8`; historical pre-edit `41/41` = `100.0%`) |
| **Harbor Official `nop` / `oracle`** | 5/5 passed (`0.0` / `1.0`) | **5/5 passed (`0.0` / `1.0`)** |
| **N1 Upstream Novelty** | 5/5 passed | **5/5 passed** |
| **G7 Independent Solver (`gpt-6.1-sol`)** | 2/5 solved (`1.0`, `1.0`, `0.96`, `0.9375`, `0.875`) | **4/5 solved (`1.0`), 1/5 `solver inconclusive (patch application error; no tests were run against a solver patch)`** |
| **Overlapping Pairs Found** | 0 (`5×5` diagonal = True) | **0 (`5×5` diagonal = True)** |
| **Total Tokens / Est. Cost / Wall Time** | 310,602 tok / `$0.4314` / `1609.8s` | **523,237 tok (`56` calls, `1` hit) / `$1.2745` / `3066.51s`** |

### Per-Task Breakdown (Active Submission Batch 2 — `2026-11-30__01-25-29`)
| Task ID | Modules Changed (`src/`) | Axis & Shape | Repairs | G6 Mutants | Harbor `nop`/`ora` | G7 Solver & Audit | Est. Cost (`tokens`) |
|---|---|---|---:|---:|:---:|---|---:|
| `task_001_types_parameter_va` | `src/click/types.py` | `parameter_validation_rules` (`single_feature`) | 1 | `9/9` (100.0%) | `0.0` / `1.0` | `1.0` (2 att) | `$0.145421` (`55,003`) |
| `task_002_termui_custom_param` | `src/click/termui.py` | `custom_param_type` (`single_kwarg_validation`) | 0 | `1/1` (100.0%) | `0.0` / `1.0` | `1.0` (after `overspecified_test` audit) | `$0.131558` (`72,668`) |
| `task_006_utils_threshold_or` | `src/click/utils.py`, `exceptions.py`, `__init__.py` | `threshold_or_limit` (`multi_feature_or_module`) | 1 | `11/11` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.130898` (`52,305`) |
| `task_007_termui_context_or_c` | `src/click/termui.py`, `core.py` | `context_or_command_chaining` (`multi_feature_or_module`) | 0 | `12/12` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.103778` (`43,456`) |
| `task_012_types_option_inter` | `src/click/types.py`, `globals.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | 1 | `6/8` (75.0% post-audit; `8/8` pre-edit) | `0.0` / `1.0` | `solver inconclusive (patch application error; no tests were run against a solver patch)` *(historical pre-fix `validation_report.json` recorded `solver_error` / `hard: solver 0.00`)* | `$0.180093` (`60,461`) |

### Rejected Candidates (Batch 2 — Logged in `evidence/rejected/` & `runs/click/2026-11-30__01-25-29/`)
- `task_003_decorators_option_inter`, `task_010_exceptions_option_inter`, `task_011_core_option_inter`: Rejected at `Precheck_patch` (`Reference patch adds no executable lines under src/`).
- `task_004_core_help_formatt`: Rejected at `Precheck_base_ratio` (`ratio=0.50` < `0.80`, `failed=8`).
- `task_005_shell_completion_context_or_c`: Rejected at `Precheck_shape` (`single_kwarg_validation` disallowed once portfolio quota required multi-feature tasks).
- `task_008_globals_option_inter`: Rejected at `G2` (`7/8` feature tests failed on reference patch after 2 repairs).
- `task_009_shell_completion_option_inter`: Rejected at `Precheck_base_ratio` (`base_fail_ratio=0.39 < 0.50`, `7/18` failed on base, immediate reject with zero repair).

---

## How to reproduce
```bash
# 1. Setup dependencies & check environment
uv sync --frozen --extra dev
uv run tessera doctor

# 2. Verify all 5 sample Harbor task packages in one command
uv run tessera verify samples/

# 3. Official Harbor 0.25.0 validation (in Linux / WSL2 with Docker running)
harbor run -p samples/task_001_types_parameter_va -a nop -k 1 -o jobs/verify_nop --no-delete -y
harbor run -p samples/task_001_types_parameter_va -a oracle -k 1 -o jobs/verify_oracle --no-delete -y

# 4. Offline replay of the first accepted task into a fresh output directory (uses bundled evidence/demo_cache_task001/, $0)
uv run tessera run -n 1 --replay -o jobs/demo_replay

# 5. Live batch generation (requires API key in .env)
uv run tessera run -n 5 --cache-dir runs/cache_batch2
```
