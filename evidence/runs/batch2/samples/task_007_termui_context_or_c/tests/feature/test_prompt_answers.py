# TEST_CODE
from __future__ import annotations

import click
import pytest
from click.testing import CliRunner


# AC1
def test_fifo_copy_and_exact_keys(monkeypatch, capsys):
    ctx = click.Context(click.Command("test"))
    answers = {"Name": ["first", "second"], "Name: ": ["formatted"]}
    manager = ctx.with_prompt_answers(answers)
    answers["Name"].append("third")

    def no_terminal(text):
        pytest.fail(f"unexpected terminal read: {text}")

    monkeypatch.setattr("click.termui.visible_prompt_func", no_terminal)
    with ctx, manager as yielded:
        assert yielded is None
        answers["Name"].append("after-entry")
        assert click.prompt("Name") == "first"
        assert click.prompt("Name") == "second"
        assert click.prompt("Name") == "third"
        assert click.prompt("Name: ", prompt_suffix="") == "formatted"

    assert answers == {
        "Name": ["first", "second", "third", "after-entry"],
        "Name: ": ["formatted"],
    }
    assert capsys.readouterr().out == "Name: Name: Name: Name: "


# AC1
@pytest.mark.parametrize(
    "answers",
    [
        None,
        [],
        {1: ["a"]},
        {"a": "string"},
        {"a": b"bytes"},
        {"a": iter(["a"])},
        {"a": [1]},
        {"a": ["ok", None]},
    ],
)
def test_validation_on_entry_and_single_use(answers):
    ctx = click.Context(click.Command("test"))
    manager = ctx.with_prompt_answers(answers)
    with pytest.raises(
        TypeError, match="^answers must be a mapping of strings to sequences of strings$"
    ):
        with manager:
            pytest.fail("invalid scope entered")
    with pytest.raises(
        RuntimeError, match="^prompt answer scope cannot be entered more than once$"
    ):
        with manager:
            pass


# AC1
def test_successful_manager_is_single_use():
    ctx = click.Context(click.Command("test"))
    manager = ctx.with_prompt_answers({"x": ("one",)})
    with manager as value:
        assert value is None
    with pytest.raises(
        RuntimeError, match="^prompt answer scope cannot be entered more than once$"
    ):
        with manager:
            pass


# AC2
def test_prompt_retries_conversion_defaults_and_value_proc(capsys):
    ctx = click.Context(click.Command("test"))
    with ctx, ctx.with_prompt_answers(
        {"Number": ["", "bad", "7"], "Other": ["", "9"], "Custom": ["4"]}
    ):
        assert click.prompt("Number", type=int) == 7
        assert click.prompt("Other", default=5, type=int) == 5
        assert click.prompt("Other", type=int) == 9
        assert click.prompt("Custom", value_proc=lambda value: int(value) * 2) == 8

    out = capsys.readouterr().out
    assert out.startswith("Number: Number: Error: ")
    assert "'bad' is not a valid integer." in out
    assert "Other [5]: Other: Custom: " in out


# AC2
def test_confirm_invalid_default_normalization_and_abort(capsys):
    ctx = click.Context(click.Command("test"))
    with ctx, ctx.with_prompt_answers(
        {"Proceed": ["maybe", "  YeS  "], "Default": [""], "Stop": [" NO "]}
    ):
        assert click.confirm("Proceed", default=None) is True
        assert click.confirm("Default", default=True) is True
        with pytest.raises(click.Abort):
            click.confirm("Stop", abort=True)
    assert capsys.readouterr().out == (
        "Proceed [y/n]: Error: invalid input\n"
        "Proceed [y/n]: Default [Y/n]: Stop [y/N]: "
    )


# AC3
def test_confirmation_keys_mismatch_and_raw_values(capsys):
    ctx = click.Context(click.Command("test"))
    with ctx, ctx.with_prompt_answers(
        {
            "Number": ["01", "2"],
            "Again": ["1", "", "2"],
            "Password": ["secret"],
            "Repeat for confirmation": ["secret"],
        }
    ):
        assert click.prompt("Number", type=int, confirmation_prompt="Again") == 2
        assert click.prompt("Password", confirmation_prompt=True) == "secret"
    assert capsys.readouterr().out == (
        "Number: Again: Error: The two entered values do not match.\n"
        "Number: Again: Again: Password: Repeat for confirmation: "
    )


# AC4
def test_descendants_precedence_and_restoration(monkeypatch):
    root = click.Context(click.Command("root"))
    child = click.Context(click.Command("child"), parent=root)
    grandchild = click.Context(click.Command("grandchild"), parent=child)
    unrelated = click.Context(click.Command("unrelated"))
    terminal = iter(["terminal"])
    monkeypatch.setattr("click.termui.visible_prompt_func", lambda text: next(terminal))

    with root.with_prompt_answers({"Q": ["outer-1", "outer-2", "outer-3"]}):
        with unrelated:
            assert click.prompt("Q") == "terminal"
        with child.with_prompt_answers({"Q": ["child"]}):
            with root.with_prompt_answers({"Q": ["newest"]}):
                with grandchild:
                    assert click.prompt("Q") == "newest"
                    assert click.prompt("Q") == "child"
                    assert click.prompt("Q") == "outer-1"
            with child:
                assert click.prompt("Q") == "outer-2"
        with root:
            assert click.prompt("Q") == "outer-3"


# AC4
def test_exceptional_exit_and_invalid_entry_restore_outer():
    ctx = click.Context(click.Command("test"))
    with ctx, ctx.with_prompt_answers({"Q": ["outer"]}):
        with pytest.raises(ValueError, match="body"):
            with ctx.with_prompt_answers({"Q": ["unused"]}):
                raise ValueError("body")
        with pytest.raises(TypeError, match="^answers must be a mapping"):
            with ctx.with_prompt_answers({"Q": [object()]}):
                pass
        assert click.prompt("Q") == "outer"


# AC4
def test_scope_does_not_make_owner_current(monkeypatch):
    owner = click.Context(click.Command("owner"))
    other = click.Context(click.Command("other"))
    monkeypatch.setattr("click.termui.visible_prompt_func", lambda text: "terminal")
    with other, owner.with_prompt_answers({"Q": ["scripted"]}):
        assert click.get_current_context() is other
        assert click.prompt("Q") == "terminal"
    with owner, owner.with_prompt_answers({"Q": ["scripted"]}):
        assert click.prompt("Q") == "scripted"


# AC5
def test_terminal_fallback_after_exhaustion_and_without_context(monkeypatch):
    ctx = click.Context(click.Command("test"))
    calls = []
    inputs = iter(["terminal", "no", "outside"])

    def read(text):
        calls.append(text)
        return next(inputs)

    monkeypatch.setattr("click.termui.visible_prompt_func", read)
    with ctx, ctx.with_prompt_answers({"Q": ["scripted"], "Confirm": []}):
        assert click.prompt("Q") == "scripted"
        assert click.prompt("Q") == "terminal"
        assert click.confirm("Confirm") is False
    assert click.prompt("Outside") == "outside"
    assert calls == ["Q: ", "Confirm [y/N]: ", "Outside: "]


# AC5
@pytest.mark.parametrize("exception", [EOFError, KeyboardInterrupt])
@pytest.mark.parametrize("kind", ["prompt", "confirm", "hidden"])
def test_terminal_interrupt_and_eof(monkeypatch, capsys, exception, kind):
    ctx = click.Context(click.Command("test"))

    def interrupt(text):
        raise exception()

    monkeypatch.setattr("click.termui.visible_prompt_func", interrupt)
    monkeypatch.setattr("click.termui.hidden_prompt_func", interrupt)
    with ctx, ctx.with_prompt_answers({}):
        with pytest.raises(click.Abort):
            if kind == "confirm":
                click.confirm("Q")
            else:
                click.prompt("Q", hide_input=kind == "hidden")
    assert capsys.readouterr().out == ("\n" if kind == "hidden" else "")


# AC6
def test_scripted_display_stream_color_and_no_echo(monkeypatch):
    @click.command()
    @click.pass_context
    def command(ctx):
        with ctx.with_prompt_answers(
            {"\x1b[31mChoice\x1b[0m": ["a"], "Secret": ["secret-value"]}
        ):
            assert click.prompt(
                "\x1b[31mChoice\x1b[0m",
                type=click.Choice(["a", "b"]),
                default="b",
                prompt_suffix="> ",
                err=True,
            ) == "a"
            assert click.prompt("Secret", hide_input=True) == "secret-value"

    def no_terminal(text):
        pytest.fail("scripted read called terminal input")

    monkeypatch.setattr("click.termui.visible_prompt_func", no_terminal)
    monkeypatch.setattr("click.termui.hidden_prompt_func", no_terminal)
    result = CliRunner().invoke(command, color=False)
    assert result.exit_code == 0, result.exception
    assert result.stderr == "Choice (a, b) [b]> "
    assert result.stdout == "Secret: "
    assert "secret-value" not in result.output
    assert "\x1b[" not in result.output


# AC6
def test_hidden_validation_mask_and_error_stream(monkeypatch):
    @click.command()
    @click.pass_context
    def command(ctx):
        with ctx.with_prompt_answers({"PIN": ["secret123", "42"]}):
            assert click.prompt("PIN", type=int, hide_input=True, err=True) == 42

    monkeypatch.setattr(
        "click.termui.hidden_prompt_func", lambda text: pytest.fail("terminal read")
    )
    result = CliRunner().invoke(command)
    assert result.exit_code == 0, result.exception
    assert result.stdout == ""
    assert result.stderr == (
        "PIN: Error: '***' is not a valid integer.\nPIN: "
    )
    assert "secret123" not in result.output


# AC6
def test_scripted_color_preserved_when_enabled():
    @click.command()
    @click.pass_context
    def command(ctx):
        text = click.style("Question", fg="red")
        with ctx.with_prompt_answers({text: ["yes"]}):
            assert click.confirm(text)

    result = CliRunner().invoke(command, color=True)
    assert result.exit_code == 0, result.exception
    assert result.stdout == "\x1b[31mQuestion\x1b[0m [y/N]: "


# AC7
def test_child_option_prompt_and_confirmation_option():
    @click.group()
    @click.pass_context
    def cli(ctx):
        ctx.with_resource(
            ctx.with_prompt_answers(
                {"Count": ["invalid", "3"], "Continue?": ["yes"]}
            )
        )

    @cli.command()
    @click.option("--count", prompt=True, type=int)
    @click.confirmation_option(prompt="Continue?")
    @click.pass_context
    def run(ctx, count):
        assert ctx.get_parameter_source("count") == click.ParameterSource.PROMPT
        click.echo(f"count={count}")

    result = CliRunner().invoke(cli, ["run"])
    assert result.exit_code == 0, result.exception
    assert "Error: 'invalid' is not a valid integer." in result.output
    assert "Count: " in result.output
    assert "Continue? [y/N]: " in result.output
    assert "count=3" in result.output


# AC8
def test_option_password_confirmation_and_terminal_fallback():
    @click.group()
    @click.pass_context
    def cli(ctx):
        ctx.with_resource(
            ctx.with_prompt_answers(
                {"Password": ["first", "second"], "Repeat for confirmation": ["wrong"]}
            )
        )

    @cli.command()
    @click.password_option()
    def run(password):
        click.echo(f"length={len(password)}")

    result = CliRunner().invoke(cli, ["run"], input="second\n")
    assert result.exit_code == 0, result.exception
    assert "Error: The two entered values do not match." in result.output
    assert result.output.count("Password: ") == 2
    assert result.output.count("Repeat for confirmation: ") == 2
    assert "length=6" in result.output
    assert "first" not in result.output
    assert "wrong" not in result.output
