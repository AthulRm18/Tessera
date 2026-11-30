# TEST_CODE
from __future__ import annotations

import inspect

import click
import pytest


def require_max_attempts():
    assert "max_attempts" in inspect.signature(click.prompt).parameters


# AC1
def test_signature_exports_and_existing_positional_arguments(monkeypatch):
    require_max_attempts()
    assert click.prompt is click.termui.prompt
    parameter = inspect.signature(click.prompt).parameters["max_attempts"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is None

    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda text: "answer")
    assert click.prompt(
        "Name", None, False, False, None, None, ": ", True, False, True
    ) == "answer"
    with pytest.raises(TypeError):
        click.prompt(
            "Name", None, False, False, None, None, ": ", True, False, True, 1
        )


@pytest.mark.parametrize("explicit_none", [False, True])
# AC1
def test_unlimited_conversion_retries(monkeypatch, capsys, explicit_none):
    require_max_attempts()
    values = iter(["bad"] * 4 + ["ok"])
    seen = []

    def process(value):
        seen.append(value)
        if value == "bad":
            raise click.UsageError("invalid")
        return value.upper()

    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda text: next(values))
    kwargs = {"max_attempts": None} if explicit_none else {}
    assert click.prompt("Value", value_proc=process, **kwargs) == "OK"
    assert seen == ["bad", "bad", "bad", "bad", "ok"]
    output = capsys.readouterr()
    assert output.out == "Error: invalid\n" * 4
    assert output.err == ""


@pytest.mark.parametrize("limit", [2, True])
# AC2
def test_custom_type_aborts_after_last_displayed_error(monkeypatch, capsys, limit):
    require_max_attempts()
    seen = []
    prompts = []

    class RejectingType(click.ParamType):
        name = "rejecting"

        def convert(self, value, param, ctx):
            seen.append(value)
            self.fail(f"bad {value}", param, ctx)

    values = iter(["one", "two", "extra"])

    def read(text):
        prompts.append(text)
        click.echo(text, nl=False)
        return next(values)

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    with pytest.raises(click.Abort) as exc:
        click.prompt("Code", type=RejectingType(), max_attempts=limit)

    assert str(exc.value) == ""
    expected = ["one"] if limit is True else ["one", "two"]
    assert seen == expected
    assert prompts == ["Code: "] * len(expected)
    output = capsys.readouterr()
    assert output.out == "".join(f"Code: Error: bad {v}\n" for v in expected)
    assert output.err == ""


# AC3
def test_success_after_failure_without_confirmation(monkeypatch, capsys):
    require_max_attempts()
    values = iter(["bad", "7"])
    seen = []

    def process(value):
        seen.append(value)
        if value == "bad":
            raise click.UsageError("not a number")
        return int(value)

    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda text: next(values))
    assert click.prompt("Number", value_proc=process, max_attempts=2) == 7
    assert seen == ["bad", "7"]
    assert capsys.readouterr().out == "Error: not a number\n"


# AC3
def test_confirmation_mismatch_does_not_count_and_matching_returns_result(
    monkeypatch, capsys
):
    require_max_attempts()
    values = iter(["7", "8", "9", "9"])
    prompts = []
    converted = []

    def read(text):
        prompts.append(text)
        return next(values)

    def process(value):
        converted.append(value)
        return int(value)

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    assert click.prompt(
        "Number", value_proc=process, confirmation_prompt=True, max_attempts=1
    ) == 9
    assert converted == ["7", "9"]
    assert prompts == [
        "Number: ",
        "Repeat for confirmation: ",
        "Number: ",
        "Repeat for confirmation: ",
    ]
    assert capsys.readouterr().out == "Error: The two entered values do not match.\n"


# AC3
def test_conversion_failures_accumulate_across_confirmation_mismatch(monkeypatch, capsys):
    require_max_attempts()
    values = iter(["bad1", "good", "different", "bad2", "extra"])
    seen = []
    prompts = []

    def read(text):
        prompts.append(text)
        return next(values)

    def process(value):
        seen.append(value)
        if value.startswith("bad"):
            raise click.UsageError(value)
        return value.upper()

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    with pytest.raises(click.Abort) as exc:
        click.prompt(
            "Value",
            value_proc=process,
            confirmation_prompt="Again",
            max_attempts=2,
        )
    assert str(exc.value) == ""
    assert seen == ["bad1", "good", "bad2"]
    assert prompts == ["Value: ", "Value: ", "Again: ", "Value: "]
    assert capsys.readouterr().out == (
        "Error: bad1\n"
        "Error: The two entered values do not match.\n"
        "Error: bad2\n"
    )


# AC4
def test_default_is_converted_and_limited(monkeypatch, capsys):
    require_max_attempts()
    seen = []
    prompts = []

    def read(text):
        prompts.append(text)
        return ""

    def process(value):
        seen.append(value)
        raise click.UsageError("invalid default")

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    with pytest.raises(click.Abort):
        click.prompt("Value", default="bad", value_proc=process, max_attempts=2)
    assert seen == ["bad", "bad"]
    assert prompts == ["Value [bad]: ", "Value [bad]: "]
    assert capsys.readouterr().out == "Error: invalid default\n" * 2


# AC4
def test_empty_input_without_default_is_not_a_conversion(monkeypatch, capsys):
    require_max_attempts()
    values = iter(["", "", "bad", "unused"])
    seen = []
    prompts = []

    def read(text):
        prompts.append(text)
        return next(values)

    def process(value):
        seen.append(value)
        raise click.UsageError("invalid")

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    with pytest.raises(click.Abort):
        click.prompt("Value", value_proc=process, max_attempts=1)
    assert seen == ["bad"]
    assert prompts == ["Value: "] * 3
    assert capsys.readouterr().out == "Error: invalid\n"


@pytest.mark.parametrize(
    ("limit", "error"),
    [
        (0, ValueError),
        (-1, ValueError),
        (False, ValueError),
        (0.0, TypeError),
        (1.0, TypeError),
        ("1", TypeError),
        ([], TypeError),
    ],
)
# AC5
def test_invalid_limits_are_rejected_before_prompt_or_conversion(
    monkeypatch, capsys, limit, error
):
    require_max_attempts()
    calls = []

    def read(text):
        calls.append("prompt")
        return "value"

    def process(value):
        calls.append("convert")
        return value

    monkeypatch.setattr(click.termui, "visible_prompt_func", read)
    message = "max_attempts must be a positive integer or None"
    with pytest.raises(error) as exc:
        click.prompt("Value", value_proc=process, max_attempts=limit)
    assert str(exc.value) == message

    with pytest.raises(error) as exc:
        click.prompt("Value", type=object(), max_attempts=limit)
    assert str(exc.value) == message
    assert calls == []
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == ""


@pytest.mark.parametrize("err", [False, True])
# AC6
def test_hidden_errors_are_masked_and_use_selected_stream(monkeypatch, capsys, err):
    require_max_attempts()
    seen = []
    prompts = []

    def read(text):
        prompts.append(text)
        click.echo(text, nl=False)
        return "secret"

    def process(value):
        seen.append(value)
        raise click.UsageError(f"rejected {value!r} and {value}")

    monkeypatch.setattr(click.termui, "hidden_prompt_func", read)
    with pytest.raises(click.Abort) as exc:
        click.prompt(
            "Password",
            hide_input=True,
            value_proc=process,
            err=err,
            max_attempts=1,
        )
    assert str(exc.value) == ""
    output = capsys.readouterr()
    expected = "Password: Error: rejected '***' and '***'\n"
    assert (output.err if err else output.out) == expected
    assert (output.out if err else output.err) == ""
    assert "secret" not in output.out + output.err
    assert seen == ["secret"]
    assert prompts == ["Password: "]


@pytest.mark.parametrize("exception", [KeyboardInterrupt, EOFError])
@pytest.mark.parametrize("hidden", [False, True])
# AC6
def test_interrupt_and_eof_still_abort(monkeypatch, capsys, exception, hidden):
    require_max_attempts()

    def read(text):
        raise exception()

    name = "hidden_prompt_func" if hidden else "visible_prompt_func"
    monkeypatch.setattr(click.termui, name, read)
    with pytest.raises(click.Abort) as exc:
        click.prompt("Value", hide_input=hidden, max_attempts=2)
    assert str(exc.value) == ""
    output = capsys.readouterr()
    assert output.out == ("\n" if hidden else "")
    assert output.err == ""


# AC6
def test_other_conversion_exceptions_propagate(monkeypatch, capsys):
    require_max_attempts()
    calls = []
    failure = ValueError("unexpected")

    def process(value):
        calls.append(value)
        raise failure

    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda text: "value")
    with pytest.raises(ValueError) as exc:
        click.prompt("Value", value_proc=process, max_attempts=1)
    assert exc.value is failure
    assert calls == ["value"]
    assert capsys.readouterr().out == ""


# AC7
def test_max_attempts_is_documented():
    require_max_attempts()
    assert "max_attempts" in click.prompt.__doc__
    assert "conversion" in click.prompt.__doc__
    assert "mismatches" in click.prompt.__doc__
