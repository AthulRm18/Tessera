"""Model-written text must not break task.toml, the terminal output, or paths with spaces."""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

import pytest
from rich.console import Console
from rich.errors import MarkupError
from rich.markup import escape

from factory.packager import generate_task_toml, toml_str
from factory.repo import create_worktree, remove_worktree

HOSTILE = 'ends with a backslash \\ then \\" quote\n[environment]\nnetwork_mode = "bridge"\t\x00\x1b[31m'


def test_toml_accepts_plain_text_unchanged() -> None:
    content = generate_task_toml("task_001_x", "Add aliases to Choice", base_commit="abc")
    data = tomllib.loads(content)
    assert data["task"]["description"] == "Add aliases to Choice"
    assert data["metadata"]["base_commit"] == "abc"


def test_toml_rejects_injection_and_stays_parseable() -> None:
    content = generate_task_toml("task_001_x", "t", description=HOSTILE, difficulty_label=HOSTILE)
    data = tomllib.loads(content)
    assert data["environment"]["network_mode"] == "public"
    assert "bridge" in data["task"]["description"]
    assert "\\" in data["task"]["description"]
    assert not any(ord(ch) < 0x20 for ch in data["task"]["description"])


def test_toml_str_escapes_backslash_before_quote() -> None:
    assert toml_str('a\\"b') == 'a\\\\\\"b'


@pytest.mark.parametrize("text", ["closing [/bold] tag", "[link=file:///etc/passwd]x[/link]", "Choice [a|b]"])
def test_escaped_model_text_prints_verbatim(text: str) -> None:
    console = Console(record=True, width=200)
    console.print(f"  [red]REJECTED:[/red] {escape(text)}")
    assert text in console.export_text()


def test_unescaped_closing_tag_would_crash() -> None:
    with pytest.raises(MarkupError):
        Console(record=True).print("  [red]REJECTED:[/red] closing [/bold] tag")


def test_worktree_under_path_with_space(fixture_git_repo: Path, tmp_path: Path) -> None:
    parent = tmp_path / "dir with space"
    parent.mkdir()
    wt = create_worktree(fixture_git_repo, "HEAD", "wt", parent_dir=parent)
    try:
        assert (wt / "cart.py").is_file()
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True, check=True)
        assert len(head.stdout.strip()) == 40
    finally:
        remove_worktree(fixture_git_repo, wt)
    assert not wt.exists()
