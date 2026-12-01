from __future__ import annotations

import inspect
import io

import click
import pytest
from click.testing import CliRunner


def require_formatter():
    assert "default_formatter" in inspect.signature(click.prompt).parameters


# AC1
def test_signature_reexport_and_existing_positional_arguments(monkeypatch):
    require_formatter()
    parameter = inspect.signature(click.prompt).parameters["default_formatter"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is None
    assert click.prompt is click.termui.prompt

    prompts = []
    monkeypatch.setattr(
        click.termui, "visible_prompt_func", lambda text: prompts.append(text) or ""
    )
    assert click.prompt("Name", "old", False, False, None, None, ": ", True, False, True) == "old"
    assert prompts == ["Name [old]: "]
    with pytest.raises(TypeError):
        click.prompt("Name", "old", False, False, None, None, ": ", True, False, True, str)


@pytest.mark.parametrize("default", [0, False, ""])
# AC2
def test_formatter_receives_falsey_default_once_before_input(monkeypatch, default):
    require_formatter()
    events = []

    def formatter(value):
        events.append(("format", value))
        assert value is default
        return ""

    def read(text):
        events.append(("read", text))
        return ""

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    result = click.prompt("Value", default=default, value_proc=lambda value: value,
                          default_formatter=formatter)
    assert result is default
    assert events == [("format", default), ("read", "Value []: ")]


# AC2
def test_formatter_receives_original_file_and_callable_defaults(monkeypatch):
    require_formatter()
    prompts = []
    seen = []
    monkeypatch.setattr(
        click.termui, "visible_prompt_func", lambda text: prompts.append(text) or ""
    )

    file = io.StringIO()
    file.name = "ordinary-name"

    def callable_default():
        pytest.fail("prompt must not resolve a callable default")

    for default in (file, callable_default):
        result = click.prompt(
            "Value",
            default=default,
            value_proc=lambda value: value,
            default_formatter=lambda value: seen.append(value) or "preview",
        )
        assert result is default

    assert seen[0] is file
    assert seen[1] is callable_default
    assert prompts == ["Value [preview]: ", "Value [preview]: "]


@pytest.mark.parametrize(
    ("default", "show_default", "expected"),
    [
        ("original", False, "Value: "),
        ("original", "", "Value: "),
        (None, True, "Value: "),
        ("original", "custom", "Value [(custom)]: "),
        (None, "custom", "Value [(custom)]: "),
    ],
)
# AC3
def test_suppressed_and_string_previews_do_not_call_formatter(
    monkeypatch, default, show_default, expected
):
    require_formatter()
    prompts = []

    def formatter(value):
        pytest.fail("formatter must not be called")

    monkeypatch.setattr(
        click.termui, "visible_prompt_func", lambda text: prompts.append(text) or "typed"
    )
    assert click.prompt(
        "Value",
        default=default,
        show_default=show_default,
        value_proc=lambda value: value,
        default_formatter=formatter,
    ) == "typed"
    assert prompts == [expected]


@pytest.mark.parametrize(
    ("response", "expected_value"),
    [("\n", "converted:7"), ("12\n", "converted:12")],
)
# AC4
def test_decorated_command_converts_original_default_or_input(response, expected_value):
    require_formatter()
    converted = []
    formatted = []

    class Number:
        def __init__(self, value):
            self.value = value

    class NumberType(click.ParamType):
        name = "number"

        def convert(self, value, param, ctx):
            converted.append(value)
            return f"converted:{value.value if isinstance(value, Number) else value}"

    default = Number(7)

    @click.command()
    @click.option("--label", default="Value")
    def command(label):
        value = click.prompt(
            label,
            default=default,
            type=NumberType(),
            default_formatter=lambda value: formatted.append(value) or "seven",
        )
        click.echo(value)

    result = CliRunner().invoke(command, input=response)
    assert result.exit_code == 0, result.output
    assert result.output == f"Value [seven]: {response}{expected_value}\n"
    assert len(formatted) == 1 and formatted[0] is default
    assert len(converted) == 1
    if response == "\n":
        assert converted[0] is default
    else:
        assert converted[0] == "12"


@pytest.mark.parametrize("exception", [RuntimeError("formatter broke"), click.BadParameter("bad preview")])
# AC5
def test_formatter_exception_propagates_unchanged_before_input(monkeypatch, exception):
    require_formatter()
    calls = []

    def formatter(value):
        calls.append(value)
        raise exception

    def read(text):
        pytest.fail("input must not be read")

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    with pytest.raises(type(exception)) as exc_info:
        click.prompt("Value", default="original", default_formatter=formatter)
    assert exc_info.value is exception
    assert str(exc_info.value) == str(exception)
    assert calls == ["original"]


# AC6
def test_retries_and_confirmation_do_not_reformat(monkeypatch, capsys):
    require_formatter()
    responses = iter(["bad", "3", "4", "5", "5"])
    prompts = []
    formatted = []

    def read(text):
        prompts.append(text)
        return next(responses)

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    result = click.prompt(
        "Number",
        default=2,
        type=int,
        confirmation_prompt="Again",
        default_formatter=lambda value: formatted.append(value) or "two",
    )
    assert result == 5
    assert formatted == [2]
    assert prompts == [
        "Number [two]: ",
        "Number [two]: ",
        "Again: ",
        "Number [two]: ",
        "Again: ",
    ]
    assert capsys.readouterr().out == (
        "Error: 'bad' is not a valid integer.\n"
        "Error: The two entered values do not match.\n"
    )


# AC7
def test_choices_suffix_and_stderr_use_formatted_preview():
    require_formatter()

    @click.command()
    def command():
        result = click.prompt(
            "Pick",
            default="a",
            type=click.Choice(["a", "b"]),
            prompt_suffix=" > ",
            err=True,
            default_formatter=lambda value: value.upper(),
        )
        click.echo(f"result={result}")

    result = CliRunner().invoke(command, input="\n")
    assert result.exit_code == 0, result.output
    assert result.stderr == "Pick (a, b) [A] > \n"
    assert result.stdout == "result=a\n"


# AC7
def test_formatted_preview_obeys_existing_ansi_handling():
    require_formatter()

    @click.command()
    def command():
        click.prompt(
            "Pick",
            default="a",
            default_formatter=lambda value: click.style(value, fg="red"),
        )

    runner = CliRunner()
    plain = runner.invoke(command, input="\n", color=False)
    colored = runner.invoke(command, input="\n", color=True)
    assert plain.exit_code == 0
    assert plain.output == "Pick [a]: \n"
    assert colored.exit_code == 0
    assert colored.output == "Pick [\x1b[31ma\x1b[0m]: \n"


# AC8
def test_prompt_documents_display_only_formatter():
    require_formatter()
    doc = click.prompt.__doc__
    assert doc is not None
    assert "default_formatter" in doc
