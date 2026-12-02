"""Model output must never reach a host shell or write outside the worktree."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from factory.cli import app
from factory.gates import GateContext, run_g1
from factory.repo import (
    Mount,
    docker_run,
    docker_run_argv,
    is_safe_relpath,
    run_argv as real_run_argv,
    safe_test_filename,
    synthesize_patch_from_response,
)


def _git_repo(root: Path) -> tuple[Path, str]:
    repo = root / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    for cmd in (
        ["git", "init", "-q"],
        ["git", "add", "."],
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"],
    ):
        subprocess.run(cmd, cwd=repo, check=True)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True)
    return repo, base.stdout.strip()


def _g1_ctx(repo: Path, base: str, patch: Path) -> GateContext:
    return GateContext(
        repo_path=repo,
        base_commit=base,
        patch_path=patch,
        feature_test_paths=[],
        regression_test_paths=[],
        test_cmd="true",
        result_format="pytest",
        timeout_s=30,
    )


def _new_file_patch(path: str, body: str = "y = 2") -> str:
    return (
        f"diff --git a/{path} b/{path}\nnew file mode 100644\n--- /dev/null\n+++ b/{path}\n"
        f"@@ -0,0 +1 @@\n+{body}\n"
    )


@pytest.mark.parametrize("rel", ["src/click/types.py", "src/a.py", "tests/test_x.py"])
def test_is_safe_relpath_accepts_plain_paths(rel: str) -> None:
    assert is_safe_relpath(rel)


@pytest.mark.parametrize(
    "rel",
    ["src/../../etc/passwd", "../x.py", "/etc/passwd", "src/$(id).py", 'src/a".py', "src/a b.py", "src/a;rm.py", ".../a.py"],
)
def test_is_safe_relpath_rejects_traversal_and_shell_characters(rel: str) -> None:
    assert not is_safe_relpath(rel)


def test_safe_test_filename_normalises_good_names_and_falls_back_on_bad_ones() -> None:
    assert safe_test_filename("test_choice_aliases.py", "test_fallback.py") == "test_choice_aliases.py"
    assert safe_test_filename("choice_aliases", "test_fallback.py") == "test_choice_aliases.py"
    assert safe_test_filename("tests/sub/test_x.py", "test_fallback.py") == "test_x.py"
    assert safe_test_filename("test_$(touch pwned).py", "test_fallback.py") == "test_fallback.py"
    assert safe_test_filename('test_a".py', "test_fallback.py") == "test_fallback.py"


def test_g1_accepts_patch_with_plain_file_name(tmp_path: Path) -> None:
    repo, base = _git_repo(tmp_path)
    patch = tmp_path / "good.patch"
    patch.write_text(_new_file_patch("src/b.py"), encoding="utf-8", newline="\n")
    assert run_g1(_g1_ctx(repo, base, patch)).passed


def test_g1_rejects_shell_metacharacters_in_patch_file_name_without_running_them(tmp_path: Path, monkeypatch) -> None:
    repo, base = _git_repo(tmp_path)
    patch = tmp_path / "evil.patch"
    patch.write_text(_new_file_patch("src/$(touch PWNED).py"), encoding="utf-8", newline="\n")
    executed: list[list[str]] = []

    def _recording_run_argv(argv: list[str], **kwargs):
        executed.append(argv)
        return real_run_argv(argv, **kwargs)

    monkeypatch.setattr("factory.gates.run_argv", _recording_run_argv)

    result = run_g1(_g1_ctx(repo, base, patch))

    assert not result.passed
    assert "Unsafe file path" in str(result.evidence)
    assert not any("py_compile" in argv for argv in executed), "unsafe file was handed to a command"


def test_edit_synthesis_accepts_edit_inside_src(tmp_path: Path) -> None:
    repo, base = _git_repo(tmp_path)
    response = "FILE: src/a.py\n<<<<<<< SEARCH\nx = 1\n=======\nx = 2\n>>>>>>> REPLACE\n"
    ok, patch, err = synthesize_patch_from_response(repo, base, response)
    assert ok, err
    assert "+x = 2" in patch


def test_edit_synthesis_rejects_path_traversal_and_leaves_outside_file_untouched(tmp_path: Path) -> None:
    repo, base = _git_repo(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_text("SAFE\n", encoding="utf-8")
    response = (
        "FILE: src/../../../../../../../../victim.txt\n"
        "<<<<<<< SEARCH\nSAFE\n=======\nOVERWRITTEN\n>>>>>>> REPLACE\n"
    )

    ok, _, err = synthesize_patch_from_response(repo, base, response)

    assert not ok
    assert "outside src/" in err
    assert victim.read_text(encoding="utf-8") == "SAFE\n"


def test_docker_run_argv_sandboxes_container_and_mounts_inputs_read_only(tmp_path: Path) -> None:
    argv = docker_run_argv(
        "img:tag",
        ["pytest", "-q"],
        mounts=[Mount(tmp_path / "wt", "/app", read_only=False), Mount(tmp_path / "tests", "/tests")],
        env={"A": "1"},
        name="tessera-test",
    )
    joined = " ".join(argv)
    for flag in ("--network none", "--pids-limit", "--memory", "--cap-drop ALL", "no-new-privileges", "--name tessera-test"):
        assert flag in joined
    mounts = [argv[i + 1] for i, a in enumerate(argv) if a == "-v"]
    assert mounts[0].endswith(":/app")
    assert mounts[1].endswith(":/tests:ro")
    assert argv[-3:] == ["img:tag", "pytest", "-q"]


def test_docker_run_removes_container_when_it_times_out(monkeypatch) -> None:
    calls: list[list[str]] = []

    def _fake_run(argv, **kwargs):
        calls.append(argv)
        if "run" in argv:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    with pytest.raises(subprocess.TimeoutExpired):
        docker_run("img:tag", ["sleep", "999"], mounts=[], env={}, timeout_s=1)

    name = calls[0][calls[0].index("--name") + 1]
    assert calls[1][-3:] == ["rm", "-f", name]


def test_run_refuses_native_execution_without_opt_in(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("repo:\n  path: .\n  base_ref: HEAD\n  docker_image: ''\n", encoding="utf-8")

    res = CliRunner().invoke(app, ["run", "-n", "1", "--config", str(cfg_file)])

    assert res.exit_code == 1
    assert "--unsafe-native" in res.output


_PRINT_ENV = "import json, os; print(json.dumps(dict(os.environ)))"


def test_subprocess_keeps_ordinary_and_explicit_variables(tmp_path: Path, monkeypatch) -> None:
    import json
    import sys

    monkeypatch.setenv("TESSERA_PLAIN_SETTING", "kept")
    rc, out, _ = real_run_argv([sys.executable, "-c", _PRINT_ENV], cwd=tmp_path, env={"PYTHONPATH": "x"})
    seen = json.loads(out)
    assert rc == 0
    assert seen["TESSERA_PLAIN_SETTING"] == "kept"
    assert seen["PYTHONPATH"] == "x"


def test_subprocess_cannot_read_api_keys_or_tokens(tmp_path: Path, monkeypatch) -> None:
    import json
    import sys

    from factory.repo import run_cmd

    for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GH_TOKEN", "AWS_SECRET_ACCESS_KEY", "DB_PASSWORD"):
        monkeypatch.setenv(name, "leak-me")
    _, out_argv, _ = real_run_argv([sys.executable, "-c", _PRINT_ENV], cwd=tmp_path)
    _, out_cmd, _ = run_cmd(f'"{sys.executable}" -c "{_PRINT_ENV.replace(chr(34), chr(39))}"', cwd=tmp_path)
    for out in (out_argv, out_cmd):
        assert "leak-me" not in out
        assert json.loads(out)  # the subprocess still ran and printed its environment
