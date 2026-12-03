"""Fairness check: every error message a feature test checks must be worded in the task.

For each task package, every string a test asserts on (inside `assert ...` or
`pytest.raises(match=...)`) with two or more words must use only words found in:
  - the task's instruction.md,
  - the test file's own inputs (other string literals in the same file), or
  - the target repo's existing source code at the pinned base commit.
A word found nowhere else is wording the agent was never told. No model calls.

Usage:  python scripts/fairness_check.py [TASKS_DIR] [--out FILE] [--config config.yaml]
Exit code 0 if every task passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

# Words of 3+ letters; an apostrophe counts only inside a word ("isn't"), never a closing quote.
WORD_RE = re.compile(r"[A-Za-z]{3,}(?:'[A-Za-z]+)*")
# Source folders that are not the library itself, so their wording does not count as "known".
NON_LIBRARY_DIRS = {"tests", "test", "examples", "docs"}
MIN_WORDS = 2


def words(text: str) -> set[str]:
    return {w.lower() for w in WORD_RE.findall(text)}


def repo_vocabulary(repo_path: Path, base_ref: str) -> set[str]:
    """Words used in the repo's library .py files at `base_ref` (read from git, not the work tree)."""
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", base_ref],
        cwd=repo_path, capture_output=True, text=True, check=True, timeout=60,
    ).stdout.splitlines()
    vocab: set[str] = set()
    for rel in listing:
        if not rel.endswith(".py") or NON_LIBRARY_DIRS & set(rel.split("/")[:-1]):
            continue
        source = subprocess.run(
            ["git", "show", f"{base_ref}:{rel}"],
            cwd=repo_path, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=True, timeout=60,
        ).stdout
        vocab |= words(source)
    return vocab


def asserted_and_input_strings(test_source: str) -> tuple[list[str], str]:
    """Split a test file's string literals into asserted strings and everything else (inputs)."""
    tree = ast.parse(test_source)
    asserted: list[str] = []
    in_assertion: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            for sub in ast.walk(node):
                in_assertion.add(id(sub))
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    asserted.append(sub.value)
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "raises":
            for kw in node.keywords:
                if kw.arg == "match" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    asserted.append(kw.value.value)
                    in_assertion.add(id(kw.value))
    inputs = " ".join(
        n.value for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in in_assertion
    )
    return asserted, inputs


def check_test_file(test_source: str, instruction: str, vocab: set[str]) -> tuple[int, list[dict]]:
    """Return (number of messages checked, list of unfair messages with their unknown words)."""
    asserted, inputs = asserted_and_input_strings(test_source)
    known = words(instruction) | words(inputs) | vocab
    checked, unfair = 0, []
    for text in asserted:
        found = WORD_RE.findall(text)
        if len(found) < MIN_WORDS:
            continue
        checked += 1
        missing = sorted({w for w in found if w.lower() not in known})
        if missing:
            unfair.append({"message": text, "unknown_words": missing})
    return checked, unfair


def check_task(task_dir: Path, vocab: set[str]) -> dict:
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    checked, unfair = 0, []
    test_files = sorted((task_dir / "tests").rglob("test_*.py"))
    for test_file in test_files:
        n, bad = check_test_file(test_file.read_text(encoding="utf-8"), instruction, vocab)
        checked += n
        unfair += [{"file": test_file.relative_to(task_dir).as_posix(), **b} for b in bad]
    return {"task": task_dir.name, "test_files": len(test_files), "messages_checked": checked,
            "unfair": unfair, "passed": not unfair}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tasks_dir", nargs="?", default="samples")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--out", default="", help="Also write the results as JSON to this file")
    args = parser.parse_args()

    repo_cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))["repo"]
    vocab = repo_vocabulary(Path(repo_cfg["path"]), repo_cfg["base_ref"])
    tasks = sorted(p for p in Path(args.tasks_dir).iterdir() if (p / "instruction.md").is_file())
    results = [check_task(t, vocab) for t in tasks]

    total = sum(r["messages_checked"] for r in results)
    total_unfair = sum(len(r["unfair"]) for r in results)
    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['task']}: "
              f"{r['messages_checked']} messages checked, {len(r['unfair'])} unfair")
        for u in r["unfair"]:
            print(f"      {u['file']}: {u['message'][:100]!r} -> unknown words {u['unknown_words']}")
    print(f"\nTotal: {total - total_unfair}/{total} checked messages are worded in the task "
          f"({len(tasks)} tasks, base_ref {repo_cfg['base_ref'][:12]})")

    if args.out:
        summary = {"base_ref": repo_cfg["base_ref"], "tasks_dir": args.tasks_dir, "min_words": MIN_WORDS,
                   "messages_checked": total, "unfair": total_unfair, "tasks": results}
        Path(args.out).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
