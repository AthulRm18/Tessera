# TEST_CODE
from __future__ import annotations

import inspect

import click
import pytest
from click.testing import CliRunner


def make_completer(cli, enabled=True):
    from click.shell_completion import ShellComplete

    class Completer(ShellComplete):
        unique_chain_commands = enabled

    return Completer(cli, {}, "prog", "_PROG_COMPLETE")


def values(items):
    return [item.value for item in items]


def make_chain():
    @click.group(chain=True, context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(help="First command.")
    def alpha():
        pass

    @cli.command(help="Second command.")
    def alpine():
        pass

    @cli.command(help="Third command.")
    def beta():
        pass

    @cli.command(hidden=True)
    def secret():
        pass

    return cli


# AC1
def test_default_policy_and_inheritance():
    from click.shell_completion import BashComplete
    from click.shell_completion import ShellComplete

    assert ShellComplete.unique_chain_commands is False
    assert BashComplete.unique_chain_commands is False
    assert list(inspect.signature(ShellComplete.__init__).parameters) == [
        "self", "cli", "ctx_args", "prog_name", "complete_var"
    ]

    class Enabled(ShellComplete):
        unique_chain_commands = True

    class Inherited(Enabled):
        pass

    cli = make_chain()
    default = ShellComplete(cli, {}, "prog", "_PROG_COMPLETE")
    inherited = Inherited(cli, {}, "prog", "_PROG_COMPLETE")
    # Click already excludes raw command tokens in this situation.
    assert values(default.get_completions(["alpha"], "")) == ["alpine", "beta"]
    assert values(default.get_completions(["ALPHA"], "")) == [
        "alpha", "alpine", "beta"
    ]
    assert values(inherited.get_completions(["ALPHA"], "")) == ["alpine", "beta"]


# AC2
def test_multiple_invocations_prefixes_order_and_metadata():
    cli = make_chain()
    disabled = make_completer(cli, False)
    enabled = make_completer(cli)

    original = disabled.get_completions(["ALPHA", "BETA"], "")
    filtered = enabled.get_completions(["ALPHA", "BETA"], "")
    assert values(original) == ["alpha", "alpine", "beta"]
    assert values(filtered) == ["alpine"]
    assert [(i.value, i.type, i.help) for i in filtered] == [
        (i.value, i.type, i.help)
        for i in original
        if i.value not in {"alpha", "beta"}
    ]
    assert filtered[0].help == "Second command."
    assert values(enabled.get_completions(["ALPHA"], "al")) == ["alpine"]
    assert values(enabled.get_completions(["ALPHA"], "be")) == ["beta"]
    assert values(enabled.get_completions(["ALPHA"], "zzz")) == []


# AC3
def test_parsing_distinguishes_values_from_invocations():
    @click.group(chain=True, context_settings={"token_normalize_func": str.lower})
    @click.option("--group-value")
    def cli(group_value):
        pass

    @cli.command()
    @click.option("--value")
    @click.argument("arg")
    def first(value, arg):
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command()
    def beta():
        pass

    args = ["--group-value", "ALPHA", "FIRST", "--value=beta", "ALPHA"]
    disabled = make_completer(cli, False)
    enabled = make_completer(cli)
    assert values(disabled.get_completions(args.copy(), "")) == [
        "alpha", "beta", "first"
    ]
    assert values(enabled.get_completions(args.copy(), "")) == ["alpha", "beta"]
    assert values(enabled.get_completions([], "alpha")) == ["alpha"]
    assert values(enabled.get_completions(["ALPHA"], "alpha")) == []


# AC4
def test_group_contexts_and_non_chained_groups():
    @click.group()
    def root():
        pass

    @root.group(
        name="foo", chain=True, context_settings={"token_normalize_func": str.lower}
    )
    def foo_group():
        pass

    @foo_group.command(name="foo")
    def inner_foo():
        pass

    @foo_group.command()
    def alpha():
        pass

    completer = make_completer(root)
    assert values(completer.get_completions(["foo"], "")) == ["alpha", "foo"]
    assert values(completer.get_completions(["foo", "ALPHA"], "")) == ["foo"]

    @click.group(context_settings={"token_normalize_func": str.lower})
    def ordinary():
        pass

    @ordinary.command()
    def alpha():
        pass

    @ordinary.command()
    def beta():
        pass

    ordinary_completer = make_completer(ordinary)
    assert values(ordinary_completer.get_completions([], "")) == ["alpha", "beta"]
    assert values(ordinary_completer.get_completions([], "a")) == ["alpha"]
    assert values(ordinary_completer.get_completions(["ALPHA"], "")) == []


# AC5
def test_parameter_and_custom_completions_are_not_filtered():
    from click.shell_completion import CompletionItem

    def complete_value(ctx, param, incomplete):
        return [
            CompletionItem("alpha", type="file", help="value", marker="kept"),
            CompletionItem("other", help="other"),
        ]

    @click.group(chain=True, context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command()
    @click.option("--choice", shell_complete=complete_value)
    @click.argument("arg", shell_complete=complete_value)
    def second(choice, arg):
        pass

    enabled = make_completer(cli)
    disabled = make_completer(cli, False)

    for args in (["ALPHA", "second", "--choice"], ["ALPHA", "second"]):
        actual = enabled.get_completions(list(args), "")
        expected = disabled.get_completions(list(args), "")
        assert [(i.value, i.type, i.help, i.marker) for i in actual] == [
            (i.value, i.type, i.help, i.marker) for i in expected
        ]
        assert values(actual) == ["alpha", "other"]

    assert values(enabled.get_completions(["ALPHA", "second"], "--ch")) == [
        "--choice"
    ]

    class CustomCommand(click.Command):
        def shell_complete(self, ctx, incomplete):
            return [
                CompletionItem("alpha", help="custom", marker="child"),
                *super().shell_complete(ctx, incomplete),
            ]

    @cli.command(cls=CustomCommand)
    def third():
        pass

    items = enabled.get_completions(["ALPHA", "third"], "")
    assert [(i.value, i.help, i.marker) for i in items if i.value == "alpha"] == [
        ("alpha", "custom", "child")
    ]
    assert "second" in values(items)


# AC6
def test_normalized_names_aliases_and_option_syntax():
    @click.group(chain=True, context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @click.command()
    @click.option("--value")
    def shared(value):
        pass

    cli.add_command(shared, "alpha")
    cli.add_command(shared, "alias")

    @cli.command()
    def beta():
        pass

    enabled = make_completer(cli)
    disabled = make_completer(cli, False)
    args = ["ALPHA", "--value=beta"]
    assert values(disabled.get_completions(args.copy(), "")) == [
        "alias", "alpha", "beta"
    ]
    assert values(enabled.get_completions(args.copy(), "")) == ["alias", "beta"]
    assert values(enabled.get_completions(["ALIAS"], "")) == ["alpha", "beta"]
    assert values(enabled.get_completions(["ALPHA", "ALIAS"], "")) == ["beta"]


# AC7
def test_no_invocation_callbacks_and_completion_errors_propagate():
    calls = []
    error = RuntimeError()

    @click.group(chain=True, context_settings={"token_normalize_func": str.lower})
    def cli():
        calls.append("group")

    @cli.command()
    def alpha():
        calls.append("alpha")

    def fail_completion(ctx, param, incomplete):
        raise error

    @cli.command()
    @click.option("--value", shell_complete=fail_completion)
    def beta(value):
        calls.append("beta")

    enabled = make_completer(cli)
    disabled = make_completer(cli, False)
    assert values(enabled.get_completions(["ALPHA"], "")) == ["beta"]
    assert calls == []

    for completer in (enabled, disabled):
        with pytest.raises(RuntimeError) as exc_info:
            completer.get_completions(["ALPHA", "beta", "--value"], "")
        assert exc_info.value is error
    assert calls == []


# AC8
def test_enabled_completion_does_not_change_normal_chain_execution():
    calls = []

    @click.group(chain=True, context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command()
    def alpha():
        calls.append("alpha")
        click.echo("alpha")

    @cli.command()
    def beta():
        calls.append("beta")
        click.echo("beta")

    completer = make_completer(cli)
    assert values(completer.get_completions(["ALPHA", "BETA"], "")) == []
    assert calls == []

    result = CliRunner().invoke(cli, ["alpha", "alpha", "beta"])
    assert result.exit_code == 0
    assert result.output == "alpha\nalpha\nbeta\n"
    assert calls == ["alpha", "alpha", "beta"]
