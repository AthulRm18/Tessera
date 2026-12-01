"""Harbor format packager (v0.25.x compliant).

Emits clean Harbor task directories containing ONLY organizer-specified components
and Harbor runner scripts:
  packages/<task_id>/
  ├── instruction.md         # ONLY file exposed to the evaluated AI
  ├── task.toml              # Harbor task configuration (schema_version = "1.4")
  ├── environment/           # Hardened Dockerfile: shallow commit fetch, pinned deps
  │   └── Dockerfile
  ├── solution/              # Reference solution
  │   ├── solve.sh           # Executable script applying reference.patch cleanly
  │   └── reference.patch    # Unified diff patch
  └── tests/                 # Verifier scripts and SWE-bench JSON test splits
      ├── test.sh            # Verifier script outputting reward to /logs/verifier/reward.txt
      ├── grade.py           # Exact reward calculator (fail_to_pass + pass_to_pass)
      ├── fail_to_pass.json  # Feature test node IDs (must FAIL on base, PASS on oracle)
      ├── pass_to_pass.json  # Regression test node IDs (must PASS on base & oracle)
      └── feature/           # Feature test files

Internal Tessera evidence is written outside the package to evidence/<task_id>/:
  evidence/<task_id>/
  ├── task_metadata.json
  └── validation_report.json
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from rich.console import Console

from factory.schemas import TaskMetadata, ValidationReport

console = Console()

HARBOR_SCHEMA_VERSION = "1.4"


DEFAULT_CLICK_DOCKERFILE = """FROM python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    build-essential \\
    less \\
    && rm -rf /var/lib/apt/lists/*

# Shallow fetch ONLY the pinned commit and remove remote so later upstream history is unavailable
RUN git init && \\
    git remote add origin {repository} && \\
    git fetch --depth 1 origin {base_commit} && \\
    git checkout FETCH_HEAD && \\
    git remote remove origin

# Exact pip versions pinned from Click uv.lock at cf19179 (+ flit_core build backend)
RUN pip install --no-cache-dir \\
    flit_core==3.12.0 \\
    iniconfig==2.3.0 \\
    packaging==26.0 \\
    pluggy==1.6.0 \\
    pygments==2.20.0 \\
    pytest==9.0.2 && \\
    pip install --no-cache-dir --no-build-isolation --no-deps -e .
"""


_TOML_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def toml_str(value: str) -> str:
    """Return `value` as a one-line TOML basic-string body: backslashes and quotes escaped, control chars as spaces."""
    flat = _TOML_CONTROL_RE.sub(" ", value).strip()
    return flat.replace("\\", "\\\\").replace('"', '\\"')


def generate_task_toml(
    task_id: str,
    title: str,
    description: str = "",
    docker_image: str = "",
    timeout_sec: float = 300.0,
    repository: str = "https://github.com/pallets/click",
    base_commit: str = "",
    license_name: str = "BSD-3-Clause",
    difficulty_label: str = "",
) -> str:
    """Generate task.toml content matching Harbor 0.25.x schema_version 1.4."""
    desc = toml_str(description or title)
    label = toml_str(difficulty_label)
    task_name = toml_str(task_id if "/" in task_id else f"tessera/{task_id}")
    repository, base_commit, docker_image = toml_str(repository), toml_str(base_commit), toml_str(docker_image)
    lines = [
        f'schema_version = "{HARBOR_SCHEMA_VERSION}"',
        "",
        "[task]",
        f'name = "{task_name}"',
        f'description = "{desc}"',
        "authors = [",
        '  { name = "Tessera Factory" }',
        "]",
        "",
        "[metadata]",
        'category = "software-engineering"',
        f'difficulty_explanation = "{desc}"',
        'tags = ["python", "cli", "pallets/click", "feature"]',
        f'repository = "{repository}"',
        f'base_commit = "{base_commit}"',
        f'license = "{license_name}"',
    ]
    if label:
        lines.append(f'difficulty_label = "{label}"')
    lines.extend([
        "",
        "[verifier]",
        f"timeout_sec = {timeout_sec}",
        'environment_mode = "shared"',
        "",
        "[agent]",
        f"timeout_sec = {timeout_sec}",
        "",
        "[environment]",
        'network_mode = "public"',
        "build_timeout_sec = 600.0",
    ])
    if docker_image:
        lines.append(f'docker_image = "{docker_image}"')

    content = "\n".join(lines) + "\n"
    tomllib.loads(content)  # model-written text must never produce an unparseable task.toml
    return content


def update_task_toml_difficulty_label(pkg_dir: str | Path, difficulty_label: str) -> None:
    """Insert or update difficulty_label in an existing task.toml [metadata] table."""
    toml_path = Path(pkg_dir) / "task.toml"
    if not toml_path.exists() or not difficulty_label.strip():
        return
    clean = toml_str(difficulty_label)
    lines = toml_path.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    updated = False
    in_metadata = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_metadata and not updated:
                out.append(f'difficulty_label = "{clean}"')
                updated = True
            in_metadata = stripped == "[metadata]"
            out.append(line)
            continue
        if in_metadata and stripped.startswith("difficulty_label"):
            out.append(f'difficulty_label = "{clean}"')
            updated = True
            continue
        out.append(line)
    if in_metadata and not updated:
        out.append(f'difficulty_label = "{clean}"')
    toml_path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def generate_grade_py() -> str:
    """Generate tests/grade.py evaluating feature and regression tests per Harbor reward contract."""
    return '''#!/usr/bin/env python3
"""Exact verifier grading script for Harbor 0.25.x.

Grading rules (Official Hackathon PDF):
- If ANY regression test in pass_to_pass.json fails or errors -> reward = 0.0
- Else if ALL feature tests in fail_to_pass.json pass -> reward = 1.0
- Else -> reward = passed_feature / total_feature (share of passing feature tests)
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


class OutcomeCollector:
    """Collect exact per-nodeid outcomes during pytest execution."""

    def __init__(self, prefix_to_prepend: str = "") -> None:
        self.outcomes: dict[str, str] = {}
        self.prefix_to_prepend = prefix_to_prepend

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call" or (report.when == "setup" and report.failed):
            nid = report.nodeid
            if nid.startswith("/tests/"):
                nid = "tests/" + nid[len("/tests/"):]
            elif self.prefix_to_prepend and not nid.startswith(self.prefix_to_prepend):
                nid = self.prefix_to_prepend + nid
            self.outcomes[nid] = report.outcome


def main() -> int:
    import os

    tests_dir = Path("/tests")
    verifier_dir = Path("/logs/verifier")
    verifier_dir.mkdir(parents=True, exist_ok=True)

    f2p_file = tests_dir / "fail_to_pass.json"
    p2p_file = tests_dir / "pass_to_pass.json"
    fail_to_pass: list[str] = json.loads(f2p_file.read_text(encoding="utf-8")) if f2p_file.exists() else []
    pass_to_pass: list[str] = json.loads(p2p_file.read_text(encoding="utf-8")) if p2p_file.exists() else []

    # 1. Run feature tests with --rootdir=/tests so node IDs preserve feature/<file>::<test>
    feature_dir = tests_dir / "feature"
    f2p_collector = OutcomeCollector(prefix_to_prepend="tests/")
    feature_targets = sorted(str(p) for p in feature_dir.glob("test_*.py"))
    if feature_targets:
        os.chdir("/tests")
        try:
            pytest.main(
                [*feature_targets, "-v", "--tb=short", "--no-header", "--rootdir=/tests", "--import-mode=importlib"],
                plugins=[f2p_collector],
            )
        finally:
            os.chdir("/app")

    # 2. Run upstream regression suite from /app
    p2p_collector = OutcomeCollector()
    if pass_to_pass:
        os.chdir("/app")
        pytest.main(["-q", "--tb=short", "--no-header"], plugins=[p2p_collector])

    # Evaluate regression gate
    reg_failures = [
        nid for nid in pass_to_pass
        if p2p_collector.outcomes.get(nid) != "passed"
    ]

    # Evaluate feature gate
    if fail_to_pass:
        f2p_passed = [
            nid for nid in fail_to_pass
            if f2p_collector.outcomes.get(nid) == "passed"
        ]
        f2p_total = len(fail_to_pass)
    else:
        f2p_passed = [nid for nid, out in f2p_collector.outcomes.items() if out == "passed"]
        f2p_total = len(f2p_collector.outcomes)

    if reg_failures:
        reward = 0.0
    elif f2p_total > 0 and len(f2p_passed) == f2p_total:
        reward = 1.0
    elif f2p_total > 0:
        reward = round(len(f2p_passed) / f2p_total, 4)
    else:
        reward = 0.0

    (verifier_dir / "reward.txt").write_text(f"{reward}\\n", encoding="utf-8")
    summary = {
        "reward": reward,
        "fail_to_pass_passed": len(f2p_passed),
        "fail_to_pass_total": f2p_total,
        "pass_to_pass_total": len(pass_to_pass),
        "regression_failures_count": len(reg_failures),
        "regression_failures_sample": reg_failures[:10],
        "feature_outcomes": f2p_collector.outcomes,
    }
    (verifier_dir / "grading_summary.json").write_text(json.dumps(summary, indent=2) + "\\n", encoding="utf-8")
    print(f"VERIFIER GRADING: reward={reward} (feature={len(f2p_passed)}/{f2p_total}, regressions_failed={len(reg_failures)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def generate_test_sh(test_cmd: str, use_grade_py: bool = False) -> str:
    """Generate tests/test.sh verifier script following the Harbor reward contract."""
    if use_grade_py:
        return """#!/bin/bash
# Verifier script generated by Tessera for Harbor 0.25.x
set -o pipefail
mkdir -p /logs/verifier

export PYTHONPATH=/app:${PYTHONPATH:-}
python /tests/grade.py
EXIT_CODE=$?
if [ $EXIT_CODE -ne 0 ] && [ ! -f /logs/verifier/reward.txt ]; then
    echo "0.0" > /logs/verifier/reward.txt
fi
exit $EXIT_CODE
"""

    return f"""#!/bin/bash
# Verifier script generated by Tessera for Harbor
# Evaluates task completion and outputs reward (1 for pass, 0 for fail)

set -o pipefail
mkdir -p /logs/verifier

echo "Running verifier test suite..."
{test_cmd}
EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "1" > /logs/verifier/reward.txt
    echo "VERIFIER: PASS (reward 1)"
else
    echo "0" > /logs/verifier/reward.txt
    echo "VERIFIER: FAIL (reward 0, exit code $EXIT_CODE)"
fi

exit $EXIT_CODE
"""


def generate_solve_sh(patch_filename: str = "reference.patch") -> str:
    """Generate solution/solve.sh oracle reference script."""
    return f"""#!/bin/bash
# Oracle reference solution generated by Tessera for Harbor
set -e

SCRIPT_DIR="$(cd "$(dirname "${{BASH_SOURCE[0]}}")" && pwd)"
PATCH_FILE="$SCRIPT_DIR/{patch_filename}"

if [ -f "$PATCH_FILE" ]; then
    echo "Applying reference patch..."
    if git apply "$PATCH_FILE" 2>/dev/null; then
        echo "Reference patch applied successfully with git apply."
    elif patch -p1 < "$PATCH_FILE"; then
        echo "Reference patch applied successfully with patch."
    else
        echo "Error: Failed to apply reference patch." >&2
        exit 1
    fi
else
    echo "Error: Patch file $PATCH_FILE not found." >&2
    exit 1
fi
"""


def _read_owners(root_dir: Path) -> dict[str, str]:
    owners_path = root_dir / ".tessera_run_owners.json"
    if not owners_path.exists():
        return {}
    try:
        data = json.loads(owners_path.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_owner(root_dir: Path, task_id: str, run_id: str) -> None:
    if not run_id:
        return
    root_dir.mkdir(parents=True, exist_ok=True)
    owners = _read_owners(root_dir)
    owners[task_id] = run_id
    (root_dir / ".tessera_run_owners.json").write_text(
        json.dumps(owners, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def _existing_package_owner(pkg_dir: Path, evidence_dir: str | Path = "evidence") -> str:
    owners = _read_owners(pkg_dir.parent)
    owner = owners.get(pkg_dir.name, "")
    if owner:
        return owner
    vr_path = Path(evidence_dir) / pkg_dir.name / "validation_report.json"
    if vr_path.exists():
        try:
            vr_data = json.loads(vr_path.read_text(encoding="utf-8"))
            rid = str((vr_data.get("run") or {}).get("run_id") or "")
            if rid:
                return rid
        except Exception:
            pass
    return ""


def guard_package_write(
    output_dir: str | Path,
    task_id: str,
    run_id: str,
    evidence_dir: str | Path = "evidence",
) -> None:
    """Refuse to overwrite an existing package belonging to a different run_id."""
    if not run_id:
        return
    pkg_dir = Path(output_dir) / task_id
    if not pkg_dir.exists():
        return
    owner = _existing_package_owner(pkg_dir, evidence_dir=evidence_dir)
    if owner and owner != run_id:
        raise RuntimeError(
            f"Refusing to overwrite package '{task_id}' in {output_dir}: "
            f"owned by run '{owner}', current run is '{run_id}'."
        )


def guard_package_deletion(
    pkg_dir: str | Path,
    run_id: str,
    evidence_dir: str | Path = "evidence",
) -> None:
    """Refuse to delete an existing package belonging to a different run_id."""
    target = Path(pkg_dir)
    if not run_id or not target.exists():
        return
    owner = _existing_package_owner(target, evidence_dir=evidence_dir)
    if owner and owner != run_id:
        raise RuntimeError(
            f"Refusing to delete package '{target.name}' at {target}: "
            f"owned by run '{owner}', current run is '{run_id}'."
        )


def package_task(
    task_id: str,
    output_dir: str | Path,
    requirements_md: str,
    patch_path: str | Path,
    feature_test_paths: list[str | Path],
    metadata: TaskMetadata,
    validation_report: ValidationReport,
    test_cmd: str,
    docker_image: str = "",
    timeout_sec: float = 300.0,
    dockerfile_content: str | None = None,
    repository_url: str = "https://github.com/pallets/click",
    license_name: str = "BSD-3-Clause",
    fail_to_pass: list[str] | None = None,
    pass_to_pass: list[str] | None = None,
    evidence_dir: str | Path = "evidence",
    run_id: str = "",
) -> Path:
    """Package an accepted task into a standard Harbor 0.25.x task directory.

    Returns the path to the packaged directory.
    """
    effective_run_id = run_id or str((validation_report.run or {}).get("run_id") or "")
    guard_package_write(output_dir, task_id, effective_run_id, evidence_dir=evidence_dir)
    pkg_dir = Path(output_dir) / task_id
    pkg_dir.mkdir(parents=True, exist_ok=True)
    _write_owner(Path(output_dir), task_id, effective_run_id)

    # 1. instruction.md (ONLY file exposed to evaluated agent) - LF normalized
    with open(pkg_dir / "instruction.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(requirements_md.replace("\r\n", "\n"))

    # 2. task.toml (Harbor configuration) - LF normalized
    toml_content = generate_task_toml(
        task_id=task_id,
        title=metadata.title,
        description=metadata.behaviour_signature or metadata.title,
        docker_image=docker_image,
        timeout_sec=timeout_sec,
        repository=repository_url,
        base_commit=metadata.base_commit,
        license_name=license_name,
        difficulty_label=metadata.difficulty_label,
    )
    with open(pkg_dir / "task.toml", "w", encoding="utf-8", newline="\n") as f:
        f.write(toml_content.replace("\r\n", "\n"))

    # 3. environment/Dockerfile (always emit when provided or base_commit available)
    df_text = dockerfile_content
    if not df_text and metadata.base_commit:
        df_text = DEFAULT_CLICK_DOCKERFILE.format(
            repository=repository_url,
            base_commit=metadata.base_commit,
        )
    if df_text:
        env_dir = pkg_dir / "environment"
        env_dir.mkdir(exist_ok=True)
        with open(env_dir / "Dockerfile", "w", encoding="utf-8", newline="\n") as f:
            f.write(df_text.replace("\r\n", "\n"))

    # 4. solution/ - LF normalized
    sol_dir = pkg_dir / "solution"
    sol_dir.mkdir(exist_ok=True)
    with open(sol_dir / "solve.sh", "w", encoding="utf-8", newline="\n") as f:
        f.write(generate_solve_sh("reference.patch").replace("\r\n", "\n"))
    patch_text = Path(patch_path).read_text(encoding="utf-8", errors="replace")
    with open(sol_dir / "reference.patch", "w", encoding="utf-8", newline="\n") as f:
        f.write(patch_text.replace("\r\n", "\n"))

    # 5. tests/ - LF normalized
    tests_dir = pkg_dir / "tests"
    tests_dir.mkdir(exist_ok=True)

    use_grade = fail_to_pass is not None or pass_to_pass is not None
    with open(tests_dir / "test.sh", "w", encoding="utf-8", newline="\n") as f:
        f.write(generate_test_sh(test_cmd, use_grade_py=use_grade).replace("\r\n", "\n"))

    if use_grade:
        with open(tests_dir / "grade.py", "w", encoding="utf-8", newline="\n") as f:
            f.write(generate_grade_py().replace("\r\n", "\n"))
        with open(tests_dir / "fail_to_pass.json", "w", encoding="utf-8", newline="\n") as f:
            json.dump(fail_to_pass or [], f, indent=2)
            f.write("\n")
        with open(tests_dir / "pass_to_pass.json", "w", encoding="utf-8", newline="\n") as f:
            json.dump(pass_to_pass or [], f, indent=2)
            f.write("\n")

    feature_dir = tests_dir / "feature"
    feature_dir.mkdir(exist_ok=True)
    for p in feature_test_paths:
        src = Path(p)
        if src.is_file():
            content = src.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            with open(feature_dir / src.name, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        elif src.is_dir():
            for item in list(src.glob("*.py")) + list(src.glob("*.js")):
                content = item.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
                with open(feature_dir / item.name, "w", encoding="utf-8", newline="\n") as f:
                    f.write(content)

    # 6. evidence/<task_id>/ (written outside package to keep Harbor directory clean)
    ev_dir = Path(evidence_dir) / task_id
    ev_dir.mkdir(parents=True, exist_ok=True)
    with open(ev_dir / "task_metadata.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(metadata.model_dump(), f, indent=2)
        f.write("\n")
    with open(ev_dir / "validation_report.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(validation_report.model_dump(), f, indent=2)
        f.write("\n")

    console.print(f"  [green]✓ Packaged Harbor task:[/green] [cyan]{pkg_dir}[/cyan] (evidence: [dim]{ev_dir}[/dim])")
    return pkg_dir


def update_manifest(packages_dir: str | Path, manifest_path: str | Path | None = None) -> Path:
    """Create or update manifest.json listing all packaged tasks."""
    p_dir = Path(packages_dir)
    m_path = Path(manifest_path) if manifest_path else p_dir / "manifest.json"

    package_ids = []
    if p_dir.exists():
        for d in sorted(p_dir.iterdir()):
            if d.is_dir() and (d / "task.toml").exists():
                package_ids.append(d.name)

    manifest_data = {
        "packages": package_ids,
        "count": len(package_ids),
        "harbor_schema_version": HARBOR_SCHEMA_VERSION,
    }
    with open(m_path, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2)

    return m_path
