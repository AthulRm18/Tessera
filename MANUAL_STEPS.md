# MANUAL_STEPS.md

Every manual action touching generated output must be recorded here. The organisers require transparency. Goal: this file stays empty or near-empty.

| Date | Person | Task id | What was changed manually | Why | Could the pipeline do this automatically? |
|---|---|---|---|---|---|
| 2026-11-30 | Agent/User | `2026-11-30__00-24-41` (`task_001`–`005`) | Moved batch1 folders (`packages/click`, `samples`, `evidence`, `runs/click/2026-11-30__00-24-41`) to `runs/archive_batch_2026-11-30/` during offline `--replay` setup and moved them back; then archived read-only under `evidence/runs/batch1/`. Zero task contents altered (`SHA-256` verified 100% identical across `samples/`, `packages/click/`, `evidence/`, and run dirs). | Prevented replay check from colliding with batch1 paths while preserving evidence. | Yes — added per-`run_id` package isolation and cross-run overwrite guard in Step 1. |
| 2026-11-30 | Agent/User | `2026-11-30__01-25-29` (`task_001`, `002`, `006`, `007`, `012`) | Temporarily archived Batch 2 packages/samples/evidence under `evidence/runs/batch2/` before testing a post-fix run (`2026-11-30__02-55-13`, cancelled after 3 calls), then restored Batch 2 untouched back to `packages/click/`, `samples/`, `evidence/`, and `runs/click/` (`manifest.json` regenerated). Zero task contents edited manually. | Preserved verified Batch 2 packages and avoided burning extra API tokens after user chose to keep Batch 2. | Yes — future `--replay` runs isolate outputs under `_replays/<run_id>` automatically when existing packages are owned by another run id. |

## Setup-only manual steps (not generation)
List one-time environment steps (installing the target repo's dependencies, adding API keys locally, etc.).

- 
