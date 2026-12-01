# PLAN.md — Phases, Schedule, and Milestone Tracking

**Project:** Tessera — Coding Task Factory (Innodata AI Hackathon 2026, Track 1).
**Updated:** 1 Dec 2026. **Target Repository:** `pallets/click`.
**Build Window:** 10 Nov – 6 Dec 2026. **Target Submit:** 5 Dec 2026. **Hard Deadline:** 6 Dec 2026.

---

## Schedule Status

| Date Window | Target Milestones | Status |
|---|---|:---:|
| **26–27 Nov** | Hardening (shallow pinned Dockerfile, package hygiene, stronger solver); planner & generator; initial tasks passing G1–G7, N1, and Harbor `nop`/`oracle`. | **DONE** |
| **28 Nov** | Complete G5–G7, N1 upstream-novelty, and behavioural distinctness matrix across tasks. | **DONE** |
| **29–30 Nov** | Full scale runs (`2026-11-30__00-24-41` archived; `2026-11-30__01-25-29` active submission batch): 12 candidates -> 5 distinct accepted `pallets/click` tasks with fairness audit & shape quotas. | **DONE** |
| **30 Nov – 2 Dec** | Full validation evidence, clean-room WSL2 verification, `docs/TECHNICAL_EXPLANATION.md`, `docs/VALIDATION.md`. | **DONE** |
| **1 Dec** | Batch 3 (`2026-12-01__10-07-37`) with `Precheck_interface`, scoped-context quota and inconclusive guard live: 9 candidates -> 5 accepted, 0 manual edits; promoted to `samples/`, Batch 2 archived under `evidence/runs/batch2/`. Clean-container re-check after the `tessera ui` merge. | **DONE** |
| **3–4 Dec** | Walkthrough demo video (5-minute screencast) and organizer submission slide deck. | Pending (Human) |
| **5 Dec** | Tag commit `submission` and upload via hackathon portal. | Pending (Human) |
| **6 Dec** | Buffer / contingency day. | Buffer |

---

## Milestone Details

### Milestone 1 — Spec, Click Pinned Commit & Harbor 0.25.x Reality Check
- [x] Record official PDF specifications in `docs/ORGANIZER_BRIEF.md`
- [x] Record open questions & discrepancies in `docs/OPEN_QUESTIONS.md`
- [x] Update `docs/TASK_SCHEMA.md` to Harbor 0.25.x with per-task `environment/Dockerfile`
- [x] Create `docs/MODELS.md` declaring all models and tools
- [x] Select recent stable release tag of `pallets/click` and record full 40-char hash (`8.5.1` / `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- [x] Build Docker image from `environment/Dockerfile` and verify clean green baseline tests (3x offline runs: 2434 passed, 24 skipped, 31000 deselected, 1 xfailed)
- [x] Install `harbor==0.25.*` and verify `harbor --version` in WSL2 / Linux (`0.25.0`)
- [x] Hand-build 1 Click task (`ip_address_type`) in Harbor 0.25.x format; verify `nop` = 0.0 and `oracle` = 1.0 in Docker
- [x] Show `tests/fail_to_pass.json` and `tests/pass_to_pass.json`

### Milestone 2 — Generation & Planner End-to-End
- [x] `configs/click.yaml` tuned for Click symbols and behaviour axes (feature additions only; bug fixes disabled)
- [x] Coverage grid: module × axis × partner combinations for Click + anti-homogeneity shape quotas
- [x] Requirements generator producing `instruction.md` with numbered ACs and interface contracts
- [x] Reference patch generator with unified diff formatting
- [x] Automated repair loop (max 2 repairs with structured gate feedback)

### Milestone 3 — Gates G5–G7, Upstream Novelty & 5 Accepted Tasks
- [x] G5 Traceability check (every AC tested; interface symbols & error strings verified)
- [x] G6 Scoped mutation check on patch lines (`39/41` = `95.1%` overall / `95.0%` mean post-audit; `41/41` pre-edit)
- [x] G7 Independent solver + G7 Fairness Audit + post-Batch-2 `inconclusive` guard
- [x] Upstream-novelty gate (`N1`): run tests against Click default branch without patch
- [x] Behavioural distinctness matrix: verified 5×5 cross-test non-overlap (`diagonal = True`)
- [x] Generated 12 candidates yielding 5 fully validated accepted tasks (`2026-11-30__01-25-29`, archived)
- [x] Batch 3: 9 candidates yielding 5 accepted tasks with zero manual edits (`2026-12-01__10-07-37`, submitted): `35/36` mutants, 5/5 `G7` solved, 0 scoped-context tasks

### Milestone 4 — Packaging, Evidence & Clean-Room Verify
- [x] Generate Harbor 0.25.x packages with `fail_to_pass.json` and `pass_to_pass.json`
- [x] Official container verification: `nop` 0.0, `oracle` 1.0 on all 5 packages (`tessera verify samples/`)
- [x] Gather curated evidence (`244` files including `evidence/runs/`, `harbor/`, `rejected/`, `demo_cache_task001/`)
- [x] Clean-clone WSL2 Ubuntu verification & unit tests (`71 passed` on 30 Nov; re-run 1 Dec after the `tessera ui` merge in bare `python:3.12-slim`: `132 passed`, `nop=0.0` / `oracle=1.0` on all 5 samples, `evidence/clean_container/verify_2026-12-01.log`)

### Milestone 5 — Documentation, Video, Deck & Submission
- [x] Technical explanation (`docs/TECHNICAL_EXPLANATION.md`) and validation report (`docs/VALIDATION.md`)
- [ ] Script and record 5-minute walkthrough demo video (`docs/DEMO.md`)
- [ ] Complete submission slide deck following organizer template
- [x] Update `docs/SUBMISSION_CHECKLIST.md`
- [ ] Tag git commit `submission` and submit before 5 Dec 23:59
