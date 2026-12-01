# TEST_CODE
from __future__ import annotations

import inspect
import typing

import click
import click.termui
import pytest
from click.testing import CliRunner


def require_limit():
    assert "max_invalid_attempts" in inspect.signature(click.prompt).parameters


def supply(monkeypatch, values, *, hidden=False):
    remaining = iter(values)
    prompts = []

    def read(text):
        prompts.append(text)
        return next(remaining)

    name = "hidden_prompt_func" if hidden else "visible_prompt_func"
    monkeypatch.setattr(click.termui, name, read)
    return prompts


# AC1
def test_public_signature_and_overloads():
    require_limit()
    assert click.prompt is click.termui.prompt
    signature = inspect.signature(click.prompt)
    names = list(signature.parameters)
    assert names == [
        "text",
        "default",
        "hide_input",
        "confirmation_prompt",
        "type",
        "value_proc",
        "prompt_suffix",
        "show_default",
        "err",
        "show_choices",
        "max_invalid_attempts",
    ]
    assert all(
        signature.parameters[name].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        for name in names[:-1]
    )
    parameter = signature.parameters["max_invalid_attempts"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is None
    assert typing.get_type_hints(click.prompt)["max_invalid_attempts"] == int | None

    get_overloads = getattr(typing, "get_overloads", None)
    if get_overloads is not None:
        overloads = get_overloads(click.prompt)
        assert len(overloads) == 2
        for overload in overloads:
            param = inspect.signature(overload).parameters["max_invalid_attempts"]
            assert param.kind is inspect.Parameter.KEYWORD_ONLY
            assert param.default is None
        assert typing.get_type_hints(overloads[0])["return"] is str
        assert typing.get_type_hints(overloads[1])["return"] == typing.get_type_hints(
            click.prompt
        )["return"]

    with pytest.raises(TypeError):
        click.prompt("Value", None, False, False, None, None, ": ", True, False, True, 1)


@pytest.mark.parametrize("explicit_none", [False, True])
# AC1
def test_unlimited_retries_by_default_and_explicit_none(
    monkeypatch, capsys, explicit_none
):
    require_limit()
    prompts = supply(monkeypatch, ["bad", "no", "wrong", "7"])
    kwargs = {"max_invalid_attempts": None} if explicit_none else {}
    assert click.prompt("Number", type=int, **kwargs) == 7
    assert prompts == ["Number: "] * 4
    assert capsys.readouterr().out == (
        "Error: 'bad' is not a valid integer.\n"
        "Error: 'no' is not a valid integer.\n"
        "Error: 'wrong' is not a valid integer.\n"
    )


# AC2
def test_custom_type_failures_are_displayed_and_counted(monkeypatch, capsys):
    require_limit()

    class EvenType(click.ParamType):
        name = "even"

        def convert(self, value, param, ctx):
            if value != "ok":
                self.fail(f"rejected {value}", param, ctx)
            return 2

    prompts = supply(monkeypatch, ["first", "second", "ok"])
    with pytest.raises(click.Abort):
        click.prompt("Even", type=EvenType(), max_invalid_attempts=2)
    assert prompts == ["Even: ", "Even: "]
    assert capsys.readouterr().out == "Error: rejected first\nError: rejected second\n"


# AC2
def test_value_processor_usage_error_is_counted(monkeypatch, capsys):
    require_limit()
    seen = []

    def process(value):
        seen.append(value)
        raise click.UsageError(f"cannot process {value}")

    prompts = supply(monkeypatch, ["x", "y", "unused"])
    with pytest.raises(click.Abort):
        click.prompt("Value", value_proc=process, max_invalid_attempts=2)
    assert seen == ["x", "y"]
    assert len(prompts) == 2
    assert capsys.readouterr().out == "Error: cannot process x\nError: cannot process y\n"


# AC3
def test_builtin_type_aborts_after_final_error_without_another_read(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["bad", "12"])
    with pytest.raises(click.Abort) as exc:
        click.prompt("Number", type=int, max_invalid_attempts=1)
    assert str(exc.value) == ""
    assert prompts == ["Number: "]
    captured = capsys.readouterr()
    assert captured.out == "Error: 'bad' is not a valid integer.\n"
    assert captured.err == ""


# AC3
def test_success_before_boundary_and_counter_is_per_call(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["bad", "5", "bad", "6"])
    assert click.prompt("Number", type=int, max_invalid_attempts=2) == 5
    assert click.prompt("Number", type=int, max_invalid_attempts=2) == 6
    assert prompts == ["Number: "] * 4
    assert capsys.readouterr().out == "Error: 'bad' is not a valid integer.\n" * 2


# AC4
def test_failures_accumulate_across_confirmation_mismatch(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["bad", "3", "4", "bad-again", "5"])
    with pytest.raises(click.Abort):
        click.prompt(
            "Number", type=int, confirmation_prompt=True, max_invalid_attempts=2
        )
    assert prompts == [
        "Number: ",
        "Number: ",
        "Repeat for confirmation: ",
        "Number: ",
    ]
    assert capsys.readouterr().out == (
        "Error: 'bad' is not a valid integer.\n"
        "Error: The two entered values do not match.\n"
        "Error: 'bad-again' is not a valid integer.\n"
    )


# AC4
def test_confirmation_mismatches_do_not_consume_limit(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["1", "2", "3", "4", "5", "5"])
    assert (
        click.prompt("Number", type=int, confirmation_prompt="Again", max_invalid_attempts=1)
        == 5
    )
    assert prompts == ["Number: ", "Again: "] * 3
    assert capsys.readouterr().out == "Error: The two entered values do not match.\n" * 2


@pytest.mark.parametrize("limit", [0, -1, -100])
# AC5
def test_nonpositive_limit_rejected_before_input_or_output(monkeypatch, capsys, limit):
    require_limit()
    prompts = supply(monkeypatch, ["unused"])
    with pytest.raises(ValueError, match="^max_invalid_attempts must be greater than 0$"):
        click.prompt("Number", type=int, max_invalid_attempts=limit)
    assert prompts == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


# AC6
def test_empty_input_and_valid_default(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["", "", "8", ""])
    assert click.prompt("Number", type=int, max_invalid_attempts=1) == 8
    assert click.prompt("Number", default=9, type=int, max_invalid_attempts=1) == 9
    assert prompts == ["Number: "] * 3 + ["Number [9]: "]
    assert capsys.readouterr().out == ""


# AC6
def test_rejected_default_counts_as_failure(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["", "", "10"])
    with pytest.raises(click.Abort):
        click.prompt("Number", default="bad", type=int, max_invalid_attempts=2)
    assert prompts == ["Number [bad]: "] * 2
    assert capsys.readouterr().out == "Error: 'bad' is not a valid integer.\n" * 2


# AC6
def test_hidden_input_masks_final_error_and_uses_stderr(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["secret", "unused"], hidden=True)

    def process(value):
        raise click.UsageError(f"rejected {value!r} and {value}")

    with pytest.raises(click.Abort):
        click.prompt(
            "Password",
            hide_input=True,
            value_proc=process,
            err=True,
            max_invalid_attempts=1,
        )
    assert prompts == ["Password: "]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Error: rejected '***' and '***'\n"
    assert "secret" not in captured.err


@pytest.mark.parametrize("hidden", [False, True])
@pytest.mark.parametrize("exception", [KeyboardInterrupt, EOFError])
# AC6
def test_input_interrupts_still_raise_abort(monkeypatch, capsys, hidden, exception):
    require_limit()
    calls = []

    def interrupt(text):
        calls.append(text)
        raise exception()

    name = "hidden_prompt_func" if hidden else "visible_prompt_func"
    monkeypatch.setattr(click.termui, name, interrupt)
    with pytest.raises(click.Abort):
        click.prompt("Value", hide_input=hidden, err=True, max_invalid_attempts=2)
    assert calls == ["Value: "]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ("\n" if hidden else "")


# AC6
def test_non_usage_error_from_processor_propagates(monkeypatch, capsys):
    require_limit()
    prompts = supply(monkeypatch, ["bad", "unused"])
    failure = RuntimeError()

    def process(value):
        raise failure

    with pytest.raises(RuntimeError) as exc:
        click.prompt("Value", value_proc=process, max_invalid_attempts=1)
    assert exc.value is failure
    assert prompts == ["Value: "]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


# AC7
def test_decorated_command_abort_and_success():
    require_limit()

    @click.command()
    @click.option("--limit", type=int, default=2)
    @click.pass_context
    def command(ctx, limit):
        value = click.prompt("Number", type=int, max_invalid_attempts=limit)
        click.echo(f"{ctx.command.name}: {value}")

    runner = CliRunner()
    result = runner.invoke(command, ["--limit", "1"], input="bad\n12\n")
    assert result.exit_code == 1
    assert "Error: 'bad' is not a valid integer.\n" in result.output
    assert "Aborted!" in result.output
    assert result.output.count("Number: ") == 1
    assert "command: 12" not in result.output

    result = runner.invoke(command, input="bad\n12\n")
    assert result.exit_code == 0
    assert "Error: 'bad' is not a valid integer.\n" in result.output
    assert "command: 12\n" in result.output
    assert "Aborted!" not in result.output


# AC8
def test_documentation_describes_limit_and_counting():
    require_limit()
    doc = inspect.getdoc(click.prompt)
    assert doc is not None
    assert "max_invalid_attempts" in doc
    assert "conversion failures" in doc
    assert "confirmation mismatches" in doc
    assert "unlimited retries" in doc
