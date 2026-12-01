# MANUAL_STEPS.md

Every manual action touching generated output must be recorded here. The organisers require transparency. Goal: this file stays empty or near-empty.

| Date | Person | Task id | What was changed manually | Why | Could the pipeline do this automatically? |
|---|---|---|---|---|---|
| 2026-11-30 | Agent/User | `2026-11-30__00-24-41` (`task_001`–`005`) | Moved batch1 folders (`packages/click`, `samples`, `evidence`, `runs/click/2026-11-30__00-24-41`) to `runs/archive_batch_2026-11-30/` during offline `--replay` setup and moved them back; then archived read-only under `evidence/runs/batch1/`. Zero task contents altered (`SHA-256` verified 100% identical across `samples/`, `packages/click/`, `evidence/`, and run dirs). | Prevented replay check from colliding with batch1 paths while preserving evidence. | Yes — added per-`run_id` package isolation and cross-run overwrite guard in Step 1. |
| 2026-11-30 | Agent/User | `2026-11-30__01-25-29` (`task_001`, `002`, `006`, `007`, `012`) | Temporarily archived Batch 2 packages/samples/evidence under `evidence/runs/batch2/` before testing a post-fix run (`2026-11-30__02-55-13`, cancelled after 3 calls), then restored Batch 2 untouched back to `packages/click/`, `samples/`, `evidence/`, and `runs/click/` (`manifest.json` regenerated). Zero task contents edited during restore. | Preserved verified Batch 2 packages and avoided burning extra API tokens after user chose to keep Batch 2. | Yes — future `--replay` runs isolate outputs under `_replays/<run_id>` automatically when existing packages are owned by another run id. |
| 2026-11-30 | Agent/User | `task_012_types_option_inter` | **One surgical test edit after the fairness audit (`task_012`)**: in `samples/task_012_types_option_inter/tests/feature/test_scoped_choice_availability.py`, removed imports/assertions referencing private helper `click.globals._effective_choices` inside `test_unrelated_instance_uses_original_choices_with_active_scope` (keeping all public-behaviour assertions), removed `test_unscoped_choices_before_availability_variable_exists` (whose fail-to-pass checks depended on private `_choice_availability_var` and `_effective_choices`), and removed that node ID from `samples/task_012_types_option_inter/tests/fail_to_pass.json` (`15 -> 14` tests; `AC1–AC10` all remain covered). Re-verified inside Docker at `$0` (`G1–G5` passed, `G6` `6/8 = 75%` with `M02`/`M03` surviving, `N1` passed, Harbor `nop=0.0` / `oracle=1.0`). | The automated generator leaked two private helper/variable names (`_effective_choices`, `_choice_availability_var`) from `reference.patch` into tests without declaring them in `instruction.md`, and `G7_solver` + `G7_audit` missed the test flaw because `G7_solver` failed at edit synthesis (empty patch, `reward=0.0`) before reaching pytest. | Yes — add a deterministic AST/symbol check comparing test imports/attribute lookups against `instruction.md` public symbols before accepting, and reject/audit empty-patch edit-synthesis failures separately from test failures. |
| 2026-11-30 | Agent | pipeline follow-up to the `task_012` row above | No generated output changed. Implemented the proposed automatic fix as `Precheck_interface` (D-023): it rejects the original pre-audit `task_012` tests and accepts all 5 current samples. The samples were not regenerated (no API key available). | Close the gap that required the `task_012` edit. | Yes — now automatic for future runs. |
| 2026-11-30 | Agent | all 5 `samples/*/task.toml` | Removed the placeholder author email: `{ name = "Tessera Factory", email = "tessera@frontier-ai.org" }` -> `{ name = "Tessera Factory" }` (one line per file). No other file in any package changed; `instruction.md`, `solution/`, `tests/` and `environment/` are byte-identical, so grading is unaffected. Re-verified with `tessera verify samples/` in a clean container (see README). | The address was not one the team controls; Harbor 0.25 `Author.email` is optional. | Yes — done: `factory/packager.py` now emits the author without an email (D-025). |
| 2026-12-01 | Agent/User | Batch 3 `2026-12-01__10-07-37` (`task_001`, `002`, `003`, `007`, `009`) | Promoted Batch 3 to the submission: ran `tessera run -n 5 -o jobs/batch3` in a separate clean clone, copied its `samples/`, per-task `evidence/`, `evidence/rejected/`, distinctness/coverage files, Harbor `reward.txt`/`grading_summary.json` and run files (`evidence/runs/batch3/`) into the repository, and moved the Batch 2 packages and evidence to `evidence/runs/batch2/samples/` and `evidence/runs/batch2/evidence/`. **No file inside any Batch 3 package was edited.** Two unit tests that read Batch 2 samples by path now read the archived copies. | Submit packages that needed zero manual edits, with the scoped-context quota and `Precheck_interface` active. | Partly: `-o` already isolates a run; choosing which batch becomes `samples/` stays a human decision. |

### Exact diff for `task_012_types_option_inter` (post-audit surgical test edit, Batch 2; package now archived under `evidence/runs/batch2/samples/`)

```diff
diff --git a/samples/task_012_types_option_inter/tests/fail_to_pass.json b/samples/task_012_types_option_inter/tests/fail_to_pass.json
index 49bb043..967e2ff 100644
--- a/samples/task_012_types_option_inter/tests/fail_to_pass.json
+++ b/samples/task_012_types_option_inter/tests/fail_to_pass.json
@@ -10,7 +10,6 @@
   "tests/feature/test_scoped_choice_availability.py::test_unrelated_instance_uses_original_choices_with_active_scope",
   "tests/feature/test_scoped_choice_availability.py::test_copied_context_inherits_snapshot_and_changes_are_independent",
   "tests/feature/test_scoped_choice_availability.py::test_async_tasks_and_threads_do_not_leak_scopes",
-  "tests/feature/test_scoped_choice_availability.py::test_unscoped_choices_before_availability_variable_exists",
   "tests/feature/test_scoped_choice_availability.py::test_original_metadata_and_representation_are_unchanged",
   "tests/feature/test_scoped_choice_availability.py::test_nested_empty_scope_restores_all_observable_surfaces",
   "tests/feature/test_scoped_choice_availability.py::test_import_remains_light_and_unscoped_cli_still_works"
diff --git a/samples/task_012_types_option_inter/tests/feature/test_scoped_choice_availability.py b/samples/task_012_types_option_inter/tests/feature/test_scoped_choice_availability.py
index 92b38a8..7b833ea 100644
--- a/samples/task_012_types_option_inter/tests/feature/test_scoped_choice_availability.py
+++ b/samples/task_012_types_option_inter/tests/feature/test_scoped_choice_availability.py
@@ -243,7 +243,6 @@ def test_exceptional_exit_and_distinct_instances():
 
 # AC6
 def test_unrelated_instance_uses_original_choices_with_active_scope():
-    from click.globals import _effective_choices
     from click.globals import choice_availability
 
     scoped = click.Choice(["a", "b"])
@@ -252,7 +251,6 @@ def test_unrelated_instance_uses_original_choices_with_active_scope():
     option = click.Option(["--value"], type=unrelated)
 
     with choice_availability(scoped, ["a"]):
-        assert _effective_choices(unrelated) is unrelated.choices
         assert unrelated.convert("b", None, None) == "b"
         assert unrelated.get_metavar(option, ctx) == "[a|b]"
         assert [item.value for item in unrelated.shell_complete(ctx, option, "")] == [
@@ -260,7 +258,6 @@ def test_unrelated_instance_uses_original_choices_with_active_scope():
             "b",
         ]
 
-    assert _effective_choices(unrelated) is unrelated.choices
     assert unrelated.convert("a", None, None) == "a"
 
 
@@ -347,22 +344,6 @@ def test_async_tasks_and_threads_do_not_leak_scopes():
     assert metavar() == "[a|b|c]"
 
 
-# AC8
-def test_unscoped_choices_before_availability_variable_exists(monkeypatch):
-    import click.globals as click_globals
-
-    monkeypatch.delattr(click_globals, "_choice_availability_var", raising=False)
-    choice = click.Choice(["a", "b"])
-    ctx = click.Context(click.Command("cmd"))
-    option = click.Option(["--value"], type=choice)
-
-    assert click_globals._effective_choices(choice) is choice.choices
-    assert choice.convert("b", None, None) == "b"
-    assert choice.get_metavar(option, ctx) == "[a|b]"
-    assert choice.get_invalid_choice_message("x", None) == "'x' is not one of 'a', 'b'."
-    assert [item.value for item in choice.shell_complete(ctx, option, "")] == ["a", "b"]
-
-
 # AC8
 def test_original_metadata_and_representation_are_unchanged():
     from click.globals import choice_availability
```

## Setup-only manual steps (not generation)
List one-time environment steps (installing the target repo's dependencies, adding API keys locally, etc.).

None.
