# Technical explanation

**Tessera** turns a codebase into verified coding tasks for testing AI coding agents. Innodata Frontier AI Hackathon 2026, Track 1.

| | |
|---|---|
| **Target codebase** | `pallets/click` `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (BSD-3-Clause) |
| **Output** | Harbor Framework `0.25.0` task packages, run in Debian Python `3.11` Docker containers |
| **Submitted run** | Batch 3, run `2026-12-01__10-07-37`: 9 candidates, 5 accepted, 4 rejected, no manual edits |

**On this page:** [1. The idea](#1-the-idea) · [2. How a task is made](#2-how-a-task-is-made) · [3. How the code is built](#3-how-the-code-is-built) · [4. Keeping the tasks different](#4-keeping-the-tasks-different) · [5. The checks](#5-the-checks) · [6. Models and reused software](#6-models-and-reused-software) · [7. Results](#7-results) · [8. Known limits](#8-known-limits)

---

## 1. The idea

Asking an AI to write a coding task is easy. The hard part is **proving the task is good**: the feature is new, the instructions are clear, the tests give the same answer every time, nothing that already works breaks, and it all runs in a fresh container.

So Tessera splits the work into two halves:

| Half | Who does it | What happens |
|---|---|---|
| **Propose** | AI | Plan a task, write the instructions, the reference solution and the tests. Later, a separate AI tries to solve the task blind. |
| **Accept** | Plain code, no AI | Fixed checks, the official Harbor checks in Docker, mutation testing, a check that the feature is not already in Click, and a check that the tasks don't overlap. |

A task is kept only if it passes **every** check. Anything else is thrown away and recorded.

---

## 2. How a task is made

```
Map Click's code ─▶ Grid of (module × kind of behaviour × partner module)
                         │
                         ▼
   Step 1: write instruction.md and the interface contract
                         │
                         ▼
   Step 2: write reference.patch and tests/feature/*.py
                         │
                         ▼
   ┌──────── Cheap checks first, stop at the first failure ───────┐
   │ Prechecks → G1 applies cleanly → base fail ratio ≥ 0.80      │
   │ → G5 every requirement tested → G2 fail-to-pass              │
   │ → G3 no regressions → G4 same result 3 times                 │
   │ → G6 mutation testing (≥ 70% caught)                         │
   └──────────────────────────┬───────────────────────────────────┘
                              │ up to 2 automatic repairs
                              ▼
   Harbor 0.25.0 package: nop = 0.0, oracle = 1.0
                              │
                              ▼
   N1: the feature is not in Click's latest code
                              │
                              ▼
   G7: a separate AI solves it from the instructions alone
                              │
                              ▼
   5×5 check: no two accepted tasks overlap
```

In words:

1. **Map the code.** Read Click's source (`factory/repo.py` extracts its symbols) and build a grid of *module × kind of behaviour × partner module*. Each task comes from a different cell of the grid.
2. **Write the task.** The AI writes `instruction.md` (the only file the agent under test will see) and an interface contract.
3. **Write the solution and tests.** The AI writes `reference.patch` and the feature tests.
4. **Run the checks, cheapest first.** If a check fails, the AI gets the exact failure and may repair the task up to 2 times. If the feature turns out to exist in Click already, the task stops at once.
5. **Package and verify.** Build the Harbor package and run the official checks.
6. **Check it is new, solvable and different** (N1, G7 and the 5×5 overlap check).

---

## 3. How the code is built

- **Settings live in config, not code.** The target repo (`./target_repo`), base commit, test command, `120s` timeout, Docker image (`tessera-click-hardened:cf19179`), behaviour kinds, check thresholds and budget limits all come from `config.yaml`. The Click-specific prompts (`factory/planner.py`, `factory/generator.py`) and the Dockerfile template (`factory/packager.py`) are the Track 1 defaults.
- **Harbor is found automatically** (`factory/verify.py`, `factory/generator.py`): from `PATH`, or from `TESSERA_HARBOR_CMD` (for example `wsl ~/.local/bin/harbor`), with a WSL2 fallback on Windows that finds Harbor in `~/.local/bin` by itself. No user-specific paths.
- **One door for all AI calls** (`factory/llm.py`). Every call goes through `call_llm(...)`. Model names come from environment variables (`LLM_MODEL`, `LLM_SOLVER_MODEL`). Every answer is cached on disk by a SHA-256 key; the key ignores things that change between runs (durations, temp paths, timestamps, ports, memory addresses, run IDs, set order). Rate-limit (`429`) errors and timeouts are retried with growing waits. Tokens and cost go into a usage ledger (`UsageLedger`).
- **Everything runs in isolation.** Each patch and test run happens in a throwaway git worktree at the base commit (`base_ref`). Test suites and Harbor runs happen in Docker with the network turned off (`docker run --network none`).

---

## 4. Keeping the tasks different

Five tasks from one codebase could easily turn into five copies of "add one keyword argument and validate it". Tessera prevents that with three things.

**1. The grid.** Each task pairs a different `src/click/*.py` module with a different kind of behaviour (for example `parameter_validation_rules`, `custom_param_type`, `option_interaction_or_precedence`, `help_formatting_behaviour`, `context_or_command_chaining`, `threshold_or_limit`), and optionally a second module. Bug fixes are not allowed.

**2. Hard rules for the batch** (`factory/cli.py`, `factory/gates_advanced.py`). They are checked against the real `reference.patch`, not the plan:

| Rule | Submitted Batch 3 |
|---|---|
| At most **2** accepted tasks change the same `src/` module | Met |
| Every accepted task has a different kind of behaviour | Met (5 different kinds) |
| At least **2** tasks are about how options or commands interact | Met (`task_003`, `task_009`) |
| At most **2** tasks are the simple "one new keyword argument" shape (`single_kwarg_validation`) | **1** (`task_002`); a second one, `task_005`, was rejected for this |
| At least **3** tasks change **2 or more** existing features or modules | **3** (`task_003`: 3 files, `task_007`: 2 files, `task_009`: 2 files) |
| At most **2** tasks use the "rule that applies only inside a `with` block" pattern (a context manager, `ContextVar` or `__enter__`) | **0**. Added after Batch 2. Once 2 are accepted, the AI is told not to propose more, and any further one is rejected as `PortfolioQuota`. |

**3. The overlap check.** Each accepted task's tests are run against every other accepted task's solution, on a clean copy of Click. If another task's solution passes a task's tests, the tasks overlap and the later one is rejected. In Batch 3 (as in Batch 2) the 5×5 result is a perfect diagonal: each task passes only its own tests (`diagonal = True`), and all `20/20` cross-pairs fail.

### The 5 submitted tasks

| Task | What it adds | Kind of change |
|---|---|---|
| `task_001` | `Choice(aliases=...)`: extra words that map to an existing choice, using the same case and context rules | A new input mapping in one type |
| `task_002` | `prompt(max_invalid_attempts=N)`: stop asking after N bad answers, keeping the existing error display and abort | A limit on an interactive loop |
| `task_003` | `@exclusive_options("a", "b")`: refuse a command line that uses two options from one group, whichever side of `@command` it is placed | A new decorator that works with parsing and parameter sources |
| `task_007` | `get_context_chain()` plus a formatter method that writes a piece of text only once per key and context chain | A new inspection API plus repeat-safe output |
| `task_009` | Type errors inside a chain of commands name the full path of the subcommand that failed | Changed error messages across `exceptions` and `types` |

Batch 3's `task_001` and the archived Batch 2 `task_001` both add `Choice` aliases, because Batch 3 picked the same grid cell again. It is the only submitted task that overlaps an archived one.

### Why these features are realistic

The pipeline picks tasks from the grid, not from Click's issue tracker. To check whether real users want these features, we searched `pallets/click` issues and pull requests on 1 Dec 2026, after the tasks were made. We list only issues we opened and read. Where we found none, we say so.

| Task | Why a user would want it | Real Click request? |
|---|---|---|
| `task_003` `@exclusive_options` | Many CLIs have options that must not be used together, such as reading input from `--file` or `--stream`. Today each command checks this by hand. | **Yes, often.** [#257](https://github.com/pallets/click/issues/257) (37 comments) asks for exactly this; [#509](https://github.com/pallets/click/issues/509), [#2252](https://github.com/pallets/click/issues/2252) and [#2342](https://github.com/pallets/click/issues/2342) ask again. Click's maintainers chose not to add it and point users to the `cloup` and `click-option-group` extensions. The need is real; the task adds it to Click itself, which upstream declined. |
| `task_001` `Choice(aliases=...)` | Users type short or alternate names (`dev` for `development`) and the program should still get the real value. | **Related, not direct.** Merged PR [#2796](https://github.com/pallets/click/pull/2796) made `Choice` accept friendlier typed forms of its values (for example `also-one` for `ALSO_ONE`). We found no issue asking for any-word aliases. |
| `task_002` `prompt(max_invalid_attempts=N)` | `click.prompt` asks again forever while the input is invalid. Interactive tools often give up after a few wrong answers. | **None found.** [#366](https://github.com/pallets/click/issues/366) asked for re-asking on invalid input, which Click already does; it does not ask for a limit. |
| `task_009` subcommand path in chained errors | With `chain=True`, several subcommands run in one go. An error that does not name the failing subcommand leaves the user guessing. | **None found.** |
| `task_007` `get_context_chain()` + `write_text_once` | Custom help formatters that run more than once could avoid printing the same note twice. | **None found.** This is the least realistic of the five; see [LIMITATIONS.md](LIMITATIONS.md) item 17. |

### History: overlap in the archived Batch 2

Looking at Batch 2 (`evidence/runs/batch2/samples/`) showed two resemblances:

- `task_001` (choice aliases) and `task_012` (choices available only in a scope) both change `click.Choice` in `types.py`, which the 2-per-module rule allows. Their behaviour differs: `task_001` adds new *accepted words* that map to existing choices (conversion only; help and completion still show the real values), while `task_012` *removes* choices for a while and must keep conversion, help, error messages and shell completion consistent across threads and async tasks. Neither task's tests pass with the other's solution.
- `task_006` (output budget for `echo`), `task_007` (scripted prompt answers) and `task_012` all used the "only inside a `with` block" pattern. The rules underneath differ: a total byte limit across streams that must not block error output (`task_006`), first-in-first-out answer queues for `prompt`/`confirm` (`task_007`), and a filter applied to every `Choice` surface (`task_012`). They touch different modules (`utils`/`exceptions`, `termui`/`core`, `types`/`globals`).

The pipeline detects this pattern from `reference.patch` (`scoped_context_pattern` in `classify_task_shape`). It flags exactly `task_006`, `task_007` and `task_012`, and none of the five Batch 1 tasks. We then added the "at most 2" rule and generated Batch 3 with it on: none of the 5 new tasks uses the pattern (`tests/test_scoped_context_quota.py` checks both batches).

---

## 5. The checks

Checks run **cheapest first** and stop at the first failure, so expensive steps (Docker, AI calls) only run on tasks that are still good.

| # | Check | What it proves | How |
|---|---|---|---|
| 1 | **Prechecks** (`Precheck_scope`, `Precheck_patch`, `Precheck_patch_hygiene`, `Precheck_shape`, `Precheck_hygiene`, `Precheck_interface`, `Precheck_base_ratio`) | The task is in scope, real, safe and shaped right, before any Docker run | Rejects plans for exploit or malware work. Rejects solutions with no executable lines under `src/`. Enforces the batch rules early. Bans unreliable test patterns (network calls via `requests`/`socket`, `time.sleep`, `isatty`, `list(set(...))`). Rejects tests that use private names only the solution adds. Runs the feature tests on unchanged Click: at least `0.80` must fail and there must be at least `5` fail-to-pass tests; below `0.50` the task is rejected at once with no repair, because the feature probably already exists. |
| 2 | **G1** Applies cleanly | The solution is a valid patch | `git apply --check` plus a Python syntax check (`py_compile`) |
| 3 | **G5** Every requirement tested | Instructions and tests match | Every requirement (`AC1..ACn`) has tagged tests, no test is untied to a requirement, every error message the tests check appears in `instruction.md`, and no solution internals leak into `instruction.md` |
| 4 | **G2** Fail-to-pass | The tests really test the new feature | The base project works; the feature tests pass with the solution; they fail cleanly without it (assertion or attribute errors, never import or syntax errors). Only tests that fail before and pass after go into `fail_to_pass.json`. |
| 5 | **G3** No regressions | Nothing that worked breaks | All `2,434` existing Click tests (`configs/click_pass_to_pass.json`) still pass with the solution |
| 6 | **G4** Same result every time | Tests are not flaky | Feature tests run `3` times with identical results |
| 7 | **G6** Mutation testing | Tests catch a broken solution | Makes small deliberate bugs ("mutants") only in lines the solution adds under `src/`, runs them in Docker with no network, and requires at least `70%` to be caught. If some survive, the AI gets 1 repair to strengthen the tests. Operators used across the 5 tasks: `eq_to_neq`, `neq_to_eq`, `gt_to_le`, `lt_to_ge`, `is_none_flip`, `is_not_none_flip`, `not_in_flip`, `raise_remove`, `return_val_none`, `self_fail_remove`. |
| 8 | **Harbor** official checks | The package works the way judges grade it | Builds a clean package (no Tessera-internal files inside) and runs `harbor run -a nop` (must score `0.0`) and `harbor run -a oracle` (must score `1.0`) |
| 9 | **N1** Not already in Click | The feature is new | Fetches Click's latest default branch (`origin/HEAD`), checks the new names don't exist there, and checks the feature tests fail on it |
| 10 | **G7** Blind solve | The instructions are enough to solve the task | A separate, stronger model (`gpt-6.1-sol`) gets **only** `instruction.md` and the relevant base `src/` files (no tests, no solution) and has 2 attempts |

`Precheck_scope` and `Precheck_patch_hygiene` were added after Batch 3, and `Precheck_interface` after Batch 2. [VALIDATION.md](VALIDATION.md) has the details and what they found.

### When the blind solver fails

- **Inconclusive results** (added after Batch 2). If the solver produced no usable attempt (an empty patch, a patch that would not apply or a `FIND`-block error, empty `failure_output` or empty `attempts_log`), the result is marked `inconclusive`, never `solver_error` or `hard`. The fairness audit does not run; the solver is retried once, and then the task is rejected (or marked `solver inconclusive`, depending on `solver_inconclusive_action`).
- **Real test failures** (score below `1.0`). A fairness audit (`G7_audit`, model `gpt-6.1-terra`) decides why:
  - **(a) `instruction_gap`:** the instructions were missing something. It fixes `instruction.md` and re-runs **all** checks and G7 once.
  - **(b) `overspecified_test`:** a test checked something the instructions never asked for. It relaxes that test and re-runs **all** checks and G7 once.
  - **(c) `solver_error`:** the solver made a mistake. This needs exact quotes from `instruction.md`, checked by code; the task is then accepted as `hard: solver 0.xx`.

### History: the one manual edit (archived Batch 2, `task_012`)

In Batch 2, `task_002` hit (b) `overspecified_test` and reached `1.0` after all checks and the solver ran again. `task_012_types_option_inter` failed both solver attempts to build an edit (`FIND block not matched verbatim`, empty patch, empty `attempts_log`, empty `failure_output`). Batch 2 ran before the inconclusive rule existed, so its `validation_report.json` recorded `solver_error` / `hard: solver 0.00`. A fairness review after the run also found two tests that checked private helpers (`_effective_choices`, `_choice_availability_var`). **One small test edit removed those two private checks and kept all public ones; it is logged in [MANUAL_STEPS.md](../MANUAL_STEPS.md).** The archived [task.toml](../evidence/runs/batch2/samples/task_012_types_option_inter/task.toml) labels the task `solver inconclusive (patch application error; no tests were run against a solver patch)`.

Both gaps were then fixed in the pipeline (`Precheck_interface` and the inconclusive rule). Batch 3 ran with both on: all 5 tasks passed `Precheck_interface`, the inconclusive rule rejected one candidate (`task_008`), and no manual edit was needed.

---

## 6. Models and reused software

All models and tools are listed in [MODELS.md](MODELS.md). In short: `gpt-6.1-terra` plans, writes and repairs tasks and runs the fairness audit; `gpt-6.1-sol` is the blind solver. Antigravity and Claude Code were used as coding assistants while building Tessera (implementation, debugging, testing and documentation); they are not part of the pipeline.

| Component | Version | License | Used for |
|---|---|---|---|
| **Harbor Framework** | `0.25.0` | Apache-2.0 | Task format and the official `nop` / `oracle` checks in Docker |
| **pallets/click** | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | The target codebase |
| **flit_core** | `3.12.0` | BSD-3-Clause | Building Click inside the task Dockerfiles (`pip install --no-build-isolation --no-deps -e .`) |
| **uv** | CLI | Apache-2.0 / MIT | Locked installs and running tests (`uv sync --frozen --extra dev`) |
| **git** | System | GPL-2.0 | Isolated worktrees, diffs, the upstream N1 check |
| **Docker Engine & WSL2** | Docker `29.x`+ | Apache-2.0 | Isolated container builds and `--network none` checks on Linux and Windows |
| **Python** | `>=3.11` | PSF | Runtime and reading Click's code structure |
| **Typer** | `>=0.9.0` | MIT | The `tessera` / `tess` commands |
| **Pydantic** | `>=2.0.0` | MIT | Typed config, schemas and check reports |
| **Rich** | `>=13.0.0` | MIT | Terminal output, tables and the `tessera` menu |
| **PyYAML** | `>=6.0` | MIT | Reading `config.yaml` / `configs/click.yaml` |
| **pytest** | `>=7.0.0` (`9.2.0` on host, `9.0.2` in task images) | MIT | Our own tests and grading tasks in containers |
| **openai** | `>=3.0.0` (`3.60.0`) | Apache-2.0 | OpenAI API client for the GPT-6 models |
| **google-genai** | `>=1.0.0` | Apache-2.0 | Google GenAI client |

---

## 7. Results

All figures come from `evidence/runs/batch3/run_summary.json` and each task's `validation_report.json`. More detail: [VALIDATION.md](VALIDATION.md).

| Measure | Result |
|---|---|
| Candidates → accepted | `9` → `5` accepted, `4` rejected (`55.6%` accepted), **no manual edits** |
| Mutation testing (G6) | **`35/36` caught** (`97.22%` overall; `98.33%` average per task: `11/11`, `4/4`, `11/12`, `3/3`, `6/6`). The one survivor is in `task_003`: `M12_return_val_none` (`return decorator -> return None`). |
| Harbor `nop` / `oracle` | `5/5` score `0.0` / `1.0`, inside the run and again with a separate `tessera verify` |
| Not already in Click (N1) | `5/5` |
| No overlap | `5/5` distinct (`distinct=True`) |
| Blind solver (G7) | **`5/5` solved with score `1.0`, each on the first attempt**; no fairness audit was needed |
| Tokens and cost | `46` AI calls (`2` cache hits), `446,215` tokens (`332,297` in + `113,918` out), estimated **`$0.9832`** (`$0.4735` of it on the 5 accepted tasks, the rest on planning and rejected candidates), wall time `2,673.07s` |
| Earlier batches | Batch 1 (`2026-11-30__00-24-41`) and Batch 2 (`2026-11-30__01-25-29`: `39/41` mutants, 4/5 solved, 1 manual test edit) are archived in `evidence/runs/` with their packages |

---

## 8. Known limits

Full list: [LIMITATIONS.md](LIMITATIONS.md). The main ones:

- The task writer and fairness auditor (`gpt-6.1-terra`) and the blind solver (`gpt-6.1-sol`) are different models from the same company (OpenAI).
- Small solutions give few mutants: `task_007` has `3`, `task_002` has `4`.
- `task_003` has one surviving mutant (`return decorator -> return None` in the decorator factory). Its catch rate is `91.7%`, above the `70%` bar.
- The offline replay demo replays only the archived Batch 2 `task_001` (`Cache hits: 6/6`, cache recorded at commit `3b45a54`). We do not claim a full 5-task offline replay.
