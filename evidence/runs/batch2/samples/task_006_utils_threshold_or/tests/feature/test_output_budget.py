# TEST_CODE
from __future__ import annotations

import asyncio
import contextvars
import io
import threading

import click
import click.exceptions
import click.utils
import pytest
from click.testing import CliRunner


# AC1
def test_scope_validation_and_public_aliases():
    assert hasattr(click, "output_budget")
    assert click.output_budget is click.utils.output_budget
    assert click.echo is click.utils.echo

    for value in (True, False, 1.0, "1", None):
        with pytest.raises(TypeError, match=r"^limit must be an integer$"):
            click.output_budget(value)

    with pytest.raises(ValueError, match=r"^limit must be non-negative$"):
        click.output_budget(-1)

    with click.output_budget(0) as entered:
        assert entered is None
        click.echo("", file=io.StringIO(), nl=False)


# AC1
def test_nested_scopes_restore_remaining_allowance_after_exception():
    assert hasattr(click, "output_budget")
    out = io.StringIO()

    with click.output_budget(5):
        click.echo("a", file=out, nl=False)
        with pytest.raises(RuntimeError, match="stop"):
            with click.output_budget(2):
                click.echo("bc", file=out, nl=False)
                raise RuntimeError("stop")

        with pytest.raises(click.OutputLimitExceeded):
            click.echo("xyz", file=out, nl=False)
        click.echo("de", file=out, nl=False)

    click.echo("outside", file=out, nl=False)
    assert out.getvalue() == "abcdeoutside"


# AC2
def test_text_conversion_newline_and_color_are_counted_after_rendering():
    assert hasattr(click, "output_budget")
    out = io.StringIO()

    class Message:
        def __str__(self):
            return "é"

    with click.output_budget(4):
        click.echo(Message(), file=out)
        click.echo("\x1b[31mX\x1b[0m", file=out, nl=False, color=False)
        click.echo("z", file=out, nl=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("", file=out)

    assert out.getvalue() == "é\nXz"

    styled = "\x1b[31mX\x1b[0m"
    with click.output_budget(len(styled)):
        click.echo(styled, file=out, nl=False, color=True)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("!", file=out, nl=False)
    assert out.getvalue().endswith(styled)


# AC2
def test_binary_payload_and_newline_are_counted_as_bytes():
    assert hasattr(click, "output_budget")
    out = io.BytesIO()
    payload = b"\x1b[31m\xc3\xa9"

    with click.output_budget(len(payload) + 1):
        click.echo(payload, file=out, color=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo(b"x", file=out, nl=False)

    assert out.getvalue() == payload + b"\n"

    with click.output_budget(2):
        click.echo(bytearray(b"ab"), file=out, nl=False)
    assert out.getvalue().endswith(b"ab")


# AC3
def test_all_destinations_share_budget_and_exact_boundary():
    assert hasattr(click, "output_budget")

    @click.command()
    def command():
        explicit = io.StringIO()
        with click.output_budget(6):
            click.echo("a", nl=False)
            click.echo("b", err=True, nl=False)
            click.echo("cdef", file=explicit, nl=False)
            click.echo("", file=explicit, nl=False)
            with pytest.raises(click.OutputLimitExceeded):
                click.echo("x", file=explicit, nl=False)
        assert explicit.getvalue() == "cdef"

    result = CliRunner().invoke(command)
    assert result.exit_code == 0, result.exception
    assert result.stdout == "a"
    assert result.stderr == "b"


# AC4
def test_rejection_does_not_write_flush_or_consume_any_scope():
    assert hasattr(click, "output_budget")

    class Stream(io.StringIO):
        def __init__(self):
            super().__init__()
            self.flushes = 0

        def flush(self):
            self.flushes += 1
            super().flush()

    out = Stream()
    with click.output_budget(4):
        with click.output_budget(2):
            with pytest.raises(click.OutputLimitExceeded) as exc:
                click.echo("abc", file=out, nl=False)
            assert str(exc.value) == "Output limit exceeded."
            assert out.getvalue() == ""
            assert out.flushes == 0
            click.echo("ab", file=out, nl=False)

        click.echo("cd", file=out, nl=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("e", file=out, nl=False)

    assert out.getvalue() == "abcd"
    assert out.flushes == 2


# AC5
def test_missing_default_stream_and_conversion_failure_do_not_consume(monkeypatch):
    assert hasattr(click, "output_budget")
    out = io.StringIO()

    class BadMessage:
        def __str__(self):
            raise RuntimeError("conversion")

    monkeypatch.setattr(click.utils, "_default_text_stdout", lambda: None)
    with click.output_budget(2):
        click.echo("not emitted")
        with pytest.raises(RuntimeError, match="conversion"):
            click.echo(BadMessage(), file=out)
        click.echo("ok", file=out, nl=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("!", file=out, nl=False)

    assert out.getvalue() == "ok"


# AC5
def test_write_and_flush_failures_leave_all_allowances_unchanged():
    assert hasattr(click, "output_budget")

    class FailingStream(io.StringIO):
        def __init__(self, fail_on):
            super().__init__()
            self.fail_on = fail_on

        def write(self, value):
            if self.fail_on == "write":
                raise OSError("write failed")
            return super().write(value)

        def flush(self):
            if self.fail_on == "flush":
                raise OSError("flush failed")
            return super().flush()

    for operation in ("write", "flush"):
        broken = FailingStream(operation)
        good = io.StringIO()
        with click.output_budget(2), click.output_budget(2):
            with pytest.raises(OSError, match=f"{operation} failed"):
                click.echo("ab", file=broken, nl=False)
            click.echo("ab", file=good, nl=False)
            with pytest.raises(click.OutputLimitExceeded):
                click.echo("x", file=good, nl=False)
        assert good.getvalue() == "ab"


# AC5
def test_empty_flush_and_short_write_contract():
    assert hasattr(click, "output_budget")

    class Stream(io.StringIO):
        def __init__(self):
            super().__init__()
            self.flushes = 0

        def write(self, value):
            super().write(value[:1])
            return min(1, len(value))

        def flush(self):
            self.flushes += 1

    out = Stream()
    with click.output_budget(3):
        click.echo("", file=out, nl=False)
        assert out.flushes == 1
        click.echo("abc", file=out, nl=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("x", file=out, nl=False)
    assert out.getvalue() == "a"
    assert out.flushes == 2


# AC6
def test_exception_diagnostics_are_exempt_and_preserve_remaining_budget():
    assert hasattr(click, "OutputLimitExceeded")
    assert click.OutputLimitExceeded is click.exceptions.OutputLimitExceeded
    exc = click.OutputLimitExceeded()
    assert isinstance(exc, click.ClickException)
    assert exc.message == str(exc) == "Output limit exceeded."
    assert exc.exit_code == 1

    diagnostics = io.StringIO()
    payload = io.StringIO()
    with click.output_budget(1):
        click.ClickException("problem").show(file=diagnostics)
        click.echo("x", file=payload, nl=False)
        with pytest.raises(click.OutputLimitExceeded) as caught:
            click.echo("y", file=payload, nl=False)
        caught.value.show(file=diagnostics)

    assert diagnostics.getvalue() == (
        "Error: problem\nError: Output limit exceeded.\n"
    )
    assert payload.getvalue() == "x"


# AC6
def test_exception_show_stream_selection_errors_and_overrides(monkeypatch):
    assert hasattr(click, "output_budget")
    stderr = io.StringIO()
    monkeypatch.setattr(click.exceptions, "get_text_stderr", lambda: stderr)
    failure = OSError()

    class Broken(io.StringIO):
        def write(self, value):
            raise failure

    class Override(click.ClickException):
        def show(self, file=None):
            click.echo("custom", file=file, nl=False)

    with click.output_budget(0):
        click.ClickException("default").show()
        with pytest.raises(OSError) as caught:
            click.ClickException("broken").show(file=Broken())
        assert caught.value is failure
        with pytest.raises(click.OutputLimitExceeded):
            Override("custom").show(file=io.StringIO())

    assert stderr.getvalue() == "Error: default\n"


# AC7
def test_copied_contexts_inherit_remaining_and_diverge():
    assert hasattr(click, "output_budget")
    parent = io.StringIO()
    child = io.StringIO()

    with click.output_budget(4):
        click.echo("a", file=parent, nl=False)
        copied = contextvars.copy_context()

        def consume_in_copy():
            with click.output_budget(2):
                click.echo("bc", file=child, nl=False)
                with pytest.raises(click.OutputLimitExceeded):
                    click.echo("x", file=child, nl=False)
            click.echo("d", file=child, nl=False)
            with pytest.raises(click.OutputLimitExceeded):
                click.echo("e", file=child, nl=False)

        copied.run(consume_in_copy)
        click.echo("xyz", file=parent, nl=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("!", file=parent, nl=False)

    assert parent.getvalue() == "axyz"
    assert child.getvalue() == "bcd"


# AC7
def test_async_task_inherits_snapshot_and_is_independent():
    assert hasattr(click, "output_budget")

    async def exercise():
        parent = io.StringIO()
        child = io.StringIO()
        ready = asyncio.Event()

        async def worker():
            await ready.wait()
            click.echo("bc", file=child, nl=False)
            with pytest.raises(click.OutputLimitExceeded):
                click.echo("x", file=child, nl=False)

        with click.output_budget(3):
            click.echo("a", file=parent, nl=False)
            task = asyncio.create_task(worker())
            click.echo("de", file=parent, nl=False)
            ready.set()
            await task
            with pytest.raises(click.OutputLimitExceeded):
                click.echo("!", file=parent, nl=False)

        assert parent.getvalue() == "ade"
        assert child.getvalue() == "bc"

    asyncio.run(exercise())


# AC7
def test_new_thread_has_no_budget_without_context_propagation():
    assert hasattr(click, "output_budget")
    out = io.StringIO()
    errors = []

    def worker():
        try:
            click.echo("thread", file=out, nl=False)
        except Exception as exc:
            errors.append(exc)

    with click.output_budget(0):
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("x", file=io.StringIO(), nl=False)

    assert errors == []
    assert out.getvalue() == "thread"


# AC8
def test_nested_limit_rejection_then_success_across_text_and_binary():
    assert hasattr(click, "output_budget")
    text = io.StringIO()
    binary = io.BytesIO()

    with click.output_budget(5):
        click.echo("é", file=text, nl=False)
        with click.output_budget(2):
            with pytest.raises(click.OutputLimitExceeded):
                click.echo(b"abc", file=binary, nl=False)
            click.echo(b"a", file=binary)
        click.echo("\x1b[31mX\x1b[0m", file=text, color=False)
        with pytest.raises(click.OutputLimitExceeded):
            click.echo("!", file=text, nl=False)

    assert text.getvalue() == "éX\n"
    assert binary.getvalue() == b"a\n"


# AC9
def test_cli_behavior_without_budget_and_exception_reporting():
    assert hasattr(click, "output_budget")

    @click.command()
    def ordinary():
        click.echo("hello")
        click.echo("warning", err=True)

    result = CliRunner().invoke(ordinary)
    assert result.exit_code == 0
    assert result.stdout == "hello\n"
    assert result.stderr == "warning\n"

    @click.command()
    def limited():
        with click.output_budget(1):
            click.echo("too long", nl=False)

    result = CliRunner().invoke(limited)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Output limit exceeded.\n"
