# LIMITATIONS.md

Honest limits are scored under "engineering judgement". Keep this accurate: confirm each item against real behaviour, delete what is untrue, add what you discover.

## Known limitations (confirmed against real runs)
1. **Same-vendor generator and G7 solver.** `LLM_MODEL` (`gpt-6.1-terra`) and `LLM_SOLVER_MODEL` (`gpt-6.1-sol`) use different OpenAI model weights and isolated sessions, but currently share the same vendor (`openai`) because free-tier Gemini daily quota (`20/day`) was exhausted and Anthropic credits were unavailable. Shared vendor bias is reduced by model separation and deterministic gates (G1–G6, Harbor, N1) rather than eliminated.
2. **Equivalent mutants.** Some mutants do not change behaviour; they cannot be detected automatically, so kill rate underestimates test strength slightly.
3. **Shared blind spots.** The same model writes the reference patch and feature tests; both may miss the same subtle edge case. Container mutation (G6) and independent solving (G7) reduce but do not remove this.
4. **Solver nondeterminism.** A 2-attempt solver budget gives a solvability/difficulty signal, not a guarantee across arbitrary agents.
5. **Simple mutation operators & small-diff variance.** Line-level operators on added `src/` lines only; no AST-level semantic or multi-line mutants. Tasks with very concise diffs (e.g. `task_002_termui_custom_param` has only `1` mutant — `1/1` on a single guard condition) yield low mutant counts.
6. **Post-audit `task_012` mutation survivors.** For `task_012_types_option_inter`, after removing assertions on private symbols (`click.globals._effective_choices`, `click.globals._choice_availability_var`), 2 of 8 mutants survive, both on the no-active-scope fallback path (`M02_return_val_none`, `M03_return_val_none`); mutation rate 75%, above the 70% threshold.
7. **Single target repo proven cleanly.** Pipeline target repo and thresholds come from config (click-specific prompts and a Dockerfile template are defaults for Track 1). Full Harbor `0.25.0` container submission validation is proven on `pallets/click` (`8.5.1`).
8. **Windows worktree file locking.** Temporary git worktrees under Windows occasionally hit transient `Permission denied` locks during `git worktree remove`; handled via retry + read-only bit clearing + `git worktree prune`.
9. **Offline `--replay` scope.** Offline replay of the first accepted task (`task_001_types_parameter_va`, `Cache hits: 6/6`) works end-to-end against `runs/cache_batch2` recorded at commit `3b45a54` with `IMPLEMENTATION_SYSTEM_PROMPT` and `SOLVER_SYSTEM_PROMPT` matching `3b45a54`; the pytest normalization-before-slicing bug (`21835fe`) was fixed and is unit-tested (`tests/test_llm.py`); a full 5-task offline replay was not re-proven.
10. **Inconclusive G7 solver results & edit synthesis failures.** Solver patch application sometimes fails (edit synthesis), seen in `task_012` and in a replayed `task_001` attempt 1. `task_012_types_option_inter` received `0.00` from `gpt-6.1-sol` because both attempts failed SEARCH/REPLACE synthesis (`FIND block not matched verbatim`), producing an empty patch, empty `attempts_log`, and empty `failure_output`. Under the post-Batch-2 pipeline fix (`classify_g7_inconclusive` in `factory/gates_advanced.py` + 1 solver retry with audit skipped in `factory/generator.py`), such results are classified as `inconclusive` (never `solver_error` or `hard`). **Batch 2 (`2026-11-30__01-25-29`) predates this fix**, so `task_012`'s archived `validation_report.json` recorded `solver_error` / `hard: solver 0.00`; its true solver status is **`solver inconclusive (patch application error; no tests were run against a solver patch)`** unless an explicitly approved capped solver re-run is executed.
11. **Submitted samples predate `Precheck_interface` and the scoped-context quota.** Both were added after Batch 2 and are covered by unit tests, but have not run inside a live `tessera run` (no API key available when they were added). Run retroactively over `samples/`, `Precheck_interface` accepts all 5 tasks; the quota would have allowed only 2 of the 3 scoped-context tasks (`task_006`, `task_007`, `task_012`).
12. **`task_006` stubs an existing private helper.** `test_output_budget.py` monkeypatches `click.utils._default_text_stdout` (present in Click `8.5.1`) to simulate a missing stdout. A solver can see this helper, but a solution that restructures `echo` without it would fail that test. `Precheck_interface` reports it as a warning, not a rejection.
13. **Harbor needs Python 3.12+.** Tessera itself supports Python 3.11+, but `harbor==0.25.*` requires Python `>=3.12` (`pip install` on 3.11 finds no matching distribution).

## Failure modes seen during development
| What failed | Where observed | Mitigation |
|---|---|---|
| Proposing an already-existing upstream feature (`prompt()` custom `ParamType`) | `2026-11-29__22-51-32` (`task_002_termui_custom_param`, 12/13 tests passed on base, 0 added executable `src/` lines -> G6 `0.0%`) | Added early zero-mutant patch rejection, native `base_fail_ratio` gate (`<0.5` immediate reject, `0.5–0.8` 1 repair, `>=0.8` required), and planner verbatim excerpt + base-symbol grep guard. |
| Repair loop repeating identical failure (`7 passed, 1 failed`) | Historical unarchived Gemini log (`2026-11-26`, `task_001`) | Included failing pytest node IDs and output traceback tail (`[-2500:]`) in G2/G3 repair feedback. |
| Free-tier API exhaustion (`limit: 20/day`) and transient 503 stalls | Historical unarchived Gemini Free Tier runs (`2026-11-26`) | Added `120s` client timeouts, exponential backoff retries, and switched active credentials to OpenAI GPT-6 (`gpt-6.1-terra` / `gpt-6.1-sol`). |
| Empty-patch `G7` solver synthesis failure accepted as `hard: solver 0.00` | `2026-11-30__01-25-29` (`task_012_types_option_inter`) | Added `classify_g7_inconclusive` guard: retries solver once and skips fairness audit when patch, `attempts_log`, or `failure_output` is empty or `FIND`/apply fails (`solver_inconclusive_action` defaults to `reject`). |

## Future work
- Domain-aware behaviour axes mined from the repo's history
- Difficulty calibration from multi-model solve rates across vendors
- Richer AST-level mutation operators
- Built-in support for additional languages beyond Python defaults
