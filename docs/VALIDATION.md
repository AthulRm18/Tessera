# Validation

This page shows how every task is checked and the real results. All numbers are recomputed from `evidence/task_*/validation_report.json` and `evidence/runs/batch*/run_summary.json`.

The submitted tasks in `samples/` come from **Batch 3** (run `2026-12-01__10-07-37`) and have **no manual edits**. Batches 1 and 2 are older runs, kept in `evidence/runs/` for comparison.

**On this page:** [Summary](#summary) · [When a task is accepted](#when-a-task-is-accepted) · [The checks](#the-checks) · [Results](#results) · [Rejected tasks](#rejected-tasks) · [Raw Harbor output](#raw-harbor-output) · [How to reproduce](#how-to-reproduce)

---

## Summary

| Measure | Submitted Batch 3 |
|---|---|
| Tasks accepted | **5 of 9** (4 rejected, `55.6%` accepted) |
| Official Harbor checks | **5/5**: `nop = 0.0`, `oracle = 1.0`, re-checked separately with `tessera verify` |
| Mutation testing | **`35/36`** deliberate bugs caught (`97.22%`) |
| Existing Click tests | **`2,434`** still pass with every solution |
| Not already in Click | **5/5** |
| Tasks overlap | **0** pairs (5×5 check) |
| Blind AI solver | **5/5** solved, all on the first attempt |
| Test wording is fair | **`123/123`** checked error messages use only words from the instructions, the test's own inputs or Click's code ([`evidence/fairness_check.json`](../evidence/fairness_check.json), checked after the run with `scripts/fairness_check.py`) |
| Manual edits | **0** |

---

## When a task is accepted

A task is accepted only if it passes **all** of these: the prechecks, G1–G6, Harbor `nop`/`oracle`, N1, and the overlap and batch-shape rules. On top of that, one of these must be true:

- the blind solver (G7) scores `1.0`, **or**
- the fairness audit finds the solver made a mistake (`solver_error`), backed by exact quotes from `instruction.md`.

If the audit finds the instructions were missing something (`instruction_gap`) or a test was too strict (`overspecified_test`), the task is fixed once and **all** checks plus the solver run again.

**Inconclusive solver results.** Since Batch 2, a solver result with no usable attempt (an empty patch, a patch that would not apply or a `FIND`-block error, empty `failure_output` or empty `attempts_log`) is marked `inconclusive` (`classify_g7_inconclusive`). The audit is skipped, the solver gets one retry, and then the task is rejected (or marked `solver inconclusive`, if configured). Batch 2 (`2026-11-30__01-25-29`) ran before this rule. In Batch 3 it ran live and rejected `task_008_termui_context_or_c`, whose solver returned an empty patch on the first try and on the retry.

---

## The checks

| Check | What it does |
|---|---|
| **Precheck_scope** | Before any AI call, rejects a plan whose title or description names exploit or malware work (`exploit`, `backdoor`, `keylogger`, `reverse shell`, `privilege escalation`, `exfiltrate`), following the Participant Guide's Security Feature Scope rule. Normal security features (password prompts, `hide_input`, tokens, escaping) are allowed. *Added after Batch 3; it passes all 5 `samples/` and every plan title in `evidence/`. Tested in `tests/test_scope_rules.py`.* |
| **Precheck_patch** | The solution must add at least `1` executable line under `src/`. |
| **Precheck_hygiene** | Feature tests may not use network calls, `curl`/`wget` downloads, real credentials (such as `OPENAI_API_KEY` or `~/.aws/credentials`), sleeps or the clock, terminal detection, or unordered sets. Whole-line `#` comments are ignored. |
| **Precheck_shape** | Batch rules: at most `2` "one new keyword argument" tasks, at least `3` tasks that change several features or modules, at most `2` "only inside a `with` block" tasks. |
| **Precheck_patch_hygiene** | Scans only the lines the solution adds for network calls, downloads and real-credential reads, and rejects without repair. Timing and terminal calls are allowed here because Click's own code uses them. *Added after Batch 3; it passes all 5 `samples/` and all 31 `reference.patch` files in `evidence/`. Tested in `tests/test_scope_rules.py`.* |
| **Precheck_interface** | Reads the feature tests and rejects any use of a private `_name` from Click that only the solution adds and `instruction.md` does not mention (imports, attribute access, `getattr`/`monkeypatch` by name). Private names that already exist in Click are only recorded as warnings. *Added after Batch 2. It rejects the original Batch 2 `task_012` tests and accepts the archived Batch 2 samples, with one warning for Batch 2 `task_006` (`click.utils._default_text_stdout`, used to simulate a missing stdout). In Batch 3 it passed all 5 accepted tasks with no warnings. Tested in `tests/test_private_api.py`.* |
| **Precheck_base_ratio** | Runs the feature tests on unchanged Click. At least `0.80` must fail and there must be at least `5` fail-to-pass tests. Below `0.50`, the task is rejected at once with no repair. |
| **G1** Applies cleanly | `git apply --check` plus a Python syntax check (`py_compile`). |
| **G5** Every requirement tested | Each requirement has tagged tests, no test is untied to a requirement, every checked error message appears in `instruction.md`, and the solution does not leak into it. |
| **G2** Fail-to-pass | The base project works, the feature tests pass with the solution, and they fail without it (never with import or syntax errors). |
| **G3** No regressions | All `2,434` existing Linux Click tests still pass (`pass_to_pass.json`). |
| **G4** Same result every time | The feature tests pass `3/3` times. |
| **G6** Mutation testing | Makes small deliberate bugs only in lines added under `src/`, runs them in Docker with no network (`--network none`), needs at least `0.70` caught, and gives 1 repair if some survive. |
| **Harbor** official | `harbor run -a nop` must score `0.0`, `harbor run -a oracle` must score `1.0` (Harbor `0.25.0`). |
| **N1** Not already in Click | The new names are absent, and the feature tests fail, on Click's latest `origin/HEAD` without the solution. |
| **G7** Blind solve | A separate, stronger model (`gpt-6.1-sol`, 2 attempts) sees only `instruction.md` and the base `src/` files. Real test failures (score below `1.0`, not inconclusive) go to the fairness audit (`G7_audit`, `gpt-6.1-terra`). |

**Overlap check (5×5).** Each accepted task's feature tests must fail against every other accepted task's solution: the diagonal passes (`diagonal = True`) and everything else fails (`off-diagonal = False`).

**Clean re-check (`tessera verify PACKAGE`).** Checks the Harbor package format, then runs `nop` (`0.0`) and `oracle` (`1.0`) in Docker using only the package folder.

---

## Results

### All three runs compared

| Measure | Batch 1 (archived) | Batch 2 (archived) | **Batch 3 (submitted)** |
|---|---|---|---|
| **Run ID** | `2026-11-30__00-24-41` (`evidence/runs/batch1/`) | `2026-11-30__01-25-29` (`evidence/runs/batch2/`) | **`2026-12-01__10-07-37`** (`samples/`, `evidence/runs/batch3/`) |
| **Repo and base commit** | `pallets/click` @ `cf19179e8e2f` | `pallets/click` @ `cf19179e8e2f` | `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| **Candidates / accepted / rejected** | 5 / 5 / 0 (before the shape and audit rules existed) | 12 / 5 / 7 (`41.7%`) | **9 / 5 / 4 (`55.6%`)** |
| **Manual edits to accepted tasks** | 0 | 1 (`task_012` test edit, see `MANUAL_STEPS.md`) | **0** |
| **Mutation testing (G6)** | `39/41` (`95.12%`), average `96.7%` | After the edit `39/41` (`95.12%`), average `95.00%` | **`35/36` (`97.22%`), average `98.33%`** (`11/11`, `4/4`, `11/12`, `3/3`, `6/6`) |
| **Harbor `nop` / `oracle`** | 5/5 (`0.0` / `1.0`) | 5/5 (`0.0` / `1.0`) | **5/5 (`0.0` / `1.0`), re-checked separately with `tessera verify`** |
| **Not already in Click (N1)** | 5/5 | 5/5 | **5/5** |
| **Blind solver (G7, `gpt-6.1-sol`)** | 2/5 at `1.0` (`1.0`, `1.0`, `0.96`, `0.9375`, `0.875`) | 4/5 at `1.0`, 1/5 inconclusive | **5/5 at `1.0`, all on the first attempt** |
| **"Only inside a `with` block" tasks** | 0 | 3 | **0** |
| **Overlapping pairs** | 0 (`5×5`) | 0 (`5×5`) | **0 (`5×5`, `distinct = True`)** |
| **Tokens / estimated cost / time** | 310,602 / `$0.4314` / `1609.8s` | 523,237 (`56` calls, `1` cache hit) / `$1.2745` / `3066.51s` | **446,215 (`46` calls, `2` cache hits) / `$0.9832` / `2673.07s`** |

### The 5 submitted tasks (Batch 3)

| Task | Files changed (`src/`) | Kind and shape | Fail-to-pass tests | Mutants caught | Harbor `nop` / `oracle` | Blind solver | Est. cost (tokens) |
|---|---|---|---:|---:|:---:|---|---:|
| `task_001_types_parameter_va` | `types.py` | `parameter_validation_rules` (`single_feature`) | 11 | `11/11` (100.0%) | `0.0` / `1.0` | `1.0` (1st try) | `$0.072685` (`28,790`) |
| `task_002_termui_custom_param` | `termui.py` | `custom_param_type` (`single_kwarg_validation`) | 22 | `4/4` (100.0%) | `0.0` / `1.0` | `1.0` (1st try) | `$0.116338` (`58,152`) |
| `task_003_decorators_option_inter` | `decorators.py`, `core.py`, `__init__.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | 10 | `11/12` (91.7%; survivor `M12_return_val_none`: `return decorator -> return None`) | `0.0` / `1.0` | `1.0` (1st try) | `$0.108272` (`46,339`) |
| `task_007_globals_idempotency` | `globals.py`, `formatting.py` | `idempotency` (`multi_feature_or_module`) | 9 | `3/3` (100.0%) | `0.0` / `1.0` | `1.0` (1st try) | `$0.07677` (`27,717`) |
| `task_009_exceptions_context_or_c` | `exceptions.py`, `types.py` | `context_or_command_chaining` (`multi_feature_or_module`) | 14 | `6/6` (100.0%) | `0.0` / `1.0` | `1.0` (1st try) | `$0.099455` (`42,230`) |

**Automatic repairs before acceptance** (the AI got the exact check failure, at most 2 times, `max_repairs: 2`): `task_001` 0; `task_002`, `task_003`, `task_007` and `task_009` 1 each. No manual edits. All 5 fail completely on unchanged Click (base fail ratio `1.0`), pass G3 (`2,434` existing tests) and G4 (3 identical runs), and pass `Precheck_interface` with no warnings.

### Archived Batch 2 tasks (`2026-11-30__01-25-29`, packages in `evidence/runs/batch2/samples/`)

| Task | Files changed (`src/`) | Kind and shape | Repairs | Mutants caught | Harbor `nop` / `oracle` | Blind solver and audit | Est. cost (tokens) |
|---|---|---|---:|---:|:---:|---|---:|
| `task_001_types_parameter_va` | `src/click/types.py` | `parameter_validation_rules` (`single_feature`) | 1 | `9/9` (100.0%) | `0.0` / `1.0` | `1.0` (2nd try) | `$0.145421` (`55,003`) |
| `task_002_termui_custom_param` | `src/click/termui.py` | `custom_param_type` (`single_kwarg_validation`) | 0 | `1/1` (100.0%) | `0.0` / `1.0` | `1.0` (after an `overspecified_test` audit) | `$0.131558` (`72,668`) |
| `task_006_utils_threshold_or` | `src/click/utils.py`, `exceptions.py`, `__init__.py` | `threshold_or_limit` (`multi_feature_or_module`) | 1 | `11/11` (100.0%) | `0.0` / `1.0` | `1.0` (1st try) | `$0.130898` (`52,305`) |
| `task_007_termui_context_or_c` | `src/click/termui.py`, `core.py` | `context_or_command_chaining` (`multi_feature_or_module`) | 0 | `12/12` (100.0%) | `0.0` / `1.0` | `1.0` (1st try) | `$0.103778` (`43,456`) |
| `task_012_types_option_inter` | `src/click/types.py`, `globals.py` | `option_interaction_or_precedence` (`multi_feature_or_module`) | 1 | `6/8` (75.0% after the edit; `8/8` before) | `0.0` / `1.0` | `solver inconclusive (patch application error; no tests were run against a solver patch)` *(the original `validation_report.json`, from before the inconclusive rule, recorded `solver_error` / `hard: solver 0.00`)* | `$0.180093` (`60,461`) |

---

## Rejected tasks

### Batch 3 (`evidence/rejected/`, `evidence/runs/batch3/run.log`)

| Task | Stopped at | Why |
|---|---|---|
| `task_004_core_help_formatt` | G5 | After 2 repairs, requirement `AC2` still had no test. |
| `task_005_shell_completion_context_or_c` | Precheck_shape | A "one new keyword argument" task; the batch already had one and needed tasks that change several features. |
| `task_006_utils_threshold_or` | Harbor (`Harbor_official`) | Harbor's `nop` run returned `None` (an environment error) instead of `0.0`. It had passed G1–G6 (`12/12` mutants). Not retried. |
| `task_008_termui_context_or_c` | G7 (inconclusive) | The solver returned an empty patch on the first try and the retry (`FIND block not matched verbatim in src/click/termui.py`). It had passed every other check, including N1. |

### Archived Batch 2 (`evidence/runs/batch2/evidence/rejected/`)

| Task | Stopped at | Why |
|---|---|---|
| `task_003_decorators_option_inter`, `task_010_exceptions_option_inter`, `task_011_core_option_inter` | Precheck_patch | The solution added no executable lines under `src/` (`Reference patch adds no executable lines under src/`). |
| `task_004_core_help_formatt` | Precheck_base_ratio | Only half the feature tests failed on unchanged Click (`ratio=0.50` < `0.80`, `failed=8`). |
| `task_005_shell_completion_context_or_c` | Precheck_shape | A "one new keyword argument" task, not allowed once the batch needed multi-feature tasks. |
| `task_008_globals_option_inter` | G2 | After 2 repairs, `7/8` feature tests still failed with the solution. |
| `task_009_shell_completion_option_inter` | Precheck_base_ratio | Only `7/18` feature tests failed on unchanged Click (`base_fail_ratio=0.39 < 0.50`), so it was rejected at once with no repair. |

---

## Raw Harbor output

`evidence/harbor/task_001_types_parameter_va/nop/raw/` and `.../oracle/raw/` hold Harbor's **untouched** job folders from running the two official commands in [How to reproduce](#how-to-reproduce), step 3 (Harbor `0.25.0`, Docker, 2026-12-01). Nothing in them was edited or removed; the runs produced no build caches or other large files. Each holds Harbor's `result.json`, `lock.json` (Harbor version and task digest), the trial log, the oracle agent log, and `verifier/test-stdout.txt`: the full pytest output for the 11 feature tests and the 2,434 existing tests.

**To check our numbers against Harbor's own:** `nop/raw/*/*/verifier/reward.txt` is `0.0` and `oracle/raw/*/*/verifier/reward.txt` is `1.0`, matching `verifier_result.rewards.reward` in each trial `result.json`. Each `verifier/grading_summary.json` is byte-for-byte the same as the `grading_summary.json` one level up. The other four tasks keep only `reward.txt` and `grading_summary.json`, which come from the same grading code. `trial_uri` in each `result.json` shows the local WSL path the run used.

---

## How to reproduce

```bash
# 1. Install and check the setup
uv sync --frozen --extra dev
uv run tessera doctor

# 2. Re-check all 5 submitted tasks in one command
uv run tessera verify samples/

# 3. Run the official Harbor 0.25.0 checks by hand (Linux or WSL2, Docker running)
harbor run -p samples/task_001_types_parameter_va -a nop -k 1 -o jobs/verify_nop --no-delete -y
harbor run -p samples/task_001_types_parameter_va -a oracle -k 1 -o jobs/verify_oracle --no-delete -y

# 4. Replay Batch 2's first accepted task offline from saved AI answers ($0, uses evidence/demo_cache_task001/)
uv run tessera run -n 1 --replay -o jobs/demo_replay_$(date +%Y%m%d-%H%M%S)   # a new folder each time

# 5. Check that every error message the tests check is worded in the task ($0, no Docker, no AI calls)
uv run python scripts/fairness_check.py samples

# 6. Generate a new batch for real (needs an API key in .env; Batch 3 was made with exactly this)
uv run tessera run -n 5 -o jobs/batch3
```

The full setup (cloning Click, building the Docker image) is in the [README](../README.md).
