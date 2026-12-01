# VALIDATION.md

Validation is half the score. This file defines every gate precisely and holds the **real** verified results recomputed from `evidence/task_*/validation_report.json` and `evidence/runs/batch*/run_summary.json`. The submitted `samples/` are **Batch 3** (`2026-12-01__10-07-37`), produced with zero manual edits. Batches 1 and 2 are archived under `evidence/runs/`.

## Acceptance rule
A task is accepted only if **Prechecks + G1–G6 + Harbor `nop`/`oracle` + N1 + Distinctness/Shape quotas pass**, AND either **G7 solver reaches reward `1.0`** or **G7 Fairness Audit verifies verdict `solver_error` with verbatim quotes in `instruction.md`** (after `(a) instruction_gap` or `(b) overspecified_test` triggers one full gate + solver re-run).

Under the post-Batch-2 `inconclusive` pipeline fix (`classify_g7_inconclusive`), a G7 result with an empty patch, patch apply/`FIND`-block error, empty `failure_output`, or empty `attempts_log` is classified `inconclusive`, skips `G7_audit`, retries the solver once, and then rejects (or marks `solver inconclusive` if configured). Batch 2 (`2026-11-30__01-25-29`) predates that fix; in Batch 3 it ran live and rejected `task_008_termui_context_or_c` after an empty solver patch on both the first try and the retry.

## Gate definitions
- **Precheck_scope:** Before any LLM call, rejects a plan whose title or description names exploit or malware work (`exploit`, `backdoor`, `keylogger`, `reverse shell`, `privilege escalation`, `exfiltrate`), per the Participant Guide's Security Feature Scope rule. Ordinary security features (password prompts, `hide_input`, tokens, escaping) are allowed. Added after Batch 3: it passes all 5 `samples/` and every plan title in `evidence/`. See `tests/test_scope_rules.py`.
- **Precheck_patch / Precheck_hygiene / Precheck_shape:** Require `>= 1` executable line added under `src/`, ban non-hermetic patterns in feature tests (network calls, `curl`/`wget` downloads, real-credential reads such as `OPENAI_API_KEY` or `~/.aws/credentials`, sleep/wall-clock, tty, unordered sets; whole-line `#` comments are ignored), and enforce shape diversity quotas (`<= 2` single-kwarg tasks, `>= 3` multi-feature/module tasks, `<= 2` scoped-context `with`-block tasks).
- **Precheck_patch_hygiene:** Scans only the lines the reference patch adds for network calls, download commands and real-credential reads, and rejects without repair. Timing and terminal calls are not checked here because Click's own code uses them. Added after Batch 3: it passes all 5 `samples/` and all 31 `reference.patch` files in `evidence/`. See `tests/test_scope_rules.py`.
- **Precheck_interface:** Parses feature tests (AST) and rejects any use of a private `_name` of the target package that only the reference patch introduces and `instruction.md` does not declare (imports, attribute access, `getattr`/`monkeypatch` by name). Private names that already exist at the base commit are recorded as warnings. Added after Batch 2: it rejects the pre-audit Batch 2 `task_012` tests and accepts the archived Batch 2 samples, with one warning for Batch 2 `task_006` (`click.utils._default_text_stdout`, monkeypatched to simulate a missing stdout). In Batch 3 it ran live and passed all 5 accepted tasks with no warnings. See `tests/test_private_api.py`.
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

## Raw Harbor output (task_001)
`evidence/harbor/task_001_types_parameter_va/nop/raw/` and `.../oracle/raw/` hold Harbor's **untouched** job folders from running the two official commands in "How to reproduce" step 3 (Harbor `0.25.0`, Docker, 2026-12-01). Nothing in them was edited, and nothing was removed: the runs produced no build caches or other large files. Each holds Harbor's `result.json`, `lock.json` (Harbor version and task digest), the trial log, the oracle agent log, and `verifier/test-stdout.txt`, the full pytest output for the 11 feature tests and the 2,434 pass-to-pass regression tests.

To check our summaries against Harbor: `nop/raw/*/*/verifier/reward.txt` is `0.0` and `oracle/raw/*/*/verifier/reward.txt` is `1.0`, matching `verifier_result.rewards.reward` in each trial `result.json`. Each `verifier/grading_summary.json` is byte-for-byte the same as the `grading_summary.json` one level up. The other four tasks keep only `reward.txt` and `grading_summary.json`, which come from the same verifier code path. `trial_uri` in each trial `result.json` shows the local WSL path the run used.

---

## Results (Recomputed from `evidence/task_*/validation_report.json` and `evidence/runs/batch*/run_summary.json`)

### Run Summary Comparison
| Metric | Archived Batch 1 | Archived Batch 2 | **Submitted Batch 3** |
|---|---|---|---|
| **Run ID** | `2026-11-30__00-24-41` (`evidence/runs/batch1/`) | `2026-11-30__01-25-29` (`evidence/runs/batch2/`) | **`2026-12-01__10-07-37`** (`samples/`, `evidence/runs/batch3/`) |
| **Repo & Base Commit** | `pallets/click` @ `cf19179e8e2f` | `pallets/click` @ `cf19179e8e2f` | `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| **Candidates / Accepted / Rejected** | 5 / 5 / 0 (prior to shape & audit rules) | 12 / 5 / 7 (`41.7%`) | **9 / 5 / 4 (`55.6%`)** |
| **Manual edits to accepted packages** | 0 | 1 (`task_012` test edit, `MANUAL_STEPS.md`) | **0** |
| **G6 Mutation Kill Rate** | `39/41` (`95.12%`), mean `96.7%` | Post-audit `39/41` (`95.12%`), mean `95.00%` | **`35/36` (`97.22%`), mean `98.33%`** (`11/11`, `4/4`, `11/12`, `3/3`, `6/6`) |
| **Harbor Official `nop` / `oracle`** | 5/5 (`0.0` / `1.0`) | 5/5 (`0.0` / `1.0`) | **5/5 (`0.0` / `1.0`), re-verified independently with `tessera verify`** |
| **N1 Upstream Novelty** | 5/5 | 5/5 | **5/5** |
| **G7 Independent Solver (`gpt-6.1-sol`)** | 2/5 at `1.0` (`1.0`, `1.0`, `0.96`, `0.9375`, `0.875`) | 4/5 at `1.0`, 1/5 inconclusive | **5/5 at `1.0`, all on the first attempt** |
| **Scoped `with`-block tasks** | 0 | 3 | **0** |
| **Overlapping Pairs** | 0 (`5×5`) | 0 (`5×5`) | **0 (`5×5`, `distinct = True`)** |
| **Tokens / Est. Cost / Wall Time** | 310,602 / `$0.4314` / `1609.8s` | 523,237 (`56` calls, `1` hit) / `$1.2745` / `3066.51s` | **446,215 (`46` calls, `2` hits) / `$0.9832` / `2673.07s`** |

### Per-Task Breakdown (Submitted Batch 3 — `2026-12-01__10-07-37`)
| Task ID | Modules Changed (`src/`) | Axis & Shape | `fail_to_pass` | G6 Mutants | Harbor `nop`/`ora` | G7 Solver | Est. Cost (`tokens`) |
|---|---|---|---:|---:|:---:|---|---:|
| `task_001_types_parameter_va` | `types.py` | `parameter_validation_rules` (`single_feature`) | 11 | `11/11` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.072685` (`28,790`) |
| `task_002_termui_custom_param` | `termui.py` | `custom_param_type` (`single_kwarg_validation`) | 22 | `4/4` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.116338` (`58,152`) |
| `task_003_decorators_option_inter` | `decorators.py`, `core.py`, `__init__.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | 10 | `11/12` (91.7%; survivor `M12_return_val_none`: `return decorator -> return None`) | `0.0` / `1.0` | `1.0` (1 att) | `$0.108272` (`46,339`) |
| `task_007_globals_idempotency` | `globals.py`, `formatting.py` | `idempotency` (`multi_feature_or_module`) | 9 | `3/3` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.07677` (`27,717`) |
| `task_009_exceptions_context_or_c` | `exceptions.py`, `types.py` | `context_or_command_chaining` (`multi_feature_or_module`) | 14 | `6/6` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.099455` (`42,230`) |

Automatic pipeline repairs before acceptance (structured gate feedback, `max_repairs: 2`): `task_001` 0; `task_002`, `task_003`, `task_007`, `task_009` 1 each. No manual edits. All 5 fail completely on the untouched repository (`Precheck_base_ratio` fail ratio `1.0`), pass `G3` (`2,434` regression tests) and `G4` (3 identical runs), and pass `Precheck_interface` with no warnings.

### Rejected Candidates (Batch 3 — `evidence/rejected/` and `evidence/runs/batch3/run.log`)
- `task_004_core_help_formatt`: Rejected at `G5` after 2 repairs (`AC2` not covered by any test).
- `task_005_shell_completion_context_or_c`: Rejected at `Precheck_shape` (`single_kwarg_validation` shape; the portfolio already held one and needed multi-feature tasks).
- `task_006_utils_threshold_or`: Rejected at `Harbor_official` (`nop` reward `None`, i.e. Harbor reported an environment error instead of `0.0`). It had passed `G1`–`G6` (`12/12` mutants). Not retried.
- `task_008_termui_context_or_c`: Rejected by the `G7` inconclusive guard (empty solver patch on the first try and the retry: `FIND block not matched verbatim in src/click/termui.py`). It had passed every other gate, including `N1`.

### Archived Batch 2 Per-Task Breakdown (`2026-11-30__01-25-29`, packages in `evidence/runs/batch2/samples/`)
| Task ID | Modules Changed (`src/`) | Axis & Shape | Repairs | G6 Mutants | Harbor `nop`/`ora` | G7 Solver & Audit | Est. Cost (`tokens`) |
|---|---|---|---:|---:|:---:|---|---:|
| `task_001_types_parameter_va` | `src/click/types.py` | `parameter_validation_rules` (`single_feature`) | 1 | `9/9` (100.0%) | `0.0` / `1.0` | `1.0` (2 att) | `$0.145421` (`55,003`) |
| `task_002_termui_custom_param` | `src/click/termui.py` | `custom_param_type` (`single_kwarg_validation`) | 0 | `1/1` (100.0%) | `0.0` / `1.0` | `1.0` (after `overspecified_test` audit) | `$0.131558` (`72,668`) |
| `task_006_utils_threshold_or` | `src/click/utils.py`, `exceptions.py`, `__init__.py` | `threshold_or_limit` (`multi_feature_or_module`) | 1 | `11/11` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.130898` (`52,305`) |
| `task_007_termui_context_or_c` | `src/click/termui.py`, `core.py` | `context_or_command_chaining` (`multi_feature_or_module`) | 0 | `12/12` (100.0%) | `0.0` / `1.0` | `1.0` (1 att) | `$0.103778` (`43,456`) |
| `task_012_types_option_inter` | `src/click/types.py`, `globals.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | 1 | `6/8` (75.0% post-audit; `8/8` pre-edit) | `0.0` / `1.0` | `solver inconclusive (patch application error; no tests were run against a solver patch)` *(historical pre-fix `validation_report.json` recorded `solver_error` / `hard: solver 0.00`)* | `$0.180093` (`60,461`) |

### Archived Batch 2 Rejected Candidates (`evidence/runs/batch2/evidence/rejected/`)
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

# 2. Verify all 5 sample Harbor task packages in one command (Batch 3)
uv run tessera verify samples/

# 3. Official Harbor 0.25.0 validation (in Linux / WSL2 with Docker running)
harbor run -p samples/task_001_types_parameter_va -a nop -k 1 -o jobs/verify_nop --no-delete -y
harbor run -p samples/task_001_types_parameter_va -a oracle -k 1 -o jobs/verify_oracle --no-delete -y

# 4. Offline replay of Batch 2's first accepted task into a fresh output directory (uses bundled evidence/demo_cache_task001/, $0)
uv run tessera run -n 1 --replay -o jobs/demo_replay

# 5. Live batch generation into a separate folder (requires API key in .env; Batch 3 used exactly this)
uv run tessera run -n 5 -o jobs/batch3
```
