# DECISIONS.md — Design decision log

Add an entry whenever you choose between real alternatives or add a dependency. Short and dated.

## Template
```
### D-NNN · Title · YYYY-MM-DD
Context:
Decision:
Alternatives considered:
Consequences:
```

### D-001 · Python CLI, files on disk · 2026-11-11
Context: Organisers say a command-line tool or lightweight app is enough; reliability beats polish.
Decision: Python 3.11+, typer CLI, JSON/YAML artefacts, no UI, no database.
Alternatives: web dashboard, service with queue.
Consequences: Faster to build and verify; demo is terminal-based, so it must be clean and narrated.

### D-002 · Validate-first gates decide acceptance · 2026-11-11
Context: Hard part is validity, not generation.
Decision: LLM proposes; deterministic gates (G1–G7) accept or reject.
Alternatives: LLM-as-judge for validity.
Consequences: More engineering up front, much stronger evidence.

### D-003 · Mutation limited to lines added by the reference patch · 2026-11-11
Context: Full-repo mutation is slow and irrelevant to the task.
Decision: Mutate only the patch's added lines with simple operators.
Alternatives: third-party mutation tools per language.
Consequences: Fast and language-agnostic; weaker than full mutation tools (documented in limitations).

### D-004 · Behavioural distinctness via cross-running tests · 2026-11-11
Context: "Different" must mean behaviour, not wording.
Decision: Run each task's tests against every other task's patch.
Alternatives: embedding similarity of descriptions.
Consequences: Directly proves variation; O(n²) runs, fine for ≤15 tasks.

### D-005 · Disk cache for every LLM call · 2026-11-11
Context: Cost limits, resumable runs, reliable demo.
Decision: Hash (model, prompt, params) → cached response; usage ledger.
Alternatives: none cheaper.
Consequences: Enables `demo --replay`; cache must never be used to hide failures in reported runs (record cache hits in the report).

### D-006 · Harbor as the task package format · 2026-11-23
Context: Klent Abistado (Hack2Skill) confirmed via email that the task interface follows the Harbor format (harborframework.com).
Decision: Packager emits Harbor task directories: instruction.md, task.toml, environment/ (or docker_image in task.toml), solution/solve.sh, tests/test.sh; verifier writes reward to /logs/verifier/reward.txt.
Alternatives: Custom format (would conflict with the supplied spec).
Consequences: We must read Harbor docs carefully and quote fields exactly; never guess schema_version.

### D-007 · Harbor CLI not installed; use Docker directly for now · 2026-11-23
Context: `harbor --version` is not recognised on this machine. Docker 29.3.1 is installed.
Decision: Build Harbor-compatible task directories and validate their structure manually + via Docker until Harbor CLI is confirmed available. Document as a gap in LIMITATIONS.md. Revisit once official environment is provided.
Alternatives: Install Harbor CLI now — but no confirmed install path for Windows; risk of version mismatch with organizer environment.
Consequences: We cannot run `harbor job run` locally yet; `tessera verify` will re-run the Docker container directly.

### D-008 · Two stand-in repos in different languages · 2026-11-23
Context: Official repo not yet provided; Klent confirmed we can work with any repo and swap later.
Decision: Choose two stand-in repos (shortlist to be proposed and approved by human). All repo specifics in config.yaml only.
Alternatives: Wait for official repo — wastes ~2 weeks of build time.
Consequences: Must prove pipeline is not hard-coded: "swapping repo = only config.yaml change + rerun."

### D-009 · CLI renamed tessera / tess (not factory) · 2026-11-23
Context: Project is called Tessera; `factory` as the CLI name is inconsistent and confusing.
Decision: CLI entry point is `tessera` with alias `tess`. The Python package folder stays `factory/` to avoid churn until all modules are built, then rename in one commit.
Alternatives: Rename package now — risks breaking import chains mid-build.
Consequences: pyproject.toml `[project.scripts]` updated: `tessera = "factory.cli:app"`.

### D-010 · Gates run cheapest-first; stop at first failure · 2026-11-23
Context: LLM calls (G7) are expensive; deterministic gates are free.
Decision: Order: G1 → G2 → G3 → G4 → G5 → G6 → G7. Stop and log at first failure. G7 only runs on tasks that passed G1–G6.
Alternatives: Run all gates always.
Consequences: Saves tokens; rejected tasks still logged with the first failing gate.

### D-011 · Mock LLM provider only in tests · 2026-11-23
Context: Official API access not yet issued; need to build and test without real calls.
Decision: A mock provider is allowed ONLY in tests. Any run using it is flagged and excluded from reports. Real runs require real credentials.
Alternatives: Use free-tier models — may not be available or permitted.
Consequences: Pipeline works end-to-end in tests without credentials; production runs need .env set up.

### D-012 · Official repo switch to pallets/click · 2026-11-25
Context: Official PDF restricts Track 1 to three designated repos only: pallets/click, colinhacks/zod, open-source-parsers/jsoncpp.
Decision: Select `pallets/click` (Python, pytest) as Tessera's submission repository. Stand-ins (PyJWT, validator.js) are retired from submission scope and kept only as local tests/fixtures.
Alternatives: colinhacks/zod (TypeScript), open-source-parsers/jsoncpp (C++).
Consequences: Pipeline core remains 100% config-driven via `configs/click.yaml`.

### D-013 · Bug-fix tasks strictly excluded · 2026-11-25
Context: Official PDF explicitly specifies: "Tasks must represent new feature-development tasks or changes to existing behaviour. Bug-fix tasks are out of scope."
Decision: Strictly disable any bug-fix axis in generation. Tasks focus entirely on feature additions, parameter validation, new ParamTypes, option interactions, and behaviour policies.
Alternatives: Allow bug-fix tasks (would violate official requirements).
Consequences: All generated candidate tasks represent genuine additive feature capabilities.

### D-014 · Pin Harbor framework to v0.25.x with per-task Dockerfile · 2026-11-25
Context: Official PDF specifies: "Track 1 tasks strictly adhere to the Harbor framework (version 0.25.x). Harbor is installed via pip install 'harbor==0.25.*'." Each task folder must contain an `environment/Dockerfile`.
Decision: Pin Harbor version to 0.25.x. Each task package includes its own `environment/Dockerfile` building from the exact base commit.
Alternatives: Relying on generic `docker_image` tag without `environment/` (prohibited by PDF spec).
Consequences: Harbor task packages are 100% compliant with organizer specifications and Docker layer caching ensures fast re-builds.

### D-015 · Upstream-novelty gate and SWE-bench test split artifacts · 2026-11-25
Context: Official PDF requires that generated features must not exist upstream, and test packages must include `tests/fail_to_pass.json` and `tests/pass_to_pass.json`.
Decision: Implement an upstream-novelty gate testing candidate feature tests against click's latest default branch; automatically generate `fail_to_pass.json` and `pass_to_pass.json` from real test node IDs.
Alternatives: Hand-curating test lists (error-prone, violates reproducibility).
Consequences: Proven originality and full SWE-bench benchmark interoperability.

### D-016 · Computation of `pass_to_pass.json` from upstream baseline · 2026-11-25
Context: Running `pytest` on `pallets/click` at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) inside Debian Linux Docker yields 2,434 passed, 24 skipped (all Windows-only `msvcrt`/editor/fd checks), 1 `xfailed` (`tests/test_chain.py::test_group_chaining`), and 31,000 deselected (`addopts = "-m 'not stress'"` in `pyproject.toml`).
Decision: Compute `pass_to_pass.json` from the exact 2,434 pytest node IDs that have outcome `passed` under upstream's default test command (`pytest`) inside the pinned Linux container, excluding Windows-only skips, `xfailed` tests, and `stress` iterations.
Alternatives: Including skipped tests (breaks cross-OS parity) or overriding `addopts` to run 31,000 stress iterations (adds ~5+ min per container evaluation).
Consequences: Every regression check protects 100% of Click's deterministic Linux baseline suite in ~12s per run (`configs/click_pass_to_pass.json`).

### D-017 · Harbor `[environment].network_mode = "public"` for local Docker compatibility · 2026-11-25
Context: Harbor 0.25.0 `harbor run` failed with `ValueError: network_mode='no-network' is not supported by EnvironmentType.DOCKER environment` unless dynamic egress sidecar is enabled; `harbor task init` explicitly emits `network_mode = "public"`.
Decision: Set `network_mode = "public"` in `task.toml` `[environment]` (matching `harbor task init`) and `environment_mode = "shared"` in `[verifier]` so `solve.sh` changes are visible to `test.sh`. Test offline safety separately via `docker run --network none`.
Alternatives: `"no-network"` (crashes local `harbor run` with Docker driver).
Consequences: Both `harbor run -a nop` and `harbor run -a oracle` execute cleanly in Docker, while test hermeticity is independently verified with `--network none`.

### D-018 · Add OpenAI SDK (`openai`) and GPT-6 role split · 2026-11-29
Context: Free-tier Gemini quota (`20` requests/day) blocked multi-task runs. OpenAI API access is active with GPT-6 models.
Decision: Install official `openai` SDK (`>=3.0.0`, installed `3.60.0`), support `max_completion_tokens` and `OPENAI_REASONING_EFFORT=low` in `factory/llm.py`, and use `gpt-6.1-terra` (planner/generator/repair) and `gpt-6.1-sol` (independent G7 solver).
Alternatives: Stay on free-tier Gemini (`limit: 20/day`) or single-model generator+solver.
Consequences: Zero daily request cap, independent G7 verification, and low estimated token cost (`~$1–$2` across 5 tasks).

### D-019 · Simplify to two model env vars and add G7 Fairness Audit · 2026-11-30
Context: Planner/generator/repair share one capable model (`LLM_MODEL=gpt-6.1-terra`) while G7 blind solving uses a stronger distinct model (`LLM_SOLVER_MODEL=gpt-6.1-sol`). Partial G7 failures (`< 1.0`) needed structured separation between specification gaps, over-specified tests, and genuine solver errors.
Decision: Remove unused planner role env vars; on `G7 reward < 1.0` run one structured `run_g7_fairness_audit` step (`instruction_gap` / `overspecified_test` / `solver_error`). Amendments re-run ALL gates + G7 once; `solver_error` requires programmatically verified verbatim quotes in `instruction.md` and labels the task `hard: solver 0.xx`.
Alternatives: Blindly accept all partial G7 failures without checking specification fairness.
Consequences: Eliminates false-negative test assertions (e.g. unstated docstring phrase checks on `task_002`) while keeping genuine hard tasks cleanly labeled.

### D-020 · Enforce task-shape diversity quotas and prompt normalization · 2026-11-30
Context: Unconstrained runs skewed toward "add one keyword parameter with validation" shapes, and raw pytest durations shifted prompt tail slices across Windows/Linux replay runs.
Decision: Classify shapes from actual `reference.patch` `src/` files and hunks; enforce `<= 2` single-kwarg tasks and `>= 3` multi-feature/module tasks across the accepted 5; add cross-run package overwrite/delete guards; normalize durations, temp paths, ports, timestamps, and unordered sets before hashing or slicing prompts.
Alternatives: Manual filtering after generation.
Consequences: Fully automated portfolio diversity (`task_006`, `task_007`, `task_012` span 2–3 `src/` modules each) and zero risk of clobbering prior runs.

### D-021 · Inconclusive G7 guard, portable Harbor resolution, curated evidence & judge UX · 2026-11-30
Context: Post-run audit found (1) two assertions on private `_effective_choices` / `_choice_availability_var` internals in `task_012` (masked because `G7_solver` failed edit synthesis twice and was marked `hard: solver 0.00` by `G7_audit`), (2) hardcoded local `harbor` path / `wsl -d Ubuntu`, and (3) fresh clones lacked local `runs/` cache for `tessera report` and `$0` `--replay`.
Decision: Remove those private assertions in `task_012` (`6/8` = `75%` mutation kill rate, logged in `MANUAL_STEPS.md`); add `classify_g7_inconclusive` (retry once, skip audit, never label `solver_error` or `hard`); resolve `harbor` from `PATH` or `TESSERA_HARBOR_CMD`; commit curated `evidence/` plus the 6 non-secret `task_001` replay cache files (`41.5 KB`); make `tessera doctor`, `tessera verify samples/`, and `tessera report` work cleanly out-of-the-box at `$0`.
Alternatives: Leave `evidence/` and `--replay` cache untracked, or weaken `task_012` / overfit new tests to chase `M02`/`M03` fallback mutants.
Consequences: Any judge can run `doctor`, `pytest`, `verify samples/`, `report`, and `tessera run -n 1 --replay` on a clean clone at `$0` with zero `.env` setup.

### D-022 · Keep model output inside the sandbox · 2026-11-30
Context: A security review found two host escapes for model output: a file name in a generated patch was interpolated into a `shell=True` command in G1 (command execution on Linux hosts), and SEARCH/REPLACE edit synthesis accepted `src/../..` paths (writes outside the worktree). Generated test file names reached shell strings, `run` silently executed generated code natively when `repo.docker_image` was empty, and containers had writable input mounts, no resource limits, and survived client timeouts.
Decision: Run any command carrying a model-chosen argument without a shell (`run_argv`); allow only plain relative paths (`is_safe_relpath`) and `test_<word>.py` test names (`safe_test_filename`); require edit targets to resolve inside `src/`; start every container through `docker_run` (`--network none`, `--cap-drop ALL`, `no-new-privileges`, `--pids-limit 1024`, `--memory 4g`, read-only input mounts, named container removed on timeout); make `tessera run` refuse native execution without `--unsafe-native`.
Alternatives: Quote paths with `shlex.quote` (not portable to `cmd.exe`); trust the model.
Consequences: Covered by accept/reject tests in `tests/test_security.py`; the `task_001` replay gives identical results under the hardened containers.

### D-023 · Reject tests that use private names only the reference patch introduces · 2026-11-30
Context: The `task_012` manual edit (MANUAL_STEPS.md) was needed because generated tests imported or patched `_effective_choices` and `_choice_availability_var`, helpers that exist only in the reference solution and are not declared in `instruction.md`. A solver cannot know them. `G7` missed it because the solver failed at edit synthesis.
Decision: Add `Precheck_interface` (`check_private_api_usage` in `factory/generator.py`), run after `Precheck_hygiene` with 1 repair slot. It parses the feature tests with `ast` and collects private (`_x`, not dunder) names of the patched package used through imports, attribute access on imported names, `getattr`/`setattr`/`monkeypatch.*attr(obj, "_x")` and `monkeypatch.setattr("pkg.mod._x", ...)`. An undeclared name that appears only on added patch lines is a violation; an undeclared name that already exists in the base repository is a warning in `validation_report.json`.
Alternatives: Reject every private name (would also reject `task_006`, which stubs Click's existing `_default_text_stdout` to simulate a missing stdout; a solver can see that helper); rely on `G7`/`G7_audit` only (already missed this case).
Consequences: Accept/reject tests in `tests/test_private_api.py`, including the real pre-audit `task_012` file (rejected) and all 5 submitted samples (accepted, 1 warning on `task_006`). Not yet exercised in a live batch.

### D-024 · Cap the scoped-context pattern at 2 per batch · 2026-11-30
Context: Batch 2 passed every diversity quota, but 3 of 5 tasks (`task_006`, `task_007`, `task_012`) share the activation mechanism "a rule that applies inside a `with` block". Judges score meaningful variation, so a repeated pattern is a risk even when the rules differ.
Decision: `classify_task_shape` sets `scoped_context_pattern` when added patch lines define a context manager, `ContextVar` or `__enter__`. `tessera run` accepts at most 2 such tasks; once 2 are accepted, the planner, requirements and implementation prompts forbid the pattern, `Precheck_shape` rejects it, and a further one fails `PortfolioQuota`. The prompt text changes only when the flag is set, so existing LLM cache keys (e.g. the `task_001` replay) are unchanged.
Alternatives: Leave it to the prior-titles hint (did not prevent it in Batch 2); cap modules at 1 per batch (would starve the grid on a 12-candidate budget).
Consequences: Tests in `tests/test_scoped_context_quota.py`; the classifier flags exactly the 3 Batch 2 tasks above and none of Batch 1. The submitted samples were not regenerated.

### D-025 · Drop the placeholder author email from `task.toml` · 2026-11-30
Context: Generated `task.toml` files listed `tessera@frontier-ai.org`, an address the team does not control. Harbor 0.25's `Author.email` is optional.
Decision: Emit `authors = [{ name = "Tessera Factory" }]` from `factory/packager.py`, and apply the same one-line metadata change to the 5 submitted `samples/*/task.toml` (logged in MANUAL_STEPS.md). Archived Batch 1 evidence is left as recorded.
Alternatives: Put a personal address in every package.
Consequences: No grading inputs change (`instruction.md`, `solution/`, `tests/`, `environment/` untouched).

### D-026 · Add a lightweight `tessera ui` menu built on Rich · 2026-12-01
Context: Judges benefit from one entry point that shows what works without Docker and what each step needs.
Decision: `factory/ui.py` renders a numbered menu with plain Rich output and line input. Each action runs an existing `tessera` command as a subprocess with a timeout and prints the equivalent command. The sample browser reads only `samples/*` and the recorded `evidence/<task>/validation_report.json`, and flags a `POST_AUDIT_NOTE.md` instead of recomputing numbers. Without an interactive terminal it prints the commands and exits. The look borrows from agent terminal UIs (rounded header, `●` / `⎿` result lines) in Tessera's violet. The same change passes `unsafe_native=False` from `tessera demo` to `run`, which previously received an unset Typer default that evaluated as true and skipped the native-execution guard.
Alternatives: Textual (full-screen, new dependency); arrow-key prompt libraries (unreliable in Git Bash on Windows); termcn / Ink (adds a Node toolchain); brainless (browser components, and a web UI is out of scope).
Consequences: No new dependencies. Existing commands are unchanged; live generation is deliberately not in the menu.

### D-027 · Restyle `tessera ui` after Claude Code's terminal components · 2026-12-01
Context: The first `tessera ui` (D-026) read as a plain list. The team wanted the look of the Claude components in the MIT-licensed brainless registry (brainless.swerdlow.dev), which are React web components imitating Claude Code's terminal.
Decision: Recreate their layouts in Rich, not their code: a two-column header with the title in the border and Tessera's tile mark; a slash menu (`/setup`, `/results`, `/samples`, `/rejected`, `/tests`, `/verify`, `/replay`, `/generate`, accepting a number, name or unique prefix; bare `tessera` opens it in a real terminal); a prompt between rules; the choice echoed on a grey bar; `⏺ Tool(arg)` / `⎿` result lines with elapsed time; each task's gates as a `✔`/`✘`/`◻` checklist; the reference patch as a numbered, tinted diff; and a permission box before the slow or paid actions (`/verify`, `/replay`, `/generate`). Tessera pink (`#FF3D7F`) replaces Claude's terracotta. The header's run numbers come from the latest non-replay `run_summary.json`.
Alternatives: Port the arrow-key radio group, slash-menu filtering and the animated thinking line. Rejected: raw key input and animation are the parts most likely to break on a judge's terminal, and the spinner would interleave with subprocess output.
Consequences: Still Rich only, no new dependencies. Input stays line-based (type, then Enter).

### D-028 · Replace the violet tile logo with the pink bloom-tile mark · 2026-12-01
Context: The team wanted a logo that reads as a tech brand. The old mark was four tiles with one in violet `#6D5BFF`.
Decision: Use the "Bloom tile" direction: four rounded petals with a square tile at the top and the foot, and a lowercase Figtree Bold wordmark. The palette is ink `#101010`, paper `#F8F6F6`, accent `#FF3D7F`, neutral `#918A8C` and tint `#F8E0E8` (`assets/brand.json`). `assets/` holds the light and dark lockups, the mark (SVG and 512 px PNG), the presentation slide (SVG and PNG) and `favicon.ico`. `tessera ui` uses the same pink and warm neutrals, and its header draws the mark in half blocks with the two tiles in pink. The logo tooling ran outside the repository, so it adds no dependencies.
Alternatives: Five other directions built from grid shapes.
Consequences: The two upper petals were traced from a reference logo and changed, so the mark sits close to that logo on purpose. Run a trademark search before using it publicly; passing the tool's distance check is not a clearance.

### D-029 · Submit Batch 3 instead of Batch 2 · 2026-12-01
Context: Batch 2 needed one manual test edit (`task_012`), had one `solver inconclusive` task, and 3 of 5 tasks used the scoped `with`-block pattern. `Precheck_interface` (D-023), the scoped-context quota (D-024) and the `G7` inconclusive guard had never run in a live batch.
Decision: Run one live batch (`tessera run -n 5 -o jobs/batch3`, run `2026-12-01__10-07-37`, `$0.9832`) from a clean clone of `main` and submit it if every accepted task passes all gates and an independent `tessera verify`. It did: 9 candidates, 5 accepted, 4 rejected; `35/36` mutants killed; 5/5 solved by `G7` on the first attempt; 0 scoped-context tasks; 0 manual edits. Batch 2 packages and evidence move to `evidence/runs/batch2/`.
Alternatives: Keep Batch 2 and explain its edit and overlap (the documented position until now); edit Batch 2 by hand to remove the overlap (more manual steps).
Consequences: `samples/` are unedited pipeline output. `tests/test_private_api.py` and `tests/test_scoped_context_quota.py` keep their Batch 2 checks against the archived copies and also cover Batch 3. The offline replay demo still replays Batch 2's `task_001`. Batch 3 `task_001` comes from the same grid cell as Batch 2 `task_001` (`Choice` aliases).

### D-030 · Refuse live runs without real LLM settings; read setup values from config · 2026-12-01
Context: `tessera run` without `.env` fell back to the test-only `mock` provider and spent Docker time on placeholder output before rejecting everything. `scripts/clean_container_check.sh` repeated the commit, image name and a sample folder that `config.yaml` and the packages already define, and `tessera report` carried a display override for the archived Batch 2 `task_012`.
Decision: `tessera run` (not `--replay`) stops before any work unless the provider is set and not `mock`, the generator and solver models are set and differ, and an API key is present; the check is shared with `tessera doctor --live` (`_live_llm_env`). The setup script reads `base_ref` and `docker_image` from `config.yaml` and the repository URL and Dockerfile from the first package in `samples/`. The `task_012` override is removed.
Alternatives: Warn and continue (still wastes a run); add new config keys for the repository URL (the packages already record it).
Consequences: Accept/reject tests in `tests/test_live_env_guard.py`. Verified on Windows PowerShell and in the Linux one-command check (`evidence/clean_container/verify_2026-12-01_batch3.log`).

### D-031 · Security review fixes: no shell for paths, escaped model text, safe task.toml · 2026-12-01
Context: An end-to-end security review of the repository found (1) `git worktree add/remove`, `git apply`, `git rev-parse` and the `N1` `git grep` built shell strings, and the temp-folder path in them was unquoted, so a path with a space (for example a Windows user name) broke every gate; (2) model-written text (task titles, rejection reasons, auditor verdicts, mutated code, Harbor errors) was printed as Rich markup, so a closing tag such as `[/bold]` raised `MarkupError` and aborted the whole run, and `[link=...]` could add terminal hyperlinks; (3) `task.toml` escaped quotes but not backslashes, so model text could produce an unparseable file; (4) `scripts/secret_scan.py` skipped `evidence/runs/` (its `runs/` filter matched any path) and crashed on Windows on the `.venv-wsl` symlink. Unused `reverse_patch` was also removed.
Decision: Run those git commands as argument lists without a shell (`run_argv`); escape model and tool text with `rich.markup.escape` before printing; build `task.toml` strings with `toml_str` (backslash first, then quotes, control characters to spaces) and parse the result with `tomllib` before returning it; quote the image name in `tessera doctor`; make the secret scan skip only top-level local folders.
Alternatives: Keep shell strings and quote each argument (easy to miss one); strip brackets from model text (loses information).
Consequences: Tests in `tests/test_hardening.py` (hostile `task.toml` text, markup, a worktree under a path with a space; the space test fails on the previous code). `pip-audit` of `uv.lock`: no known vulnerabilities. The task images pin `pytest 9.0.2` (see LIMITATIONS.md).

