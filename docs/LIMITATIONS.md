# Limitations

What Tessera does not do perfectly yet, checked against real runs. Each item says what the limit is, where we saw it, and what we did about it.

**On this page:** [Known limitations](#known-limitations) · [Failures we hit while building it](#failures-we-hit-while-building-it) · [Future work](#future-work)

---

## Known limitations

1. **The task writer and the blind solver come from the same company.** `LLM_MODEL` (`gpt-6.1-terra`) and `LLM_SOLVER_MODEL` (`gpt-6.1-sol`) are different OpenAI models in separate sessions, but both are OpenAI. We switched because the free Gemini quota (`20/day`) ran out and Anthropic credits were not available. Using two different models and the code-only checks (G1–G6, Harbor, N1) reduces shared bias; it does not remove it.

2. **Some deliberate bugs change nothing.** A few mutants behave exactly like the original code, so no test can catch them. This makes the catch rate slightly *underestimate* how strong the tests are.

3. **The same model writes the solution and the tests.** Both may miss the same subtle edge case. Mutation testing (G6) and the independent solver (G7) reduce this; they do not remove it.

4. **The blind solver gives a signal, not a guarantee.** With 2 attempts, it shows the task is solvable and roughly how hard it is. It does not prove every AI agent could solve it.

5. **Mutations are simple, and small solutions give few of them.** Mutants are single-line changes, only on lines the solution adds under `src/`; there are no deeper code-structure or multi-line mutants. Small solutions give few mutants: in Batch 3, `task_007_globals_idempotency` has `3` and `task_002_termui_custom_param` has `4` (the archived Batch 2 `task_002` had only `1`).

6. **One deliberate bug survives in the submitted set.** `task_003_decorators_option_inter` catches `11/12`. The survivor, `M12_return_val_none` (`return decorator -> return None` in `src/click/decorators.py`), shows the tests do not exercise that return path of the decorator factory. The catch rate is `91.7%`, above the `70%` bar. (The archived Batch 2 `task_012` had 2 survivors after its manual test edit: `6/8` = `75%`.)

7. **Proven on one codebase.** The target repo and thresholds come from config, and the Click-specific prompts and Dockerfile template are the Track 1 defaults. The full Harbor `0.25.0` validation has been proven only on `pallets/click` (`8.5.1`).

8. **Windows sometimes locks temporary folders.** Removing temporary git worktrees on Windows (`git worktree remove`) occasionally fails with a brief `Permission denied`. Tessera handles it by retrying, clearing the read-only flag and running `git worktree prune`.

9. **The offline replay covers one task.** Replaying the first accepted task of the archived Batch 2 (`task_001_types_parameter_va`, `Cache hits: 6/6`) works end to end. It uses `runs/cache_batch2`, recorded at commit `3b45a54`, with the `IMPLEMENTATION_SYSTEM_PROMPT` and `SOLVER_SYSTEM_PROMPT` from that commit. A bug where pytest output was trimmed before being normalized (`21835fe`) is fixed and unit-tested (`tests/test_llm.py`). A full 5-task offline replay has not been re-proven.

10. **The solver sometimes fails to produce any edit.** The solver's edits sometimes fail to apply, as seen in `task_012` and in attempt 1 of a replayed `task_001`. `task_012_types_option_inter` scored `0.00` from `gpt-6.1-sol` because both attempts failed to build an edit (`FIND block not matched verbatim`): an empty patch, empty `attempts_log` and empty `failure_output`.
    - **Fix (after Batch 2):** such results are now marked `inconclusive`, never `solver_error` or `hard` (`classify_g7_inconclusive` in `factory/gates_advanced.py`, plus 1 solver retry with the audit skipped in `factory/generator.py`).
    - **Batch 2 ran before this fix,** so `task_012`'s archived `validation_report.json` says `solver_error` / `hard: solver 0.00`. Its real status is `solver inconclusive (patch application error; no tests were run against a solver patch)`.
    - **In Batch 3 the fix worked live:** `task_008_termui_context_or_c` passed every check up to N1, then got an empty solver patch twice (`FIND block not matched verbatim`) and was rejected. So these failures still cost a candidate, but they no longer produce a wrong label.

11. **Two newer checks have only one live run behind them.** `Precheck_interface` and the "only inside a `with` block" limit were added after Batch 2 and first ran live in Batch 3. There, all 5 accepted tasks passed `Precheck_interface` with no warnings, and none used the pattern. One batch is limited evidence; neither has yet had to reject a candidate in a live run.

12. **The same task idea came up twice.** Batch 3 `task_001` and archived Batch 2 `task_001` came from the same grid cell (`types.py` × `parameter_validation_rules`), and both add `Choice` aliases. Only Batch 3 is submitted, but the two are close: the grid does not avoid ideas from earlier runs.

13. **A Harbor environment error can reject a good task.** Batch 3 `task_006_utils_threshold_or` passed G1–G6 (`12/12` mutants) and was rejected because Harbor's `nop` run returned `None` (an environment error) instead of `0.0`. The pipeline does not retry Harbor, so a brief Docker problem costs a candidate.

14. **Harbor needs Python 3.12 or newer.** Tessera itself runs on Python 3.11+, but `harbor==0.25.*` needs Python `>=3.12` (`pip install` on 3.11 finds no matching version).

15. **Task images use `pytest 9.0.2`, which has a known advisory (CVE-2025-71176 / PYSEC-2026-1845, fixed in `9.0.3`).** The advisory is about pytest's shared `/tmp/pytest-of-<user>` folders on UNIX machines with several users. In the task images, pytest runs alone in a throwaway container, so no other local user can reach that folder. Upgrading would mean editing all 5 submitted packages by hand, so the version stays as generated. Tessera's own environment (`uv.lock`) has no known vulnerabilities (`pip-audit`).

16. **The one-command check downloads Docker tools without checking their checksums.** `scripts/clean_container_check.sh` downloads fixed versions over HTTPS from `download.docker.com` and GitHub releases, but does not compare SHA-256 sums.

17. **`task_007` is the least realistic submitted feature.** `get_context_chain()` plus `HelpFormatter.write_text_once` (which removes repeated text by key and by the exact chain of active contexts) looks more like a benchmark exercise than something Click users ask for. It passed every check, but a search of Click's issues found no request for it. `task_003` has several real requests; `task_001`, `task_002` and `task_009` are plausible additions with no direct request found (see [TECHNICAL_EXPLANATION.md](TECHNICAL_EXPLANATION.md), "Why these features are realistic"). The pipeline picks tasks from a module × behaviour grid, not from real user demand.

---

## Failures we hit while building it

| What went wrong | Where we saw it | What we changed |
|---|---|---|
| The AI proposed a feature Click already had (`prompt()` custom `ParamType`) | `2026-11-29__22-51-32` (`task_002_termui_custom_param`: 12/13 tests passed on unchanged Click, 0 executable `src/` lines added, so G6 `0.0%`) | Reject solutions with no mutants early; added the base fail ratio check (below `0.5` rejected at once, `0.5–0.8` gets 1 repair, `>=0.8` required); the planner now quotes the real code and checks that new names don't already exist. |
| The repair loop kept hitting the same failure (`7 passed, 1 failed`) | An older Gemini log not kept in the repo (`2026-11-26`, `task_001`) | Repair feedback for G2/G3 now includes the failing test IDs and the last 2,500 characters of the error output (`[-2500:]`). |
| The free AI quota ran out (`limit: 20/day`) and calls stalled with 503 errors | Older Gemini free-tier runs not kept in the repo (`2026-11-26`) | Added `120s` timeouts and retries with growing waits, and switched to OpenAI GPT-6 (`gpt-6.1-terra` / `gpt-6.1-sol`). |
| A solver that produced no edit was recorded as `hard: solver 0.00` | `2026-11-30__01-25-29` (`task_012_types_option_inter`) | Added the inconclusive rule (`classify_g7_inconclusive`): retry the solver once and skip the audit when the patch, `attempts_log` or `failure_output` is empty, or the edit fails to apply (`solver_inconclusive_action` defaults to `reject`). It worked live in Batch 3 (`task_008` rejected). |
| Harbor's `nop` run returned `None` | `2026-12-01__10-07-37` (`task_006_utils_threshold_or`) | Rejected, not retried; see item 13. |

---

## Future work

- Behaviour kinds learned from the codebase's own history
- Difficulty measured by how often models from several companies solve each task
- Deeper mutation operators based on code structure
- Built-in support for languages other than the Python defaults
