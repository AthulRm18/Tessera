<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/tessera-logo-dark.svg">
    <img src="./assets/tessera-logo.svg" width="280" alt="Tessera" />
  </picture>
</p>

<h3 align="center">Automated Coding Task Factory</h3>

<p align="center">
  Point it at an open-source codebase. Get back <b>tested, ready-to-use coding tasks</b> for evaluating AI coding agents.
</p>

<p align="center">
  <a href="https://tessera.atharv.site"><b>Browse the 5 tasks and the evidence in the live explorer → tessera.atharv.site</b></a>
</p>
<p align="center">
  <a href="https://www.youtube.com/watch?v=DjRwKbq4KLI"><b>▶ Watch the demo video on YouTube</b></a>
</p>


<p align="center">
  <img alt="Harbor 0.25.0" src="https://img.shields.io/badge/Harbor-0.25.0-FF3D7F?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-918A8C?style=flat-square&logo=python&logoColor=white">
  <img alt="Target pallets/click 8.5.1" src="https://img.shields.io/badge/target-pallets%2Fclick%208.5.1-918A8C?style=flat-square">
  <a href="https://github.com/AthulRm18/Tessera/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/AthulRm18/Tessera/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/AthulRm18/Tessera/actions/workflows/ci.yml"><img alt="Pipeline tests (live count from the latest CI run on main)" src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FAthulRm18%2FTessera%2Fbadges%2Ftests.json&style=flat-square&cacheSeconds=300"></a>
  <img alt="Accepted tasks 5 of 5" src="https://img.shields.io/badge/accepted%20tasks-5%2F5-2ea44f?style=flat-square">
</p>

<p align="center">
  <b>Innodata Frontier AI Hackathon 2026 · Track 1</b> · Team <b>Infinite Loops</b>
</p>

<p align="center">
  <a href="#at-a-glance">At a glance</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#results">Results</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#the-5-tasks">The 5 tasks</a> ·
  <a href="#judging-criteria">Judging criteria</a> ·
  <a href="#setup">Generate your own</a> ·
  <a href="#team">Team</a>
</p>

---
<img width="2854" height="1974" alt="homepage-and-terminal-menu" src="https://github.com/user-attachments/assets/53ab2962-88ce-4c26-80cd-2243e669c6ed" />


## <img src="assets/icons/tools-sparkles.svg" width="24" height="24" alt=""> The idea

To test an AI coding agent, you need good coding tasks: a clear request, a working reference solution, and tests that prove whether the job was done. Writing these by hand is slow, and tasks written by AI are often broken.

**Tessera writes the tasks with AI, then refuses to trust them.** Every task goes through a series of automatic checks. If a task fails any check, it is thrown away. Only tasks that pass everything are kept.

We ran it on [`pallets/click`](https://github.com/pallets/click), a popular Python library. It produced **9 candidate tasks, rejected 4, and kept 5**. Every kept task passes the official Harbor checks, and nobody edited them by hand.

<a id="at-a-glance"></a>

## <img src="assets/icons/other-zap.svg" width="24" height="24" alt=""> At a glance

| | |
|---|---|
| **What it is** | A Python command-line tool (`tessera`) that turns a codebase into coding tasks |
| **Target repo** | `pallets/click` 8.5.1, pinned at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| **Output format** | [Harbor](https://harborframework.com) `0.25.x` task packages |
| **Tasks delivered** | **5 accepted**, all in [`samples/`](samples/), **zero manual edits** |
| **Official check** | Every task: `nop = 0.0` and `oracle = 1.0` |
| **Test quality** | Tests catch **35 of 36** deliberately broken solutions (97.2%) |
| **Solvable?** | A separate AI solved **all 5** tasks from the instructions alone |
| **Cost of the run** | About **\$0.98** and **45 minutes** for the whole batch |

---

<a id="try-it"></a>

## <img src="assets/icons/playback-play.svg" width="24" height="24" alt=""> Try it in one command

You only need **Docker**, on Linux or on Windows with WSL2. No Python, no Harbor, no API key.

**Linux / WSL2 terminal:**

```bash
# Get a fresh copy, go into it and run the whole check (about 15 minutes).
# Each step runs only if the one before it worked.
cd ~ && git clone https://github.com/AthulRm18/Tessera.git tessera-check && cd tessera-check && \
  docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" \
  python:3.12-slim bash scripts/clean_container_check.sh
```

**Windows (PowerShell):**

```powershell
# Runs the same check inside WSL2 (about 15 minutes). Needs WSL2 with Ubuntu, and Docker Desktop
# with Settings > Resources > WSL integration turned on for Ubuntu.
# If Ubuntu is not your default WSL distro, write "wsl -d Ubuntu -e bash ..." instead.
wsl -e bash -lc 'cd ~ && git clone https://github.com/AthulRm18/Tessera.git tessera-check && cd tessera-check && docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" python:3.12-slim bash scripts/clean_container_check.sh'
```

> [!WARNING]
> Run it in a fresh clone, not a copy you work in: the check re-downloads `target_repo/` and replaces `.venv/`. On WSL2, keep the clone in your Linux home folder (`~`), not under `/mnt/c`. The Windows command does this for you.

> [!NOTE]
> **Running it from a script or CI?** Leave out `-it` (in both the Linux and the Windows command). The check then runs the same steps and ends without opening the menu, so it never waits for input. (With `-it` but no terminal attached, Docker refuses to start with "the input device is not a TTY".)

<details>
<summary><b>Running it again, or troubleshooting?</b></summary>

**Repeat the check in the same copy** without cloning again (safe to run as often as you like):

```bash
# Linux / WSL2 terminal
cd ~/tessera-check && docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" \
  python:3.12-slim bash scripts/clean_container_check.sh
```

```powershell
# Windows (PowerShell)
wsl -e bash -lc 'cd ~/tessera-check && docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" python:3.12-slim bash scripts/clean_container_check.sh'
```

**Start over from a fresh clone.** If `~/tessera-check` already exists, `git clone` stops with "already exists". Delete the old copy, then paste the block again:

```bash
# Linux / WSL2 terminal
rm -rf ~/tessera-check
```

```powershell
# Windows (PowerShell)
wsl -e bash -lc 'rm -rf ~/tessera-check'
```

**`Permission denied` when deleting?** The check runs as root inside Docker and gives every file back to you when it ends, even after Ctrl+C. A copy made by an older version may still hold root-owned files. Give them back first (no sudo needed), then delete as above:

```bash
# Linux / WSL2 terminal
cd ~/tessera-check && docker run --rm -v "$PWD:$PWD" -w "$PWD" python:3.12-slim chown -R "$(id -u):$(id -g)" .
```

```powershell
# Windows (PowerShell)
wsl -e bash -lc 'cd ~/tessera-check && docker run --rm -v "$PWD:$PWD" -w "$PWD" python:3.12-slim chown -R "$(id -u):$(id -g)" .'
```

**`wsl` opens the wrong Linux** (for example `docker-desktop`)? Add `-d Ubuntu`: `wsl -d Ubuntu -e bash -lc '...'`.

</details>

This starts from an empty container, installs everything, and then:

1. checks the setup (`tessera doctor`),
2. runs our own test suite (`pytest`),
3. runs the official Harbor `nop` and `oracle` checks on all 5 tasks,
4. reruns the whole pipeline on one task offline, using saved AI answers (`tessera run --replay`, no API key, no cost),
5. opens the Tessera menu, so you can browse the accepted and rejected tasks, their tests and the recorded results (press `q` to quit).

| Menu | What it does |
|---|---|
| `/setup` | Check Docker, Harbor, git, Python and disk space |
| `/results` | Show the recorded results tables |
| `/samples` | Browse the 5 accepted tasks: gate checklist, instructions, tests, reference diff, package files |
| `/rejected` | Browse the 4 rejected tasks: which check failed and why, their requirements and diff |
| `/tests` | Run our own test suite |
| `/verify` | Re-check all 5 tasks in Docker (`nop = 0.0`, `oracle = 1.0`) |
| `/replay` | Replay a past run offline from saved AI answers (no API calls) |
| `/generate` | Generate new tasks for real (needs your own API key, see [Generate your own tasks](#setup)) |

Each menu action displays the command it executes, allowing you to run it manually whenever needed.

The container mounts the repository and `/tmp` at the same paths as on your machine, because Tessera starts its task containers through your machine's Docker.

This one command is all you need to check our work. To generate new tasks or change Tessera's code, see [Generate your own tasks](#setup).

**You should see:** every setup check PASS, all tests passed, and `nop = 0.0` / `oracle = 1.0` for every task, and the replay reporting `Cache hits: 6/6`. The internet is used only for installing. We last ran this on 3 Dec 2026 on a fresh clone of `main` (`9cbbd03`): every setup check PASS, `200 passed`, all 5 tasks correct, and the replay accepted `task_001` with `Cache hits: 6/6`, in `815s` ([log](evidence/clean_container/verify_2026-12-03_main_9cbbd03.log)). Running it a second time in the same folder gives the same result ([log](evidence/clean_container/verify_2026-12-02_new-fixes_35d8151_run2_same_folder.log)), and afterwards the folder deletes without sudo, also after Ctrl+C ([log](evidence/clean_container/verify_2026-12-02_new-fixes_35d8151_ctrl-c.log)). Earlier runs are kept in [`evidence/clean_container/`](evidence/clean_container/).

---

<a id="results"></a>

## <img src="assets/icons/metrics-chart-bar.svg" width="24" height="24" alt=""> Results

These numbers are from our real submitted run (Batch 3, run `2026-12-01__10-07-37`). Each one links back to saved files in [`evidence/`](evidence/): [`run_summary.json`](evidence/runs/batch3/run_summary.json) and each task's `validation_report.json`.

| What we measured | Result | What it means |
|---|---|---|
| **Tasks accepted** | **5 / 5** (9 tried, 4 rejected) | Only tasks that pass every check are shipped |
| **Harbor `nop` / `oracle`** | **5 / 5** (`0.0` / `1.0`) | The original code fails the tests; the reference solution passes them |
| **Mutation testing** | **35 / 36** caught (97.2%) | When we break the solution on purpose, the tests notice |
| **Existing Click tests** | **2,434 / 2,434** pass | The new features don't break anything already in Click |
| **Not already in Click** | **5 / 5** new | None of the features exist in Click's latest code |
| **Tasks are different** | **5 / 5** unique, 0 overlaps | Each task's tests fail on every other task's solution |
| **Blind AI solver** | **5 / 5** solved on first try | The instructions are clear enough to solve the task |
| **Fair test wording** | **123 / 123** messages | Every error message the tests check uses words from the instructions, so the agent is never graded on wording it wasn't told ([check](evidence/fairness_check.json)) |
| **Our own test suite** | **200 / 200** passed, **0** secrets | The pipeline itself is tested, no keys are leaked, and AI-written code runs without our API keys |
| **Cost and time** | **\$0.9832** (est.), `446,215` tokens, `2,673s` | Cheap enough to run again and again |

Older runs (Batch 1 and 2) are kept in [`evidence/runs/`](evidence/runs/). Full numbers: [docs/VALIDATION.md](docs/VALIDATION.md).

---

<a id="how-it-works"></a>

## <img src="assets/icons/tools-settings.svg" width="24" height="24" alt=""> How it works

```mermaid
flowchart LR
    A["1. Read the<br/>codebase"] --> B["2. Pick varied<br/>feature ideas"]
    B --> C["3. AI writes request,<br/>solution and tests"]
    C --> D["4. Quick<br/>sanity checks"]
    D --> E["5. Proof checks<br/>(tests, old suite, repeats)"]
    E --> F["6. Break the solution<br/>on purpose"]
    F --> G["7. Official Harbor check<br/>+ not already in Click"]
    G --> H["8. Blind AI<br/>tries to solve it"]
    H --> I["9. Make sure tasks<br/>are all different"]
    I --> J["Package"]
```

### The checks, in plain words

| Check | Question it answers |
|---|---|
| **Quick sanity checks** | Is there real code? Do the new tests actually fail before the feature exists? Do the tests only use things the instructions mention? |
| **Proof checks** (`G1`–`G5`) | Does the solution apply cleanly? Does every requirement have a test? Do all 2,434 existing Click tests still pass? Are results the same when run 3 times? |
| **Mutation testing** (`G6`) | If we put small bugs into the solution, do the tests catch them? (Runs in Docker with no internet.) |
| **Harbor `nop` / `oracle`** | The official hackathon check. Unchanged code must score `0.0`; the reference solution must score `1.0`. |
| **Upstream novelty** (`N1`) | Does the feature already exist in Click's newest code? If yes, reject it. |
| **Blind AI solver** (`G7`) | A different AI model sees **only** the instructions. Can it solve the task? If it fails on a real test, a second model checks whether the instructions were unfair. |
| **Variety rules** | Are the tasks about different behaviours and different files? At least 3 tasks must touch more than one module. |

### Do the checks themselves work?

Each check has its own unit tests on a tiny fixture repo, with no AI calls and no network. They run on every push in [CI](.github/workflows/ci.yml) (200 tests).

| Check | Accepts a good task | Rejects a bad one | Test file |
|---|:---:|:---:|---|
| `G1` patch applies | ✅ | ✅ malformed patch | [test_gates.py](tests/test_gates.py) |
| `G2` tests fail before the feature | ✅ | ✅ tests that already pass | [test_gates.py](tests/test_gates.py) |
| `G3` old tests still pass | ✅ | ✅ patch that breaks existing tests | [test_gates.py](tests/test_gates.py) |
| `G4` same result 3 times | ✅ | — | [test_gates.py](tests/test_gates.py) |
| Quick sanity: real code added | — | ✅ comments only / tests mostly pass already | [test_early_rejection.py](tests/test_early_rejection.py) |
| Quick sanity: no network or real secrets | ✅ | ✅ | [test_scope_rules.py](tests/test_scope_rules.py) |
| Quick sanity: no hidden private names | ✅ all 5 samples | ✅ | [test_private_api.py](tests/test_private_api.py) |
| Error wording was in the instructions | ✅ | ✅ | [test_fairness_check.py](tests/test_fairness_check.py) |
| `G7` fairness audit | ✅ | ✅ | [test_generator.py](tests/test_generator.py) |
| Variety rules: spots single-argument vs multi-module tasks | ✅ multi-module | ✅ flags single-argument | [test_generator.py](tests/test_generator.py) |

`G5`, `G6` and `N1` call an AI model, Docker or the network, so their unit tests replace them with stand-ins. Their real evidence is the batch run: `G5` rejected `task_004`, and `G6` caught 35 of 36 broken solutions.

All settings (which repo, which thresholds) live in [config.yaml](config.yaml) and [configs/click.yaml](configs/click.yaml), not in the code.

---

<a id="the-5-tasks"></a>

## <img src="assets/icons/money-package.svg" width="24" height="24" alt=""> The 5 tasks

All five are in [`samples/`](samples/), exactly as the pipeline produced them.

| Task | What the AI agent has to build | Files changed | Bugs caught | `nop` / `oracle` | Blind AI |
|---|---|---|---:|:---:|:---:|
| [`task_001`](samples/task_001_types_parameter_va/) | `aliases=` for `click.Choice`: extra words that map to existing choices | `types.py` | 11/11 | 0.0 / 1.0 | <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> |
| [`task_002`](samples/task_002_termui_custom_param/) | `max_invalid_attempts=` for `click.prompt`: stop asking after N bad answers | `termui.py` | 4/4 | 0.0 / 1.0 | <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> |
| [`task_003`](samples/task_003_decorators_option_inter/) | `@exclusive_options(...)`: options that can't be used together | `decorators.py`, `core.py`, `__init__.py` | 11/12 | 0.0 / 1.0 | <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> |
| [`task_007`](samples/task_007_globals_idempotency/) | `get_context_chain()`, plus help text written only once per key | `globals.py`, `formatting.py` | 3/3 | 0.0 / 1.0 | <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> |
| [`task_009`](samples/task_009_exceptions_context_or_c/) | Errors in chained subcommands say which command failed | `exceptions.py`, `types.py` | 6/6 | 0.0 / 1.0 | <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> |

Each task covers a different kind of behaviour: validation rules, custom parameter types, option interaction, idempotency, and command chaining.

<details>
<summary><b>What's inside each task folder</b></summary>

Each folder is a complete Harbor `0.25.x` task (`schema_version = "1.4"`):

```text
task_XXX_.../
├── instruction.md          ← what the agent is asked to build
├── task.toml               ← metadata (repo, commit, license)
├── environment/Dockerfile  ← builds Click at the pinned commit
├── solution/
│   ├── solve.sh
│   └── reference.patch     ← the working answer
└── tests/
    ├── test.sh
    ├── grade.py
    ├── fail_to_pass.json   ← new tests that must go from fail to pass
    ├── pass_to_pass.json   ← existing tests that must keep passing
    └── feature/            ← the new feature tests
```

</details>

### <img src="assets/icons/indicators-circle-x.svg" width="20" height="20" alt=""> What got rejected (and why)

Rejecting bad tasks is the point. These 4 were thrown out automatically in the same run:

| Candidate | Why it was rejected |
|---|---|
| `task_004` | One requirement still had no test after 2 repair attempts (`G5`) |
| `task_005` | Too simple: it only added one argument check, and our variety rules require broader changes |
| `task_006` | The official Harbor `nop` check crashed instead of returning `0.0` |
| `task_008` | The blind AI solver produced no usable answer, even after a retry |

Their files are kept in [`evidence/rejected/`](evidence/rejected/).

---

<a id="judging-criteria"></a>

## <img src="assets/icons/identity-shield-check.svg" width="24" height="24" alt=""> How we meet the judging criteria

| Hackathon criterion | What we did | Where to check |
|---|---|---|
| **1. Implementation & Repeatability** | One CLI runs the whole pipeline. One Docker command checks everything from scratch. Works on Linux and on Windows (via WSL2). No manual edits to submitted tasks. | [Try it](#try-it), [clean container log](evidence/clean_container/verify_2026-12-02_new-fixes_34a76d6.log), [MANUAL_STEPS.md](MANUAL_STEPS.md) |
| **2. Validity & Validation Evidence** | All 5 tasks pass `nop = 0.0` / `oracle = 1.0`. Mutation testing 35/36. All 2,434 existing tests still pass. Rejections are logged, not hidden. | [`evidence/`](evidence/), [docs/VALIDATION.md](docs/VALIDATION.md) |
| **3. Task Quality & Novelty** | Real new features (no bug fixes). Checked against Click's latest code. 5 different behaviour types, 3 tasks touching multiple modules. A blind AI solved each from the instructions alone. Why each feature is realistic, with real Click requests where they exist (and an honest note on the weakest one). | [`samples/`](samples/), [distinctness matrix](evidence/distinctness_matrix.json), [why these features are realistic](docs/TECHNICAL_EXPLANATION.md#why-these-features-are-realistic) |

**Required deliverables:**

- <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> Runnable source code with setup instructions: this README
- <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> At least 5 accepted tasks from `pallets/click`: [`samples/`](samples/)
- <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> Validation evidence, logs, failure cases and manual fixes: [`evidence/`](evidence/), [MANUAL_STEPS.md](MANUAL_STEPS.md)
- <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> Technical explanation: [docs/TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md)
- <img src="assets/icons/indicators-circle-check.svg" width="16" height="16" alt="yes"> All models and tools declared: [docs/MODELS.md](docs/MODELS.md)

---

<a id="setup"></a>

## <img src="assets/icons/code-terminal.svg" width="24" height="24" alt=""> Generate your own tasks

> [!TIP]
> **Only checking our work?** You don't need this section. [The one command above](#try-it) does everything: setup, tests, all 5 Harbor checks, the replay, and the menu. It needs only Docker and no API key.
>
> **This section is only for generating new tasks or changing Tessera's code.** The one command runs in a throwaway container: every launch reinstalls everything and reruns all the checks (about 15 minutes before you reach the menu), and the install it builds only works inside that container, so you can't use it from your own terminal afterwards. For repeated generating or coding, set Tessera up once on your own machine:

**You need:** Python `3.12+` (needed by Harbor `0.25.0`; Tessera itself also runs on `3.11`), [`uv`](https://docs.astral.sh/uv/), `git`, Docker, Harbor `0.25.0`, and your own API key.

**1. Install Harbor `0.25.0`** (once). `uv sync` below does not install it.

```bash
# Linux / WSL2 terminal
uv tool install --python 3.12 "harbor==0.25.0"
```

```powershell
# Windows (PowerShell): Harbor goes inside WSL2, where Tessera finds it by itself.
# This installs uv inside WSL2 first, then Harbor.
wsl -e bash -lc 'curl -LsSf https://astral.sh/uv/install.sh | sh && ~/.local/bin/uv tool install --python 3.12 "harbor==0.25.0"'
```

**2. Set up Tessera** (once): get the code and the target repo at the pinned commit, build the Docker image the tasks run in, install, and check the setup.

**Linux / WSL2 terminal** (each step runs only if the one before it worked):

```bash
cd ~ && git clone https://github.com/AthulRm18/Tessera.git && cd Tessera \
  && git clone https://github.com/pallets/click.git target_repo \
  && git -C target_repo checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
  && docker build -t tessera-click-hardened:cf19179 samples/task_001_types_parameter_va/environment \
  && uv sync --frozen --extra dev \
  && uv run tessera doctor
```

**Windows (PowerShell)** (works in the built-in Windows PowerShell and in PowerShell 7). Docker Desktop must be running. Paste the lines one at a time, and stop if a line shows an error:

```powershell
cd ~
git clone -c core.longpaths=true https://github.com/AthulRm18/Tessera.git
cd Tessera
git clone https://github.com/pallets/click.git target_repo
git -C target_repo checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
docker build -t tessera-click-hardened:cf19179 samples/task_001_types_parameter_va/environment
uv sync --frozen --extra dev
uv run tessera doctor
```

If `git clone` says `Tessera` "already exists": if setup finished before, just `cd ~/Tessera`. If it stopped partway (for example Docker was not running), delete the folder (`rm -rf ~/Tessera` on Linux / WSL2, `Remove-Item -Recurse -Force ~\Tessera` in PowerShell) and run the setup again.

**3. Add your API key and generate.** Copy `.env.example` to `.env` (`cp .env.example .env`, or `Copy-Item .env.example .env` in PowerShell), add your key, then:

```bash
uv run tessera doctor --live              # also checks the API key works
uv run tessera run -n 5 -o jobs/my_batch_1
```

Or run `uv run tessera` and pick `/generate` from the menu.

<details>
<summary><b>Good to know</b></summary>

- **Internet:** only needed to build the Docker image (it downloads Click). All tests then run with the network turned off (`--network none`). `task.toml` keeps Harbor's default network setting because Harbor 0.25's local Docker driver refuses `no-network` ([D-017](docs/DECISIONS.md)).
- **Harbor location:** Tessera finds `harbor` on your `PATH`. On Windows it also finds Harbor installed inside WSL2 by itself, so leave `TESSERA_HARBOR_CMD` unset. Set it only if Harbor is somewhere else, with the full path (for example `TESSERA_HARBOR_CMD="wsl ~/.local/bin/harbor"`); plain `wsl harbor` fails because WSL does not look in `~/.local/bin`.
- **Windows:** clone into a short folder path, or use `git clone -c core.longpaths=true ...`, because some evidence file paths are long.
- **Menu:** `uv run tessera` opens the menu only in a real terminal. In a script, a pipe or CI it prints the command list instead, so it never waits for input.
- **Replay:** replays the first task of the earlier Batch 2 run from [`evidence/demo_cache_task001/`](evidence/demo_cache_task001/). It is a single-task demo, not a full 5-task replay.

</details>

### All commands

Run every command from inside the `Tessera` folder and start it with `uv run`: Tessera is installed in the project's `.venv`, not on your system, so typing just `tessera` gives "command not found".

| Command | What it does |
|---|---|
| `uv run tessera` | Opens the interactive menu (in a real terminal; prints this list otherwise) |
| `uv run tessera ui` | Opens the interactive menu by name |
| `uv run tessera doctor` | Checks Docker, Harbor, git, Python and disk space (`--live` also checks API keys) |
| `uv run pytest tests/ -v` | Runs our own test suite |
| `uv run tessera verify samples/` | Re-runs the Harbor checks on all 5 tasks (expect `nop = 0.0`, `oracle = 1.0`); also takes a single task folder |
| `uv run tessera report` | Prints the results tables from saved evidence |
| `uv run tessera run -n 1 --replay -o jobs/replay_1` | Replays a past run offline from saved AI answers (no API key, no cost) |
| `uv run tessera profile` | Runs Click's own tests and maps the code |
| `uv run tessera run -n N -o DIR` | Generates, checks and packages `N` new tasks into `DIR` (needs an API key, see step 3) |

Tessera never overwrites tasks from an earlier run, so give each `tessera run` a new `-o` folder (`jobs/my_batch_2`, `jobs/replay_2`, ...). The menu does this for you.

---

## <img src="assets/icons/code-server-cog.svg" width="24" height="24" alt=""> AI models used

| Role | Model |
|---|---|
| Plans tasks, writes instructions, solutions and tests, fixes failures | `gpt-6.1-terra` |
| Checks whether a failed blind solve was the task's fault | `gpt-6.1-terra` |
| Blind solver (sees only `instruction.md`) | `gpt-6.1-sol` |

Model names come from environment variables, never from code. Every AI call is cached and its cost is logged. Full list, including tools used during development: [docs/MODELS.md](docs/MODELS.md).

---

## <img src="assets/icons/documents-library.svg" width="24" height="24" alt=""> Documentation

| Document | What's in it |
|---|---|
| [TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md) | Full technical write-up: design, checks, variety strategy and results |
| [VALIDATION.md](docs/VALIDATION.md) | Numbers for every batch, rejected tasks, and how to reproduce them |
| [MODELS.md](docs/MODELS.md) | Every AI model and tool we used |
| [LIMITATIONS.md](docs/LIMITATIONS.md) | What doesn't work perfectly yet, stated honestly |
| [DECISIONS.md](docs/DECISIONS.md) | Why we made each design choice (`D-001`–`D-031`) |
| [TASK_SCHEMA.md](docs/TASK_SCHEMA.md) | The task folder format and grading rules |
| [DEMO.md](docs/DEMO.md) | 5-minute walkthrough script (figures from Batch 2) |
| [MANUAL_STEPS.md](MANUAL_STEPS.md) | Log of every manual step. None were made to the submitted tasks |

---

## <img src="assets/icons/other-puzzle.svg" width="24" height="24" alt=""> Open-source we reused

| Component | Version | License | Used for |
|---|---|---|---|
| Harbor Framework | `0.25.0` | Apache-2.0 | Task format and official `nop` / `oracle` checks |
| pallets/click | `8.5.1` (`cf19179e8e2f`) | BSD-3-Clause | The target codebase |
| flit_core | `3.12.0` | BSD-3-Clause | Building Click inside task containers |
| Typer | `>=0.9.0` | MIT | Command-line interface |
| Pydantic | `>=2.0.0` | MIT | Typed config and reports |
| Rich | `>=13.0.0` | MIT | Terminal output and the `tessera ui` menu |
| PyYAML | `>=6.0` | MIT | Reading config files |
| pytest | `>=7.0.0` | MIT | Our tests and task grading |
| openai | `>=3.0.0` | Apache-2.0 | OpenAI model client |
| google-genai | `>=1.0.0` | Apache-2.0 | Google Gemini model client |
| brainless component registry | design reference | MIT | Layout ideas for `tessera ui` (no code copied, [D-027](docs/DECISIONS.md)) |
| Figtree font | Bold 700 | SIL OFL 1.1 | Logo wordmark (converted to shapes, no font file shipped) |
| [Rune Icons](https://www.runeicons.com) | npm `runeicons` `0.1.0` | Apache-2.0 | README section icons in [`assets/icons/`](assets/icons/) (outline style, recoloured; [license](assets/icons/LICENSE)) |

---

<a id="team"></a>

## <img src="assets/icons/identity-users.svg" width="24" height="24" alt=""> Team

**Infinite Loops**

| Member | What they built |
|---|---|
| **Athul R Mohan** | Core pipeline, AI call cache and cost ledger, the `tessera` CLI, validation checks (`G1`–`G7`, `N1`), Batch 1 and 2 runs, Windows support, README and logo |
| **Atharv Remeshan** | Container security hardening, the check that blocks tests using hidden helpers, the variety quota, the one-command clean-container check, and the Batch 3 run that produced the submitted tasks |
| **Gourinath Sunil** | Validation review, testing support, and presentation and demo preparation |
