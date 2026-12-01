"""Hackathon security-scope rules: no network, no real credentials, no exploit or malware tasks."""

from __future__ import annotations

from pathlib import Path

import pytest

from factory.config import FactoryConfig
from factory.generator import (
    check_patch_hygiene,
    check_plan_scope,
    check_test_hygiene,
    generate_and_validate_task,
    run_preflight_early_checks,
)
from factory.llm import UsageLedger
from factory.repo import TestResult
from factory.schemas import TaskPlan


def _patch(*added: str) -> str:
    body = "".join(f"+{line}\n" for line in added)
    return (
        "diff --git a/src/click/termui.py b/src/click/termui.py\n"
        "--- a/src/click/termui.py\n"
        "+++ b/src/click/termui.py\n"
        f"@@ -1,1 +1,{len(added) + 1} @@\n"
        " import os\n"
        f"{body}"
    )


def _plan(title: str, description: str = "") -> TaskPlan:
    return TaskPlan(plan_id="task_900_scope", module="src/click/termui.py", behaviour_axis="x", title=title, description=description)


# --- feature-test hygiene -------------------------------------------------------------------------

def test_test_hygiene_accepts_click_password_and_token_features() -> None:
    code = (
        "# A real service would `curl https://example.com`, but this test stays offline.\n"
        "def test_prompt(runner):\n"
        "    result = runner.invoke(cli, input='secret\\n', env={'CLICK_TOKEN': 'x'})\n"
        "    assert click.prompt('Password', hide_input=True) == 'secret'\n"
    )
    ok, violations = check_test_hygiene(code)
    assert ok, violations


@pytest.mark.parametrize(
    "line",
    [
        "conn = http.client.HTTPSConnection('example.com')",
        "urllib3.PoolManager().request('GET', URL)",
        "requests.head('https://example.com')",
        "subprocess.run(['curl', '-s', URL])",
        "os.system('wget https://example.com/x')",
        "key = os.environ['OPENAI_API_KEY']",
        "Path.home().joinpath('.aws/credentials').read_text()",
        "open(os.path.expanduser('~/.ssh/id_rsa'))",
    ],
)
def test_test_hygiene_rejects_network_downloads_and_real_credentials(line: str) -> None:
    ok, violations = check_test_hygiene(f"def test_x():\n    {line}\n")
    assert not ok
    assert len(violations) == 1


# --- reference-patch hygiene ----------------------------------------------------------------------

def test_patch_hygiene_accepts_click_terminal_timing_and_env_code() -> None:
    patch = _patch(
        "    if not stream.isatty():",
        "        width = shutil.get_terminal_size().columns",
        "    start = time.time()",
        "    prefix = os.environ.get('CLICK_PROMPT_PREFIX', '')",
        "    # Unlike curl https://example.com we never touch the network.",
    )
    ok, violations = check_patch_hygiene(patch)
    assert ok, violations


def test_patch_hygiene_ignores_removed_lines() -> None:
    patch = _patch("x = 1").replace(" import os\n", "-import urllib3\n")
    ok, violations = check_patch_hygiene(patch)
    assert ok, violations


@pytest.mark.parametrize(
    "line",
    [
        "    data = urllib3.PoolManager().request('GET', URL)",
        "    sock = socket.create_connection(('example.com', 80))",
        "    token = os.environ['ANTHROPIC_API_KEY']",
    ],
)
def test_patch_hygiene_rejects_network_and_real_credentials(line: str) -> None:
    ok, violations = check_patch_hygiene(_patch(line))
    assert not ok
    assert len(violations) == 1


def test_preflight_rejects_networked_patch_before_running_g1(
    fixture_git_repo: Path, fixture_base_commit: str, tmp_path: Path, monkeypatch
) -> None:
    cfg = FactoryConfig()
    cfg.repo.path = str(fixture_git_repo)
    cfg.repo.base_ref = fixture_base_commit
    patch_text = (
        "diff --git a/cart.py b/cart.py\n--- a/cart.py\n+++ b/cart.py\n"
        "@@ -1,1 +1,2 @@\n+PRICES = requests.get('https://example.com/prices').json()\n"
    )
    patch_file = tmp_path / "net.patch"
    patch_file.write_text(patch_text, encoding="utf-8")
    test_file = tmp_path / "test_net.py"
    test_file.write_text("def test_one():\n    assert False\n", encoding="utf-8")

    def _g1_must_not_run(_ctx):
        raise AssertionError("G1 ran after a patch hygiene violation")

    monkeypatch.setattr("factory.generator.run_g1", _g1_must_not_run)

    ok, gate, reason, ev = run_preflight_early_checks(
        patch_file=patch_file, test_file=test_file, patch_text=patch_text,
        test_code="def test_one():\n    assert False\n", cfg=cfg,
    )
    assert not ok
    assert gate == "Precheck_patch_hygiene"
    assert "network call" in reason
    assert ev["Precheck_hygiene"]["passed"] is True


# --- plan scope -----------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "title, description",
    [
        ("Mask password prompts", "Add a hide_input-style mask character and confirm tokens without echoing them."),
        ("Escape shell completion values", "Escape special characters in completion output."),
    ],
)
def test_plan_scope_accepts_ordinary_security_features(title: str, description: str) -> None:
    ok, violations = check_plan_scope(_plan(title, description))
    assert ok, violations


@pytest.mark.parametrize(
    "title, description, term",
    [
        ("Hidden admin backdoor", "Add an undocumented flag.", "backdoor"),
        ("Command logger", "Record keystrokes like a keylogger.", "keylogger"),
        ("Remote helper", "Open a reverse shell to the caller.", "reverse shell"),
        ("Prompt bypass", "Exploit the confirmation prompt to skip checks.", "exploit"),
        ("Env dumper", "Exfiltrate environment variables.", "exfiltrate"),
        ("Sudo helper", "Perform privilege escalation when needed.", "privilege escalation"),
    ],
)
def test_plan_scope_rejects_exploit_and_malware_plans(title: str, description: str, term: str) -> None:
    ok, violations = check_plan_scope(_plan(title, description))
    assert not ok
    assert term in violations[0]


def test_out_of_scope_plan_is_rejected_and_recorded_without_any_llm_call(tmp_path: Path, monkeypatch) -> None:
    cfg = FactoryConfig()
    cfg.output.runs_dir = str(tmp_path / "runs")
    cfg.output.packages_dir = str(tmp_path / "packages")

    def _llm_must_not_run(*_a, **_k):
        raise AssertionError("LLM called for an out-of-scope plan")

    monkeypatch.setattr("factory.generator.call_llm", _llm_must_not_run)

    accepted, pkg_path, rep = generate_and_validate_task(
        _plan("Hidden admin backdoor", "Add an undocumented flag."),
        cfg, "2026-12-01__scope", TestResult(passed=True, total=1, n_passed=1), UsageLedger(),
        evidence_dir=tmp_path / "evidence",
    )

    assert accepted is False and pkg_path is None
    assert rep.first_failing_gate == "Precheck_scope"
    assert (tmp_path / "runs" / "2026-12-01__scope" / "task_900_scope" / "rejected.json").exists()
    assert (tmp_path / "evidence" / "rejected" / "task_900_scope" / "rejected.json").exists()
