# Post-Audit Addendum — `task_012_types_option_inter`

Original `validation_report.json` and `task_metadata.json` in this directory are preserved untouched as historical records of Batch 2 (`run_id: 2026-11-30__01-25-29`).

## What changed after the fairness audit (2026-11-30)

During the post-run audit, two tests in `samples/task_012_types_option_inter/tests/feature/test_scoped_choice_availability.py` were found to reference undeclared private symbols from `solution/reference.patch` (`click.globals._effective_choices` and `click.globals._choice_availability_var`).

**One surgical test edit after the fairness audit (`task_012`), logged in `MANUAL_STEPS.md`:**
- In `test_unrelated_instance_uses_original_choices_with_active_scope` (`# AC6`), removed `from click.globals import _effective_choices` and the two `assert _effective_choices(unrelated) is unrelated.choices` lines while preserving all public-behaviour assertions (`unrelated.convert`, `get_metavar`, `shell_complete`).
- Removed `test_unscoped_choices_before_availability_variable_exists` (`# AC8`, whose fail-to-pass assertion relied directly on `_choice_availability_var` deletion and `_effective_choices`) and removed its node ID from `samples/task_012_types_option_inter/tests/fail_to_pass.json` (`15 -> 14` tests; `AC1–AC10` remain covered).

## Re-verification inside Docker after the surgical edit (`$0`, `OPENAI_API_KEY=""`)

- **G1 (`run_g1`)**: PASSED (`Patch applied cleanly; syntax ok`)
- **G2 (`run_g2`)**: PASSED (`0/14` pass on base with `import_error`; `14/14` pass with `reference.patch`)
- **G3 (`run_g3`)**: PASSED (`2434 passed, 0 failed, 0 errors, 24 skipped` before -> `2434 passed, 0 failed, 0 errors, 24 skipped` after)
- **G4 (`run_g4`)**: PASSED (`3/3` identical runs: `14 passed, 0 failed`)
- **G5 (`run_g5_traceability`)**: PASSED (`10/10` ACs covered, `14` tests, `0` orphan tests, `0` undeclared symbols)
- **G6 (`run_g6_mutation`)**: PASSED threshold (`6/8` = `75.0% >= 70%`; operators: `is_none_flip`, `not_in_flip`, `raise_remove`, `return_val_none`), **with 2 new surviving mutants**:
  - `M02_return_val_none (src/click/globals.py: return choice.choices -> return None)`
  - `M03_return_val_none (src/click/globals.py: return choice.choices -> return None)`
- **N1 (`run_n1_upstream_novelty`)**: PASSED (`fetched_origin=True`, `choice_availability` absent on `origin/HEAD`, feature tests fail on `origin/HEAD`)
- **Official Harbor `0.25.0` verification (`tessera verify samples/task_012_types_option_inter`)**:
  - `nop` reward: `0.0` (`jobs/verify_task_012_types_option_inter_nop/2026-11-30__07-51-27/task_012_types_option_inter__iwvjY2c/verifier/reward.txt`)
  - `oracle` reward: `1.0` (`jobs/verify_task_012_types_option_inter_oracle/2026-11-30__07-52-15/task_012_types_option_inter__wfUKLAY/verifier/reward.txt`)
- **Solver note**: Historical `G7_solver` failed after 2 edit-synthesis attempts (`reward=0.0`, empty patch due to `FIND block not matched verbatim in src/click/types.py: '    name = "choice"'`), and `G7_audit` accepted on verbatim instruction quotes (`verdict="solver_error"`, `hard: solver 0.00`). Unless a capped solver rerun is approved, `task_012` solver difficulty remains unverified/inconclusive.
