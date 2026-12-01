# DEMO.md — 5-minute walkthrough

Judging weight: 15% impact and communication. Rehearse this twice and keep terminal font large.

## Pre-demo checklist
- [ ] Fresh terminal, `target_repo` checked out at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `OPENAI_API_KEY` empty for `$0` replay/verify steps (or `.env` loaded only if running live)
- [ ] `uv run tessera doctor` passes (Docker image `tessera-click-hardened:cf19179`, Harbor `0.25.0`, git, Python `3.11+`)
- [ ] Sample packages (`samples/task_*`) and [MANUAL_STEPS.md](../MANUAL_STEPS.md) ready to show
- [ ] Optional: `uv run tessera` (or `uv run tessera ui`) opens one menu with every step (setup check, recorded results, accepted and rejected task browsers, our test suite, verify, offline replay, live generation) and prints each equivalent command

## Script

**0:00 – 0:30 · The problem.**
"AI labs need coding tasks that are solvable and reliably testable. Generating code with an AI is easy; proving the task is novel, deterministic, regression-safe, and passes in a clean container is the hard part. Tessera pairs an LLM proposal loop with deterministic proof gates."

**0:30 – 1:15 · Architecture & gates.**
Show [docs/ARCHITECTURE.md](ARCHITECTURE.md). Highlight:
- `target_repo` stays clean; every evaluation runs in isolated `git worktree`s + `--network none` Docker.
- Cheapest-first order: `Precheck_*` -> `G1` -> `G5` -> `G2` -> `G3` (`2,434` baseline tests) -> `G4` -> `G6` scoped container mutation -> `Harbor_official` (`nop=0.0`, `oracle=1.0`) -> `N1` upstream novelty -> `G7_solver` + inconclusive guard / `G7_audit` -> `5×5` distinctness matrix.

**1:15 – 3:00 · Offline replay of a real earlier run (`$0`).**
State explicitly on camera: **"This is an offline replay of the first accepted task (`task_001_types_parameter_va`) from a real earlier run (`2026-11-30__01-25-29` at commit `3b45a54`) using the committed cache under `evidence/demo_cache_task001/` into a fresh output directory with an empty `OPENAI_API_KEY` (`Cache hits: 6/6`); we do not rely on a full 5-task replay."**

```bash
OPENAI_API_KEY="" uv run tessera run -n 1 --replay -o jobs/demo_replay
```

Narrate the printed stages as they run:
- Baseline verification (`2,434` Click tests green) + AST repo map
- `task_001_types_parameter_va`: `Prechecks` -> `G1` -> `G5` -> `G2` -> `G3` -> `G4` -> `G6` (`9/9` = `100%`) -> `Harbor_official` (`nop=0.0`, `oracle=1.0`) -> `N1` -> `G7_solver` (`1.0`, 2 attempts)
- Outputs written cleanly into `jobs/demo_replay/` without touching `samples/` or `packages/`.

**3:00 – 4:15 · Real Batch 2 evidence & rejections.**
Run or display [docs/VALIDATION.md](VALIDATION.md) / `runs/click/2026-11-30__01-25-29/run_summary.json`:
- `12` candidates planned -> `5` accepted, `7` auto-rejected (`41.7%` acceptance rate), showing the gates filter real bad candidates (`Precheck_patch`, `Precheck_base_ratio`, `Precheck_shape`, `G2`).
- Recomputed Batch 2 metrics: `5/5` Harbor `nop=0.0` / `oracle=1.0`, `39/41` (`95.1%` overall / `95.0%` mean) mutants caught post-audit (`9/9`, `1/1`, `11/11`, `12/12`, `6/8`), `5/5` distinct (`0` overlaps), `4/5` G7 solved `1.0` + `1/5` (`task_012`) `solver inconclusive (patch application error; no tests were run against a solver patch)`, total estimated cost `$1.2745` (`523,237` tokens).

**4:15 – 4:45 · Clean-room Harbor verification.**
```bash
uv run tessera verify samples/task_001_types_parameter_va
```
Show `nop` reward `0.0` and `oracle` reward `1.0` from `jobs/verify_task_001_types_parameter_va_*/**/reward.txt`.

**4:45 – 5:00 · Honesty & limits.**
Point directly to [MANUAL_STEPS.md](../MANUAL_STEPS.md) (one surgical test edit on `task_012` after the fairness audit, leaving 2 fallback-path survivors `6/8 = 75%` and solver status inconclusive) and [docs/LIMITATIONS.md](LIMITATIONS.md) (shared OpenAI vendor, `task_002` `1/1` mutant, offline replay scoped to `task_001`).

## Likely judge questions
- How do you know tests aren't trivially passing? (`G2` failure-type checks + `G6` container mutation `39/41`)
- How do you prove 5 tasks aren't duplicates? (`5×5` cross-patch distinctness matrix + `>= 3` multi-module/feature quota)
- What happens if a solver crashes before pytest runs? (Post-Batch-2 `classify_g7_inconclusive` retries once and skips audit; never marks `solver_error` or `hard`)
- What did you change manually? ([MANUAL_STEPS.md](../MANUAL_STEPS.md))
