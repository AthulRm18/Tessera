# SUBMISSION_CHECKLIST.md

Tick only with verifiable evidence (command output, file path, run id).
Aim to submit by **5 Dec 2026**; hard deadline is **6 Dec 2026**.

---

## 1. Implementation & Repeatability
- [x] Pipeline runs end-to-end on `pallets/click` via `tessera run -n 5` (submitted Batch 3 `run_id: 2026-12-01__10-07-37`, exit code 0, `evidence/runs/batch3/run.log`; earlier `2026-11-30__01-25-29` in `evidence/runs/batch2/`)
- [x] Portable runtime configuration: target repo and thresholds come from `config.yaml` / `configs/click.yaml`; Click-specific prompts and Dockerfile template are Track 1 defaults; `harbor` resolves from `PATH` or `TESSERA_HARBOR_CMD`
- [x] Automated pipeline reliability demonstrated (Batch 3: 9 candidates, `5` accepted and `4` auto-rejected, **zero manual edits** to the submitted packages; Batch 2's one `task_012` test edit stays logged in `MANUAL_STEPS.md`)
- [x] Fresh-machine clone and README quickstart verified on clean WSL2 Linux (`uv sync --frozen --extra dev` + `tessera doctor` + offline `pytest` + `tessera verify samples/` + `tessera report`)
- [x] Bare-container setup verified: `scripts/clean_container_check.sh` in `python:3.12-slim` on a fresh clone of `main` (`f86ccc1`, after the `tessera ui` merge) → `doctor` PASS, `132 passed`, `nop=0.0` / `oracle=1.0` on all 5 Batch 2 samples in `333s` (`evidence/clean_container/verify_2026-12-01.log`); repeated with the Batch 3 samples and final fixes: `151 passed`, `nop=0.0` / `oracle=1.0` on all 5 in `480s` (`evidence/clean_container/verify_2026-12-01_batch3.log`); offline `task_001` replay `Cache hits: 6/6`. Final check on a fresh clone of `main` from GitHub (`9f0800a`, script now includes the replay step): `doctor` PASS, `151 passed`, `nop=0.0` / `oracle=1.0` on all 5, replay accepted `task_001` with `Cache hits: 6/6` (G5 failed once and the pipeline's own repair fixed it), exit code 0, `719s` (`evidence/clean_container/verify_2026-12-01_main_9f0800a.log`). Re-run after the Security Feature Scope checks on a fresh clone of `fixes-atharv` from GitHub (`0341fb8`, not yet merged to `main`): `doctor` PASS, `175 passed`, `nop=0.0` / `oracle=1.0` on all 5, replay accepted `task_001` with `Cache hits: 6/6` (G5 again failed once and the pipeline's own repair fixed it), exit code 0, `545s` (`evidence/clean_container/verify_2026-12-01_fixes-atharv_0341fb8.log`). Final run after merging `fixes-atharv` into `main` (PR #3), on a fresh clone of `main` from GitHub (`f983ff4`, 2 Dec, includes the `tessera` menu changes): `doctor` PASS, `181 passed`, `nop=0.0` / `oracle=1.0` on all 5, replay accepted `task_001` with `Cache hits: 6/6` (G5 failed once and the pipeline's own repair fixed it; G7 solved on attempt 2), exit code 0, `428s` (`evidence/clean_container/verify_2026-12-02_main_f983ff4.log`). Re-run after the judge-experience fixes (rerunnable check, files handed back to the host user, fresh output folders, `uv run` hints) on fresh WSL2 clones of `new-fixes`: at `35d8151` twice in a row in the same folder, both exit code 0 (`758s`, `737s`), `184 passed`, `nop=0.0` / `oracle=1.0` on all 5, replay `Cache hits: 6/6`, 0 root-owned files left and deleted without sudo (`..._35d8151_run1.log`, `..._35d8151_run2_same_folder.log`); Ctrl+C partway through stopped in `3s` with exit code `130`, no leftover containers, 0 root-owned files (`..._35d8151_ctrl-c.log`); final run at `34a76d6`: `doctor` PASS, `185 passed`, `nop=0.0` / `oracle=1.0` on all 5, replay accepted `task_001` with `Cache hits: 6/6`, exit code 0, `689s`, 0 root-owned files (`evidence/clean_container/verify_2026-12-02_new-fixes_34a76d6.log`)
- [x] One-command judge check documented at the top of `README.md` ("Check Everything in One Command")
- [x] Windows (PowerShell, Harbor via WSL2) verified 1 Dec: `tessera doctor` PASS, `pytest` `175 passed`, `tessera verify samples/` `nop=0.0` / `oracle=1.0` on all 5, `tessera report`, `tessera ui`, offline replay `Cache hits: 6/6`. Re-verified 2 Dec on a fresh clone of `new-fixes` (`35d8151`): `doctor` PASS (Harbor found in WSL2 with `TESSERA_HARBOR_CMD` unset), `pytest` `184 passed`, `tessera verify samples/` `nop=0.0` / `oracle=1.0` on all 5, replay run twice into new folders, both accepted with `Cache hits: 6/6`, and a replay into an already-used folder stopped at once with a clear message (`evidence/clean_container/windows_2026-12-02_new-fixes_35d8151.log`)
- [x] `tessera run` refuses to start without a real provider, distinct models and an API key (no silent mock fallback; D-030)

---

## 2. Validity & Validation Evidence
- [x] Minimum 5 distinct accepted task packages from `pallets/click` in `samples/` (`task_001_types_parameter_va`, `task_002_termui_custom_param`, `task_003_decorators_option_inter`, `task_007_globals_idempotency`, `task_009_exceptions_context_or_c`)
- [x] Every package passes official Harbor 0.25.0 validation inside Docker (`nop = 0.0`, `oracle = 1.0`, verified both inside `tessera run` and via an independent `tessera verify jobs/batch3/samples/`)
- [x] Every task package contains clean Harbor 0.25.x layout (`instruction.md`, `solution/solve.sh`, `solution/reference.patch`, `tests/test.sh`, `tests/grade.py`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`, `tests/feature/test_*.py`, `environment/Dockerfile` pinned to `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `task.toml` `schema_version = "1.4"`)
- [x] Hermetic tests: zero external network calls or real credentials required at test time (`Precheck_hygiene` + `--network none` Docker grading)
- [x] Security Feature Scope rule (Participant Guide): feature tests and reference patches are scanned for network calls, download commands and real-credential reads (`Precheck_hygiene`, `Precheck_patch_hygiene`); plans describing exploit/malware work are rejected before any LLM call (`Precheck_scope`); all 5 `samples/` pass all three checks. `task.toml` keeps `network_mode = "public"` only because Harbor 0.25's Docker driver refuses `no-network` ([D-017](DECISIONS.md)); grading itself runs with `--network none`
- [x] Gates G1–G7 + `G7_audit` evidence saved in `evidence/<task_id>/validation_report.json` for each package
- [x] Mutation testing (`G6`) kill rates reported for all accepted tasks (`35/36` = `97.22%` overall / `98.33%` mean: `11/11`, `4/4`, `11/12`, `3/3`, `6/6`)
- [x] All failure cases and rejected tasks documented honestly in `evidence/runs/batch3/run_summary.json`, `evidence/rejected/` (Batch 3), `evidence/runs/batch2/evidence/rejected/` (Batch 2), and `docs/VALIDATION.md`
- [x] Zero manual edits to the submitted packages: Batch 3 `samples/` are unedited pipeline output *(honest note: `MANUAL_STEPS.md` is not empty. It still logs Batch 2's one `task_012` test edit and author-email removal, which are archived, plus operational archive/promotion entries that changed no package contents)*

---

## 3. Task Quality & Novelty
- [x] Tasks represent genuine feature additions / behaviour changes (bug fixes strictly excluded via `enable_bugfix_axis: false`)
- [x] Upstream-novelty (`N1`) verified: feature tests run and fail against Click `origin/HEAD` without patch
- [x] Meaningful variation: 5 tasks across 5 distinct axes (`parameter_validation_rules`, `custom_param_type`, `option_interaction_or_precedence`, `idempotency`, `context_or_command_chaining`), 3 multi-module/multi-feature tasks (`task_003`, `task_007`, `task_009`), 1 single-kwarg task (`task_002`), 0 scoped `with`-block tasks
- [x] Behavioural distinctness matrix (`evidence/distinctness_matrix.json`) generated proving non-overlapping test coverage (`5×5` diagonal = True, 0 off-diagonal overlaps)

---

## 4. Documentation & Declarations
- [x] `docs/MODELS.md` declares all tools, agents, and models used across planner, generator, and solver
- [x] `docs/TECHNICAL_EXPLANATION.md` covers design decisions, assumptions, reused components, and variation strategy
- [ ] Walkthrough demo video (5-minute end-to-end screencast including a real rejection) — **Pending human recording**
- [ ] Submission slide deck completed following organizer template — **Pending human completion**
- [x] `DECISIONS.md` (`D-001`–`D-031`), `LIMITATIONS.md`, `VALIDATION.md`, `TECHNICAL_EXPLANATION.md`, and `README.md` updated for Batch 3 (`docs/DEMO.md` still describes Batch 2 figures)

---

## 5. Security & Hygiene Scan
- [x] Secret scan passes: zero API keys, secrets, or credentials in tracked files, packages, evidence, or git history (`scripts/secret_scan.py`, 1 Dec; its only hits are third-party test fixtures inside the untracked local `.venv-wsl/`)
- [x] Security review (1 Dec, D-031): no shell strings with paths or model text, model text escaped before printing, `task.toml` escaping verified by parsing, `pip-audit` of `uv.lock` clean; accepted low-risk items listed in `LIMITATIONS.md` (task-image `pytest 9.0.2`, unchecked Docker CLI download)
- [x] `.gitignore` covers `.env`, worktrees, local caches, and temporary runs
- [ ] Git commit tagged `submission` — **Pending after video/deck & final team sign-off**
- [ ] Submission delivered and confirmed through official hackathon portal — **Pending human upload before 5 Dec**
