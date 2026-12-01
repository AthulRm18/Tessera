# TEST_CODE
from __future__ import annotations

import click
import pytest
from click.testing import CliRunner


# AC1
def test_factory_returns_decorator_and_preserves_identity():
    decorator = click.exclusive_options("alpha", "beta")
    assert callable(decorator)

    def callback(alpha, beta):
        return alpha, beta

    assert decorator(callback) is callback
    cmd = click.command()(callback)
    assert click.exclusive_options("alpha", "beta")(cmd) is cmd


# AC1
def test_decorator_identity_order_and_overlapping_groups():
    assert click.exclusive_options is click.decorators.exclusive_options

    def callback(alpha, beta, gamma):
        click.echo(f"{alpha},{beta},{gamma}")

    original = callback
    callback = click.exclusive_options("gamma", "beta")(callback)
    assert callback is original
    callback = click.exclusive_options("alpha", "beta")(callback)
    callback = click.option("--alpha", is_flag=True)(callback)
    callback = click.option("--beta", is_flag=True)(callback)
    callback = click.option("--gamma", is_flag=True)(callback)
    cmd = click.command()(callback)
    assert click.exclusive_options("alpha", "gamma")(cmd) is cmd

    runner = CliRunner()
    result = runner.invoke(cmd, ["--alpha", "--beta", "--gamma"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: gamma, beta." in result.output
    result = runner.invoke(cmd, ["--alpha", "--beta"])
    assert "Options are mutually exclusive: alpha, beta." in result.output
    result = runner.invoke(cmd, ["--alpha", "--gamma"])
    assert "Options are mutually exclusive: alpha, gamma." in result.output
    result = runner.invoke(cmd, ["--gamma"])
    assert result.exit_code == 0
    assert result.output == "False,False,True\n"


# AC2
def test_conflict_reports_all_selected_in_group_order_after_parsing():
    events = []

    def record(ctx, param, value):
        if value:
            events.append(param.name)
        return value

    @click.command()
    @click.exclusive_options("third", "first", "second")
    @click.option("--first", is_flag=True, callback=record)
    @click.option("--second", is_flag=True, callback=record)
    @click.option("--third", is_flag=True, callback=record)
    def cmd(first, second, third):
        events.append("callback")

    runner = CliRunner()
    result = runner.invoke(
        cmd, ["--second", "--first", "--third"], standalone_mode=False
    )
    assert isinstance(result.exception, click.UsageError)
    assert result.exception.message == (
        "Options are mutually exclusive: third, first, second."
    )
    assert result.exception.ctx.command is cmd
    assert events == ["second", "first", "third"]

    with cmd.make_context("cmd", ["--first", "--second"]) as ctx:
        assert ctx.get_parameter_source("first") is click.ParameterSource.COMMANDLINE
        assert ctx.get_parameter_source("second") is click.ParameterSource.COMMANDLINE
        with pytest.raises(click.UsageError) as exc:
            cmd.invoke(ctx)
        assert exc.value.message == "Options are mutually exclusive: first, second."


# AC3
def test_sources_not_values_aliases_and_repeated_options():
    calls = []

    @click.command()
    @click.exclusive_options("enabled", "name", "hidden")
    @click.option("--enabled/--no-enabled", default=True)
    @click.option("-n", "--name", default="same")
    @click.option("--hidden", is_flag=True, expose_value=False)
    def cmd(enabled, name):
        calls.append((enabled, name))

    runner = CliRunner()
    result = runner.invoke(cmd, ["--no-enabled", "-n", "same"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: enabled, name." in result.output
    assert calls == []

    result = runner.invoke(cmd, ["-n", "first", "--name", "same"])
    assert result.exit_code == 0
    assert calls == [(True, "same")]
    result = runner.invoke(cmd, ["--no-enabled", "--hidden"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: enabled, hidden." in result.output
    result = runner.invoke(cmd, ["--enabled", "--no-enabled"])
    assert result.exit_code == 0
    assert calls[-1] == (False, "same")


# AC4
def test_non_commandline_sources_do_not_conflict():
    seen = []

    @click.command()
    @click.exclusive_options("alpha", "beta", "gamma", "delta")
    @click.option("--alpha", default="default")
    @click.option("--beta", envvar="EXCLUSIVE_TEST_BETA")
    @click.option("--gamma")
    @click.option("--delta", prompt=True)
    @click.pass_context
    def cmd(ctx, alpha, beta, gamma, delta):
        seen.append(
            (
                (alpha, beta, gamma, delta),
                tuple(
                    ctx.get_parameter_source(name)
                    for name in ("alpha", "beta", "gamma", "delta")
                ),
            )
        )

    runner = CliRunner()
    result = runner.invoke(
        cmd,
        ["--alpha", "cli"],
        env={"EXCLUSIVE_TEST_BETA": "env"},
        default_map={"gamma": "map"},
        input="prompted\n",
    )
    assert result.exit_code == 0, result.output
    assert seen[-1] == (
        ("cli", "env", "map", "prompted"),
        (
            click.ParameterSource.COMMANDLINE,
            click.ParameterSource.ENVIRONMENT,
            click.ParameterSource.DEFAULT_MAP,
            click.ParameterSource.PROMPT,
        ),
    )

    result = runner.invoke(
        cmd,
        [],
        env={"EXCLUSIVE_TEST_BETA": "env"},
        default_map={"gamma": "map"},
        input="prompted\n",
    )
    assert result.exit_code == 0
    assert seen[-1][1][0] is click.ParameterSource.DEFAULT
    result = runner.invoke(
        cmd, ["--alpha", "x", "--beta", "y"], input="prompted\n"
    )
    assert result.exit_code == 2
    assert len(seen) == 2


# AC5
def test_parent_and_child_groups_are_independent():
    events = []

    @click.group()
    @click.exclusive_options("alpha", "beta")
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    def root(alpha, beta):
        events.append(("parent", alpha, beta))

    @root.command()
    @click.exclusive_options("alpha", "beta")
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    def child(alpha, beta):
        events.append(("child", alpha, beta))

    runner = CliRunner()
    result = runner.invoke(root, ["--alpha", "child", "--beta"])
    assert result.exit_code == 0
    assert events == [("parent", True, False), ("child", False, True)]

    events.clear()
    result = runner.invoke(root, ["--alpha", "--beta", "child"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: alpha, beta." in result.output
    assert events == []

    result = runner.invoke(root, ["--alpha", "child", "--alpha", "--beta"])
    assert result.exit_code == 2
    assert "Options are mutually exclusive: alpha, beta." in result.output
    assert events == [("parent", True, False)]


# AC6
def test_invalid_declarations_and_type_error_precedence():
    value_message = (
        "An exclusive option group requires at least two distinct nonempty names."
    )
    for names in [(), ("one",), ("", "two"), ("one", "one")]:
        with pytest.raises(ValueError) as exc:
            click.exclusive_options(*names)
        assert str(exc.value) == value_message

    for names in [(1,), ("", 1), ("one", "one", None)]:
        with pytest.raises(TypeError) as exc:
            click.exclusive_options(*names)
        assert str(exc.value) == "Exclusive option names must be strings."


# AC6
def test_unresolved_names_validation_and_late_options():
    runner = CliRunner()

    @click.command()
    @click.exclusive_options("--alpha", "beta")
    @click.option("--alpha")
    @click.option("--beta")
    def spelling(alpha, beta):
        pass

    result = runner.invoke(spelling, ["--help"])
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == (
        "Exclusive option name '--alpha' must match exactly one option."
    )

    @click.command()
    @click.exclusive_options("missing_second", "other")
    @click.exclusive_options("Missing", "missing_first")
    @click.option("--other")
    def ordered(other):
        pass

    result = runner.invoke(ordered, [])
    assert str(result.exception) == (
        "Exclusive option name 'Missing' must match exactly one option."
    )

    @click.command()
    @click.exclusive_options("alpha", "beta")
    @click.argument("alpha")
    @click.option("--beta")
    def argument_only(alpha, beta):
        pass

    result = runner.invoke(argument_only, ["value"])
    assert str(result.exception) == (
        "Exclusive option name 'alpha' must match exactly one option."
    )

    duplicate = click.Command(
        "duplicate",
        params=[
            click.Option(["--alpha"]),
            click.Option(["--other", "alpha"]),
            click.Option(["--beta"]),
        ],
    )
    click.exclusive_options("alpha", "beta")(duplicate)
    result = runner.invoke(duplicate, [])
    assert str(result.exception) == (
        "Exclusive option name 'alpha' must match exactly one option."
    )

    @click.exclusive_options("alpha", "beta")
    @click.command()
    def late(alpha, beta):
        click.echo(f"{alpha}:{beta}")

    click.option("--alpha")(late)
    click.option("--beta")(late)
    result = runner.invoke(late, ["--alpha", "a"])
    assert result.exit_code == 0
    assert result.output == "a:None\n"
    result = runner.invoke(late, ["--alpha", "a", "--beta", "b"])
    assert result.exit_code == 2


# AC7
def test_parsing_errors_eager_exits_and_usage_error_modes():
    calls = []

    @click.command()
    @click.exclusive_options("alpha", "beta")
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    @click.option("--count", type=int)
    def cmd(alpha, beta, count):
        calls.append((alpha, beta, count))

    runner = CliRunner()
    result = runner.invoke(cmd, ["--alpha", "--beta", "--count", "bad"])
    assert result.exit_code == 2
    assert "Invalid value for '--count'" in result.output
    assert "mutually exclusive" not in result.output

    result = runner.invoke(cmd, ["--alpha", "--beta", "--help"])
    assert result.exit_code == 0
    assert "Usage:" in result.output
    assert "mutually exclusive" not in result.output

    result = runner.invoke(cmd, ["--alpha", "--beta"])
    assert result.exit_code == 2
    assert "Usage:" in result.output
    assert "Error: Options are mutually exclusive: alpha, beta." in result.output
    assert calls == []

    with pytest.raises(click.UsageError) as exc:
        cmd.main(
            args=["--alpha", "--beta"],
            prog_name="example",
            standalone_mode=False,
        )
    assert exc.value.message == "Options are mutually exclusive: alpha, beta."
    assert exc.value.ctx.command is cmd
    assert calls == []


# AC8
def test_group_decorator_on_existing_group_and_child_without_group():
    events = []

    @click.exclusive_options("left", "right")
    @click.group()
    @click.option("--left", is_flag=True)
    @click.option("--right", is_flag=True)
    def root(left, right):
        events.append(("root", left, right))

    @root.command()
    @click.option("--left", is_flag=True)
    @click.option("--right", is_flag=True)
    def child(left, right):
        events.append(("child", left, right))

    runner = CliRunner()
    result = runner.invoke(root, ["--left", "child", "--left", "--right"])
    assert result.exit_code == 0
    assert events == [("root", True, False), ("child", True, True)]

    events.clear()
    result = runner.invoke(root, ["--left", "--right", "child"])
    assert result.exit_code == 2
    assert events == []
