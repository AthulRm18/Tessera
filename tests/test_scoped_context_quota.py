"""Scoped-context pattern: detected from the reference patch and capped per batch."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import factory.planner as planner
from factory.config import FactoryConfig
from factory.gates_advanced import classify_task_shape
from factory.repo import FileSymbols

ROOT = Path(__file__).resolve().parents[1]

SCOPED_PATCH = """diff --git a/src/click/utils.py b/src/click/utils.py
--- a/src/click/utils.py
+++ b/src/click/utils.py
@@ -1,2 +1,8 @@
 import typing as t
+import contextlib
+_budget = contextvars.ContextVar("budget")
+@contextlib.contextmanager
+def output_budget(limit):
+    yield
"""

DIRECT_PATCH = """diff --git a/src/click/types.py b/src/click/types.py
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -10,2 +10,3 @@ class Choice(ParamType):
     def convert(self, value, param, ctx):
+        value = self.aliases.get(value, value)
         return value
"""


def test_detects_scoped_context_pattern() -> None:
    assert classify_task_shape(SCOPED_PATCH, "")["scoped_context_pattern"] is True


def test_direct_behaviour_change_is_not_scoped() -> None:
    assert classify_task_shape(DIRECT_PATCH, "")["scoped_context_pattern"] is False


def test_context_manager_already_in_context_lines_is_not_counted() -> None:
    patch = DIRECT_PATCH.replace("     def convert", " @contextlib.contextmanager\n     def convert")
    assert classify_task_shape(patch, "")["scoped_context_pattern"] is False


@pytest.mark.parametrize(
    "pkg_dir, expected",
    [
        # Batch 2 (archived): 3 of 5 tasks used the scoped-context pattern.
        ("evidence/runs/batch2/samples/task_001_types_parameter_va", False),
        ("evidence/runs/batch2/samples/task_002_termui_custom_param", False),
        ("evidence/runs/batch2/samples/task_006_utils_threshold_or", True),
        ("evidence/runs/batch2/samples/task_007_termui_context_or_c", True),
        ("evidence/runs/batch2/samples/task_012_types_option_inter", True),
        # Batch 3 (submitted samples/): generated with the quota active.
        ("samples/task_001_types_parameter_va", False),
        ("samples/task_002_termui_custom_param", False),
        ("samples/task_003_decorators_option_inter", False),
        ("samples/task_007_globals_idempotency", False),
        ("samples/task_009_exceptions_context_or_c", False),
    ],
)
def test_classifies_recorded_samples(pkg_dir: str, expected: bool) -> None:
    patch = (ROOT / pkg_dir / "solution" / "reference.patch").read_text(encoding="utf-8")
    assert classify_task_shape(patch, "")["scoped_context_pattern"] is expected


@pytest.mark.parametrize("disallow", [True, False])
def test_planner_prompt_carries_pattern_constraint(monkeypatch, disallow: bool) -> None:
    captured: dict[str, Any] = {}

    def fake_call_llm(messages: list[dict[str, str]], **_: Any) -> dict[str, Any]:
        captured["prompt"] = messages[-1]["content"]
        return {"title": "T", "description": "D", "target_symbols": ["echo"]}

    monkeypatch.setattr(planner, "call_llm", fake_call_llm)
    plan = planner.plan_task_with_llm(
        plan_id="task_001",
        module=FileSymbols(path="src/click/utils.py", functions=["echo"]),
        axis="threshold_or_limit",
        partner=None,
        llm_cfg=FactoryConfig().llm,
        disallow_scoped_context=disallow,
    )
    assert plan.disallow_scoped_context is disallow
    assert ("PATTERN CONSTRAINT" in captured["prompt"]) is disallow
