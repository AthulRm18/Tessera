# TEST_CODE
from __future__ import annotations

import inspect
import json
import subprocess
import sys
from pathlib import Path

import click
import pytest
from click.testing import CliRunner


def _supports_grouping():
    assert "help_option_groups" in inspect.signature(click.Command).parameters


def _help(command):
    return click.Context(command, info_name=command.name).get_help()


# AC1
def test_none_preserves_existing_help():
    _supports_grouping()

    def make_command(**kwargs):
        return click.Command(
            "demo",
            params=[
                click.Option(["--alpha"], help="Alpha help."),
                click.Argument(["item"], help="Item help."),
            ],
            help="Introduction.",
            epilog="Final words.",
            **kwargs,
        )

    original = _help(make_command())
    assert _help(make_command(help_option_groups=None)) == original
    assert "Usage: demo" in original
    assert "Introduction." in original
    assert original.count("Options:") == 1
    assert "--alpha" in original and "Alpha help." in original
    assert "Item help." in original and "--help" in original
    assert "Final words." in original


# AC2
def test_named_sections_follow_mapping_and_parameter_name_order():
    _supports_grouping()
    command = click.Command(
        "demo",
        params=[
            click.Option(["--alpha"], help="Alpha."),
            click.Option(["--beta"], help="Beta."),
            click.Option(["--gamma"], help="Gamma."),
        ],
        help_option_groups={"Second": ["gamma", "alpha"], "First": ["beta"]},
    )

    output = _help(command)
    assert output.index("Second:") < output.index("First:") < output.index("Options:")
    second = output.split("Second:", 1)[1].split("First:", 1)[0]
    first = output.split("First:", 1)[1].split("Options:", 1)[0]
    default = output.split("Options:", 1)[1]
    assert second.index("--gamma") < second.index("--alpha")
    assert "Gamma." in second and "Alpha." in second
    assert "--beta" not in second
    assert "--beta" in first and "Beta." in first
    assert "--alpha" not in first and "--gamma" not in first
    assert "--help" in default
    for spelling in ("--alpha", "--beta", "--gamma"):
        assert output.count(spelling) == 1
        assert spelling not in default


# AC2
def test_same_parameter_name_assigns_all_matching_options():
    _supports_grouping()
    command = click.Command(
        "demo",
        params=[
            click.Option(["--first", "shared"], help="First."),
            click.Option(["--other"], help="Other."),
            click.Option(["--second", "shared"], help="Second."),
        ],
        help_option_groups={"Named": ["shared"]},
    )

    output = _help(command)
    named, default = output.split("Options:", 1)
    assert "Named:" in named
    assert named.index("--first") < named.index("--second")
    assert "First." in named and "Second." in named
    assert "--other" not in named
    assert "--other" in default and "--help" in default


# AC2
def test_named_section_uses_existing_row_layout():
    _supports_grouping()

    def make(groups):
        return click.Command(
            "demo",
            params=[click.Option(["--alpha"], help="Alpha description.")],
            add_help_option=False,
            help_option_groups=groups,
        )

    original = _help(make(None))
    grouped = _help(make({"Settings": ["alpha"]}))
    assert grouped == original.replace("Options:", "Settings:", 1)


# AC3
def test_default_section_and_empty_sections():
    _supports_grouping()
    command = click.Command(
        "demo",
        params=[
            click.Option(["--first"]),
            click.Option(["--second"]),
            click.Option(["--third"]),
        ],
        help_option_groups={"Empty": [], "Named": ["second"]},
    )

    output = _help(command)
    assert "Empty:" not in output
    named, default = output.split("Options:", 1)
    assert "Named:" in named and "--second" in named
    assert default.index("--first") < default.index("--third") < default.index("--help")
    assert "--second" not in default


# AC3
def test_generated_help_can_be_grouped_and_empty_mapping_is_valid():
    _supports_grouping()
    grouped = click.Command(
        "demo",
        params=[click.Option(["--alpha"])],
        help_option_groups={"Assistance": ["_click_default_help"]},
    )
    output = _help(grouped)
    named, default = output.split("Options:", 1)
    assert "Assistance:" in named and "--help" in named
    assert "--help" not in default and "--alpha" in default

    empty = click.Command("demo", help_option_groups={})
    original = click.Command("demo")
    assert _help(empty) == _help(original)

    no_rows = click.Command("demo", add_help_option=False, help_option_groups={})
    assert "Options:" not in _help(no_rows)

    all_grouped = click.Command(
        "demo",
        params=[click.Option(["--alpha"])],
        add_help_option=False,
        help_option_groups={"Named": ["alpha"]},
    )
    assert "Named:" in _help(all_grouped)
    assert "Options:" not in _help(all_grouped)


# AC3
def test_named_options_heading_is_separate_from_default_heading():
    _supports_grouping()
    command = click.Command(
        "demo",
        params=[click.Option(["--alpha"])],
        help_option_groups={"Options": ["alpha"]},
    )

    output = _help(command)
    assert output.count("Options:") == 2
    first, second = output.split("Options:", 1)[1].split("Options:", 1)
    assert "--alpha" in first and "--help" not in first
    assert "--help" in second and "--alpha" not in second


# AC3
def test_default_heading_is_localized_but_named_heading_is_literal(monkeypatch):
    _supports_grouping()
    monkeypatch.setattr(
        click.core, "_", lambda text: "Localized" if text == "Options" else text
    )
    command = click.Command(
        "demo",
        params=[click.Option(["--alpha"])],
        help_option_groups={"Options": ["alpha"]},
    )
    output = _help(command)
    assert output.index("Options:") < output.index("Localized:")
    named, default = output.split("Localized:", 1)
    assert "--alpha" in named and "--help" not in named
    assert "--help" in default and "--alpha" not in default


# AC4
def test_hidden_options_are_known_but_have_no_rows():
    _supports_grouping()
    command = click.Command(
        "demo",
        params=[
            click.Option(["--secret"], hidden=True),
            click.Option(["--visible"]),
        ],
        help_option_groups={"Hidden": ["secret"], "Visible": ["visible"]},
    )

    output = _help(command)
    assert "Hidden:" not in output and "--secret" not in output
    assert "Visible:" in output and "--visible" in output
    assert "--help" in output


# AC5
def test_validation_order_and_messages():
    _supports_grouping()
    cases = [
        ({"Empty": [], "Bad": ["missing"]}, "Unknown option parameter name: 'missing'"),
        (
            {"Hidden": ["secret", "missing"]},
            "Unknown option parameter name: 'missing'",
        ),
        (
            {"One": ["alpha"], "Two": ["alpha", "missing"]},
            "Option parameter name listed more than once: 'alpha'",
        ),
        (
            {"One": ["secret", "secret"]},
            "Option parameter name listed more than once: 'secret'",
        ),
        (
            {"One": ["missing", "missing"]},
            "Unknown option parameter name: 'missing'",
        ),
        ({"One": ["item"]}, "Unknown option parameter name: 'item'"),
        (
            {"One": ["_click_default_help"]},
            "Unknown option parameter name: '_click_default_help'",
        ),
        ({"One": ["a'b"]}, 'Unknown option parameter name: "a\'b"'),
    ]

    for groups, expected in cases:
        command = click.Command(
            "demo",
            params=[
                click.Option(["--alpha"]),
                click.Option(["--secret"], hidden=True),
                click.Argument(["item"]),
            ],
            add_help_option=False,
            help_option_groups=groups,
        )
        with pytest.raises(ValueError) as exc_info:
            _help(command)
        assert str(exc_info.value) == expected


# AC5
def test_validation_uses_help_context_parameters():
    _supports_grouping()

    class DynamicCommand(click.Command):
        def get_params(self, ctx):
            return super().get_params(ctx) + [click.Option(["--dynamic"])]

    command = DynamicCommand("demo", help_option_groups={"Dynamic": ["dynamic"]})
    output = _help(command)
    named, default = output.split("Options:", 1)
    assert "Dynamic:" in named and "--dynamic" in named
    assert "--dynamic" not in default and "--help" in default


# AC6
def test_usage_text_epilog_and_non_option_rows_are_preserved():
    _supports_grouping()

    def make_command(groups):
        return click.Command(
            "demo",
            params=[
                click.Argument(["first"], help="First argument."),
                click.Option(["--alpha"], help="Alpha option."),
                click.Argument(["second"], help="Second argument."),
            ],
            help="Command introduction.",
            epilog="Command epilog.",
            help_option_groups=groups,
        )

    original = _help(make_command(None))
    grouped = _help(make_command({"Named": ["alpha"]}))
    assert original.splitlines()[0] == grouped.splitlines()[0]
    assert "Command introduction." in grouped and "Command epilog." in grouped
    named, remaining = grouped.split("Options:", 1)
    assert "Named:" in named and "--alpha" in named
    assert remaining.index("FIRST") < remaining.index("SECOND") < remaining.index("--help")
    assert "First argument." in remaining and "Second argument." in remaining
    assert "--alpha" not in remaining


# AC6
def test_group_command_listing_and_help_method_dispatch():
    _supports_grouping()

    class CustomGroup(click.Group):
        def format_help(self, ctx, formatter):
            formatter.write_text("Before help.")
            super().format_help(ctx, formatter)

        def format_options(self, ctx, formatter):
            formatter.write_text("Before options.")
            super().format_options(ctx, formatter)

    command = CustomGroup(
        "demo",
        params=[click.Option(["--alpha"])],
        commands={"child": click.Command("child", help="Child command.")},
        help_option_groups={"Named": ["alpha"]},
    )
    output = _help(command)
    assert output.index("Before help.") < output.index("Usage:")
    assert output.index("Before options.") < output.index("Named:")
    assert "Commands:" in output
    assert "child" in output and "Child command." in output


# AC6
def test_parsing_and_completion_do_not_validate_or_change_candidates():
    _supports_grouping()

    def make_command(groups):
        return click.Command(
            "demo",
            params=[
                click.Option(["--alpha"]),
                click.Option(["--beta"], is_flag=True),
            ],
            callback=lambda alpha, beta: click.echo(f"{alpha}:{beta}"),
            help_option_groups=groups,
        )

    original = make_command(None)
    grouped = make_command({"Bad": ["unknown"]})
    runner = CliRunner()
    args = ["--alpha", "value", "--beta"]
    original_result = runner.invoke(original, args)
    grouped_result = runner.invoke(grouped, args)
    assert original_result.exit_code == grouped_result.exit_code == 0
    assert original_result.output == grouped_result.output == "value:True\n"

    original_ctx = click.Context(original, info_name="demo")
    grouped_ctx = click.Context(grouped, info_name="demo")
    original_candidates = [item.value for item in original.shell_complete(original_ctx, "--")]
    grouped_candidates = [item.value for item in grouped.shell_complete(grouped_ctx, "--")]
    assert grouped_candidates == original_candidates
    assert "--alpha" in grouped_candidates and "--beta" in grouped_candidates

    with pytest.raises(ValueError) as exc_info:
        _help(grouped)
    assert str(exc_info.value) == "Unknown option parameter name: 'unknown'"


# AC7
def test_constructor_compatibility_and_keyword_only_interface():
    _supports_grouping()
    signature = inspect.signature(click.Command)
    assert signature.parameters["help_option_groups"].kind is inspect.Parameter.KEYWORD_ONLY

    command = click.Command(
        "demo", None, None, [], "Help.", "Epilog.", None, "[OPTIONS]",
        True, False, False, False,
        help_option_groups={},
    )
    output = _help(command)
    assert "Help." in output and "Epilog." in output and "--help" in output


# AC7
def test_click_imports_remain_lightweight():
    _supports_grouping()
    source_root = str(Path(click.__file__).resolve().parent.parent)
    script = """
import builtins
import sys
sys.path.insert(0, sys.argv[1])
found = set()
real_import = builtins.__import__
def tracking_import(name, globals=None, locals=None, fromlist=(), level=0):
    result = real_import(name, globals, locals, fromlist, level)
    if globals and globals.get('__name__', '').startswith('click') and level == 0:
        found.add(name)
    return result
builtins.__import__ = tracking_import
import click
import json
print(json.dumps(sorted(found)))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, source_root],
        check=True,
        capture_output=True,
        text=True,
    )
    imported = set(json.loads(result.stdout))
    allowed = {
        "__future__", "abc", "codecs", "collections", "collections.abc",
        "configparser", "contextlib", "datetime", "enum", "errno", "fcntl",
        "functools", "gettext", "inspect", "io", "itertools", "os", "re",
        "stat", "struct", "sys", "threading", "types", "typing", "uuid",
        "warnings", "weakref",
    }
    if sys.platform == "win32":
        allowed.update({"ctypes", "ctypes._layout", "ctypes.wintypes", "msvcrt", "time"})
    assert {name for name in imported if not name.startswith("click")} <= allowed
