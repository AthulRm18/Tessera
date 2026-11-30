# TEST_CODE
from __future__ import annotations

import inspect

import click
import pytest
from click.testing import CliRunner


def require_feature():
    assert "exclusive_with" in inspect.signature(click.option).parameters


@pytest.mark.parametrize("declaration", ["omitted", None, (), []])
# AC1
def test_no_declaration_does_not_conflict(declaration):
    require_feature()
    kwargs = {} if declaration == "omitted" else {"exclusive_with": declaration}

    @click.command()
    @click.option("--alpha", **kwargs)
    @click.option("--beta")
    def cli(alpha, beta):
        click.echo(f"{alpha}:{beta}")

    result = CliRunner().invoke(cli, ["--alpha", "a", "--beta", "b"])
    assert result.exit_code == 0, result.output
    assert result.output == "a:b\n"


# AC1
def test_keyword_consumed_and_string_rejected():
    require_feature()
    received = []

    class CustomOption(click.Option):
        def __init__(self, param_decls, **attrs):
            received.append((param_decls, attrs.copy()))
            super().__init__(param_decls, **attrs)

    @click.command()
    @click.option("--alpha", cls=CustomOption, exclusive_with=["beta"], help="Alpha")
    @click.option("--beta")
    def cli(alpha, beta):
        pass

    assert tuple(received[0][0]) == ("--alpha",)
    assert received[0][1]["help"] == "Alpha"
    assert "exclusive_with" not in received[0][1]
    with pytest.raises(TypeError):
        click.option("--alpha", exclusive_with="beta")


@pytest.mark.parametrize("declarer", ["alpha", "beta"])
@pytest.mark.parametrize("reverse_decorators", [False, True])
@pytest.mark.parametrize("reverse_arguments", [False, True])
# AC2
def test_one_sided_conflicts_in_all_orders(
    declarer, reverse_decorators, reverse_arguments
):
    require_feature()
    calls = []

    def callback(alpha, beta):
        calls.append((alpha, beta))

    alpha = click.option(
        "--alpha", exclusive_with=["beta"] if declarer == "alpha" else None
    )
    beta = click.option(
        "--beta", exclusive_with=["alpha"] if declarer == "beta" else None
    )
    decorators = [alpha, beta]
    if reverse_decorators:
        decorators.reverse()
    for decorator in decorators:
        callback = decorator(callback)
    cli = click.command()(callback)

    args = [["--alpha", "a"], ["--beta", "b"]]
    if reverse_arguments:
        args.reverse()
    result = CliRunner().invoke(cli, args[0] + args[1])
    assert result.exit_code == 2
    assert "Error: Options 'alpha' and 'beta' are mutually exclusive.\n" in result.output
    assert calls == []


@pytest.mark.parametrize("source", ["default", "default_map", "environment", "prompt"])
# AC3
def test_non_command_line_sources_are_not_explicit(source):
    require_feature()
    attrs = {}
    invoke_kwargs = {}

    if source == "default":
        attrs["default"] = "from-default"
    elif source == "default_map":
        invoke_kwargs["default_map"] = {"beta": "from-map"}
    elif source == "environment":
        attrs["envvar"] = "EXCLUSIVE_TEST_BETA"
        invoke_kwargs["env"] = {"EXCLUSIVE_TEST_BETA": "from-env"}
    else:
        attrs["prompt"] = True
        invoke_kwargs["input"] = "from-prompt\n"

    @click.command()
    @click.option("--alpha", exclusive_with=["beta"])
    @click.option("--beta", **attrs)
    def cli(alpha, beta):
        click.echo(f"values={alpha},{beta}")

    result = CliRunner().invoke(cli, ["--alpha", "a"], **invoke_kwargs)
    assert result.exit_code == 0, result.output
    assert "values=a,from-" in result.output

    result = CliRunner().invoke(
        cli, ["--alpha", "a", "--beta", "b"], **invoke_kwargs
    )
    assert result.exit_code == 2
    assert "Error: Options 'alpha' and 'beta' are mutually exclusive." in result.output


# AC3
def test_false_flag_and_value_equal_to_default_are_explicit():
    require_feature()

    @click.command()
    @click.option("--enabled/--disabled", default=False, exclusive_with=["count"])
    @click.option("--count", type=int, default=3)
    def cli(enabled, count):
        click.echo(f"{enabled}:{count}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--disabled", "--count", "3"])
    assert result.exit_code == 2
    assert "Error: Options 'count' and 'enabled' are mutually exclusive." in result.output
    result = runner.invoke(cli, ["--disabled"])
    assert result.exit_code == 0
    assert result.output == "False:3\n"


# AC4
def test_parameter_names_aliases_repeated_options_and_hidden_value():
    require_feature()
    calls = []

    @click.command()
    @click.option(
        "--output-file",
        "-o",
        "destination",
        multiple=True,
        exclusive_with=["quiet", "quiet"],
    )
    @click.option("--quiet", "-q", is_flag=True, expose_value=False)
    def cli(destination):
        calls.append(destination)
        click.echo(",".join(destination))

    runner = CliRunner()
    result = runner.invoke(cli, ["-o", "a", "--output-file", "b", "-q"])
    assert result.exit_code == 2
    assert "Error: Options 'destination' and 'quiet' are mutually exclusive." in result.output
    assert calls == []
    result = runner.invoke(cli, ["-o", "a", "-o", "b"])
    assert result.exit_code == 0
    assert result.output == "a,b\n"
    assert calls == [("a", "b")]


# AC4
def test_options_attached_directly_to_command_are_resolved():
    require_feature()

    @click.command()
    @click.option("--alpha", exclusive_with=["beta"])
    def cli(alpha, beta):
        click.echo(f"{alpha}:{beta}")

    cli.params.append(click.Option(["--beta"]))
    result = CliRunner().invoke(cli, ["--beta", "b", "--alpha", "a"])
    assert result.exit_code == 2
    assert "Error: Options 'alpha' and 'beta' are mutually exclusive." in result.output

    @click.option("--gamma", exclusive_with=["beta"])
    @click.command()
    @click.option("--beta")
    def direct(beta, gamma):
        click.echo(f"{beta}:{gamma}")

    result = CliRunner().invoke(direct, ["--gamma", "g", "--beta", "b"])
    assert result.exit_code == 2
    assert "Error: Options 'beta' and 'gamma' are mutually exclusive." in result.output
    result = CliRunner().invoke(direct, ["--gamma", "g"])
    assert result.exit_code == 0
    assert result.output == "None:g\n"


# AC4
def test_exclusivity_is_local_to_each_group_context():
    require_feature()

    @click.group()
    @click.option("--alpha", exclusive_with=["beta"])
    @click.option("--beta")
    def cli(alpha, beta):
        click.echo(f"group={alpha},{beta}")

    @cli.command()
    @click.option("--alpha", exclusive_with=["beta"])
    @click.option("--beta")
    def child(alpha, beta):
        click.echo(f"child={alpha},{beta}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--alpha", "g", "child", "--beta", "c"])
    assert result.exit_code == 0, result.output
    assert "group=g,None" in result.output
    assert "child=None,c" in result.output
    result = runner.invoke(cli, ["child", "--alpha", "a", "--beta", "b"])
    assert result.exit_code == 2
    assert "Error: Options 'alpha' and 'beta' are mutually exclusive." in result.output


# AC5
def test_smallest_sorted_conflicting_pair_and_usage_error():
    require_feature()
    calls = []

    @click.command()
    @click.option("--zeta", exclusive_with=["beta", "alpha"])
    @click.option("--beta", exclusive_with=["alpha"])
    @click.option("--alpha")
    def cli(zeta, beta, alpha):
        calls.append(True)

    args = ["--zeta", "z", "--beta", "b", "--alpha", "a"]
    runner = CliRunner()
    result = runner.invoke(cli, args)
    assert result.exit_code == 2
    assert "Usage:" in result.output
    assert "Error: Options 'alpha' and 'beta' are mutually exclusive.\n" in result.output
    assert calls == []

    with pytest.raises(click.UsageError) as exc:
        cli.main(args=args, prog_name="cli", standalone_mode=False)
    assert str(exc.value) == "Options 'alpha' and 'beta' are mutually exclusive."
    assert exc.value.ctx is not None
    assert exc.value.ctx.command is cli
    assert calls == []

    result = runner.invoke(cli, ["--zeta", "z", "--beta", "b"])
    assert result.exit_code == 2
    assert "Error: Options 'beta' and 'zeta' are mutually exclusive.\n" in result.output
    assert calls == []


# AC6
def test_callbacks_help_and_normal_invocation():
    require_feature()
    events = []

    def option_callback(ctx, param, value):
        events.append((param.name, value))
        return value.upper() if value is not None else None

    @click.command()
    @click.option("--alpha", exclusive_with=["beta"], callback=option_callback, help="A value")
    @click.option("--beta")
    def cli(alpha, beta):
        events.append(("command", alpha, beta))
        click.echo(alpha or "none")
        return "callback-result"

    runner = CliRunner()
    result = runner.invoke(cli, ["--alpha", "hello"], standalone_mode=False)
    assert result.exit_code == 0, result.output
    assert result.output == "HELLO\n"
    assert result.return_value == "callback-result"
    assert events == [("alpha", "hello"), ("command", "HELLO", None)]

    events.clear()
    result = runner.invoke(cli, ["--alpha", "x", "--beta", "y"])
    assert result.exit_code == 2
    assert events == [("alpha", "x")]

    events.clear()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "--alpha" in result.output
    assert "A value" in result.output
    assert events == []


# AC6
def test_parsing_errors_and_eager_exit_keep_precedence():
    require_feature()
    calls = []

    @click.command()
    @click.version_option(version="1.2")
    @click.option("--alpha", type=int, exclusive_with=["beta"])
    @click.option("--beta")
    def cli(alpha, beta):
        calls.append(True)

    runner = CliRunner()
    result = runner.invoke(cli, ["--alpha", "bad", "--beta", "b"])
    assert result.exit_code == 2
    assert "Invalid value for '--alpha'" in result.output
    assert "mutually exclusive" not in result.output

    result = runner.invoke(cli, ["--alpha", "1", "--beta", "b", "--unknown"])
    assert result.exit_code == 2
    assert "No such option '--unknown'." in result.output
    assert "mutually exclusive" not in result.output

    result = runner.invoke(cli, ["--alpha", "1", "--beta", "b", "--version"])
    assert result.exit_code == 0
    assert "1.2" in result.output
    assert calls == []


# AC7
def test_option_documents_exclusive_with():
    require_feature()
    assert "exclusive_with" in click.option.__doc__
    assert "parameter names" in click.option.__doc__
    assert "command line" in click.option.__doc__
