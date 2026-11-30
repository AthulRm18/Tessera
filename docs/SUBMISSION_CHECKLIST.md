# SUBMISSION_CHECKLIST.md

Tick only with verifiable evidence (command output, file path, run id).
Aim to submit by **5 Dec 2026**; hard deadline is **6 Dec 2026**.

---

## 1. Implementation & Repeatability
- [x] Pipeline runs end-to-end on `pallets/click` via `tessera run -n 5` (`run_id: 2026-11-30__01-25-29`, exit code 0, `evidence/runs/batch2/run.log`)
- [x] Portable runtime configuration: target repo and thresholds come from `config.yaml` / `configs/click.yaml`; Click-specific prompts and Dockerfile template are Track 1 defaults; `harbor` resolves from `PATH` or `TESSERA_HARBOR_CMD`
- [x] Automated pipeline reliability demonstrated (`5/5` Batch 2 tasks generated and accepted; one surgical test edit after the fairness audit (`task_012`), logged in `MANUAL_STEPS.md`)
- [x] Fresh-machine clone and README quickstart verified on clean WSL2 Linux (`uv sync --frozen --extra dev` + `tessera doctor` + offline `pytest` + `tessera verify samples/` + `tessera report`)
- [x] Bare-container setup verified: `scripts/clean_container_check.sh` in `python:3.12-slim` → `doctor` PASS, `120 passed`, `nop=0.0` / `oracle=1.0` on all 5 samples (`evidence/clean_container/`)

---

## 2. Validity & Validation Evidence
- [x] Minimum 5 distinct accepted task packages from `pallets/click` in `samples/` (`task_001_types_parameter_va`, `task_002_termui_custom_param`, `task_006_utils_threshold_or`, `task_007_termui_context_or_c`, `task_012_types_option_inter`)
- [x] Every package passes official Harbor 0.25.0 validation inside Docker (`nop = 0.0`, `oracle = 1.0`, verified both inside `tessera run` and via manual `harbor run` + `tessera verify`)
- [x] Every task package contains clean Harbor 0.25.x layout (`instruction.md`, `solution/solve.sh`, `solution/reference.patch`, `tests/test.sh`, `tests/grade.py`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`, `tests/feature/test_*.py`, `environment/Dockerfile` pinned to `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `task.toml` `schema_version = "1.4"`)
- [x] Hermetic tests: zero external network calls or real credentials required at test time (`Precheck_hygiene` + `--network none` Docker grading)
- [x] Gates G1–G7 + `G7_audit` evidence saved in `evidence/<task_id>/validation_report.json` for each package
- [x] Mutation testing (`G6`) kill rates reported for all accepted tasks (`39/41` = `95.12%` overall / `95.00%` mean post-audit: `9/9`, `1/1`, `11/11`, `12/12`, `6/8`; historical pre-edit `task_012` was `8/8` = `100%`)
- [x] All failure cases and rejected tasks documented honestly in `evidence/runs/batch2/run_summary.json`, `evidence/rejected/`, and `docs/VALIDATION.md`
- [ ] `MANUAL_STEPS.md` is empty / zero manual edits required *(honest note: one surgical test edit after the fairness audit (`task_012`), logged in `MANUAL_STEPS.md`, alongside Batch 1/Batch 2 archive/restore operational entries and a metadata-only author-email removal from the 5 `task.toml` files; `Precheck_interface` (D-023) now catches the `task_012` defect automatically, but the samples were not regenerated)*

---

## 3. Task Quality & Novelty
- [x] Tasks represent genuine feature additions / behaviour changes (bug fixes strictly excluded via `enable_bugfix_axis: false`)
- [x] Upstream-novelty (`N1`) verified: feature tests run and fail against Click `origin/HEAD` without patch
- [x] Meaningful variation: 5 tasks across 5 distinct axes (`parameter_validation_rules`, `custom_param_type`, `threshold_or_limit`, `context_or_command_chaining`, `option_interaction_or_precedence`), 3 multi-module/multi-feature tasks (`task_006`, `task_007`, `task_012`), 1 single-kwarg task (`task_002`)
- [x] Behavioural distinctness matrix (`evidence/distinctness_matrix.json`) generated proving non-overlapping test coverage (`5×5` diagonal = True, 0 off-diagonal overlaps)

---

## 4. Documentation & Declarations
- [x] `docs/MODELS.md` declares all tools, agents, and models used across planner, generator, and solver
- [x] `docs/TECHNICAL_EXPLANATION.md` covers design decisions, assumptions, reused components, and variation strategy
- [ ] Walkthrough demo video (5-minute end-to-end screencast including a real rejection) — **Pending human recording**
- [ ] Submission slide deck completed following organizer template — **Pending human completion**
- [x] `DECISIONS.md` (`D-001`–`D-020`), `LIMITATIONS.md`, `VALIDATION.md`, and `README.md` up to date

---

## 5. Security & Hygiene Scan
- [x] Secret scan passes: zero API keys, secrets, or credentials in working tree, caches, logs, or packages
- [x] `.gitignore` covers `.env`, worktrees, local caches, and temporary runs
- [ ] Git commit tagged `submission` — **Pending after video/deck & final team sign-off**
- [ ] Submission delivered and confirmed through official hackathon portal — **Pending human upload before 5 Dec**
