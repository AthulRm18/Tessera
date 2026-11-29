"""Tests for robust git worktree cleanup (Section 3)."""

from __future__ import annotations

import os
import stat
from pathlib import Path

from factory.repo import create_worktree, list_worktrees, remove_worktree


def test_remove_worktree_cleans_readonly_files_and_prunes(
    fixture_git_repo: Path,
    fixture_base_commit: str,
    tmp_path: Path,
) -> None:
    """Worktrees containing read-only files must be completely deleted and pruned."""
    parent = tmp_path / "wt_parent"
    parent.mkdir()
    wt = create_worktree(fixture_git_repo, fixture_base_commit, "ro_wt", parent_dir=parent)
    assert wt.exists()

    ro_file = wt / "locked_artifact.txt"
    ro_file.write_text("readonly content\n", encoding="utf-8")
    os.chmod(ro_file, stat.S_IREAD)

    remove_worktree(fixture_git_repo, wt)

    assert not wt.exists(), f"Stale worktree directory still exists: {wt}"
    normalized_wts = [Path(w).resolve() for w in list_worktrees(fixture_git_repo)]
    assert wt.resolve() not in normalized_wts
