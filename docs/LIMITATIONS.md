# LIMITATIONS.md

Honest limits are scored under "engineering judgement". Keep this accurate: confirm each item against real behaviour, delete what is untrue, add what you discover.

## Known limitations (confirmed against real runs)
1. **Same-vendor generator and G7 solver.** `LLM_MODEL` (`gpt-6.1-terra`) and `LLM_SOLVER_MODEL` (`gpt-6.1-sol`) use different OpenAI model weights and isolated sessions, but currently share the same vendor (`openai`) because free-tier Gemini daily quota (`20/day`) was exhausted and Anthropic credits were unavailable. Shared vendor bias is reduced by model separation and deterministic gates (G1–G6, Harbor, N1) rather than eliminated.
2. **Equivalent mutants.** Some mutants do not change behaviour; they cannot be detected automatically, so kill rate underestimates test strength slightly.
3. **Shared blind spots.** The same model writes the reference patch and feature tests; both may miss the same subtle edge case. Container mutation (G6) and independent solving (G7) reduce but do not remove this.
4. **Solver nondeterminism.** A 2-attempt solver budget gives a solvability/difficulty signal, not a guarantee across arbitrary agents.
5. **Simple mutation operators.** Line-level operators on added `src/` lines only; no AST-level semantic or multi-line mutants.
6. **Single target repo proven.** Pipeline code is config-driven (verified natively on a local fixture repo and stand-ins earlier), while full Harbor 0.25.0 container submission validation is proven only on `pallets/click` (`8.5.1`).
7. **Windows worktree file locking.** Temporary git worktrees under Windows occasionally hit transient `Permission denied` locks during `git worktree remove`; handled via retry + read-only bit clearing + `git worktree prune`.

## Failure modes seen during development
| What failed | Where observed | Mitigation |
|---|---|---|
| Proposing an already-existing upstream feature (`prompt()` custom `ParamType`) | `2026-11-29__22-51-32` (`task_002_termui_custom_param`, 11/13 tests passed on base, 0 added executable `src/` lines -> G6 `0.0%`) | Added early zero-mutant patch rejection, native `base_fail_ratio` gate (`<0.5` immediate reject, `0.5–0.8` 1 repair, `>=0.8` required), and planner verbatim excerpt + base-symbol grep guard. |
| Repair loop repeating identical failure (`7 passed, 1 failed`) | `2026-11-26` (`task_001` Gemini run) | Included failing pytest node IDs and output traceback tail (`[-2500:]`) in G2/G3 repair feedback. |
| Free-tier API exhaustion (`limit: 20/day`) and transient 503 stalls | Gemini Free Tier (`2026-11-26`) | Added `120s` client timeouts, exponential backoff retries, and switched active credentials to OpenAI GPT-6 (`gpt-6.1-terra` / `gpt-6.1-sol`). |

## Future work
- Domain-aware behaviour axes mined from the repo's history
- Difficulty calibration from multi-model solve rates
- Richer mutation operators
- Support for more languages out of the box
