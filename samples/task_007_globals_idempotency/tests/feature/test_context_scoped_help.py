# TEST_CODE
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import click
import pytest
from click.globals import pop_context, push_context
from click.testing import CliRunner


@contextmanager
def pushed(ctx):
    push_context(ctx)
    try:
        yield
    finally:
        pop_context()


def make_context(name):
    return click.Context(click.Command(name))


# AC1
def test_empty_and_thread_local_context_chains():
    from click.globals import get_context_chain

    ctx = make_context("main")

    def fresh_thread():
        assert get_context_chain() == ()
        assert click.get_current_context(silent=True) is None
        with pytest.raises(
            RuntimeError, match=r"^There is no active click context\.$"
        ):
            click.get_current_context()
        with pytest.raises(AttributeError):
            pop_context()

        other = make_context("worker")
        push_context(other)
        try:
            chain = get_context_chain()
            assert isinstance(chain, tuple)
            assert len(chain) == 1
            assert chain[0] is other
            assert click.get_current_context() is other
        finally:
            pop_context()

        assert get_context_chain() == ()
        with pytest.raises(IndexError):
            pop_context()
        return chain

    with pushed(ctx):
        with ThreadPoolExecutor(max_workers=1) as executor:
            worker_chain = executor.submit(fresh_thread).result()
        assert worker_chain[0] is not ctx
        assert get_context_chain()[0] is ctx

    assert get_context_chain() == ()
    assert click.get_current_context(silent=True) is None


# AC2
def test_snapshots_are_immutable_and_preserve_stack_order():
    from click.globals import get_context_chain

    first = make_context("first")
    second = make_context("second")
    empty = get_context_chain()
    assert empty == ()

    with pushed(first):
        one = get_context_chain()
        assert len(one) == 1 and one[0] is first
        assert click.get_current_context() is first

        with pushed(second):
            two = get_context_chain()
            assert len(two) == 2
            assert two[0] is first and two[1] is second
            assert click.get_current_context() is second
            assert one[0] is first and len(one) == 1
            with pytest.raises(TypeError):
                two[0] = second

        assert get_context_chain()[0] is first
        assert len(get_context_chain()) == 1
        assert two[1] is second

    assert get_context_chain() == ()
    assert empty == ()
    assert one[0] is first
    assert two[0] is first and two[1] is second


# AC3
def test_write_text_once_dispatches_first_text_for_each_key():
    class RecordingFormatter(click.HelpFormatter):
        def __init__(self):
            super().__init__(width=80)
            self.calls = []

        def write_text(self, text):
            self.calls.append(text)
            super().write_text(text)

    formatter = RecordingFormatter()
    key = "".join(["same", "-key"])
    formatter.write_text_once(key, "first")
    formatter.write_text_once("same-key", "different")
    formatter.write_text_once("", "empty key")
    formatter.write_text_once("", "ignored")
    formatter.write_text_once("another", "another text")

    assert formatter.calls == ["first", "empty key", "another text"]
    assert formatter.getvalue() == "first\nempty key\nanother text\n"


# AC4
def test_context_chains_use_ordered_identity_not_equality():
    class EqualContext(click.Context):
        __hash__ = None

        def __eq__(self, other):
            return isinstance(other, EqualContext)

    a = EqualContext(click.Command("a"))
    b = EqualContext(click.Command("b"))
    assert a == b and a is not b
    formatter = click.HelpFormatter(width=80)

    with pushed(a):
        formatter.write_text_once("key", "a")
        with pushed(b):
            formatter.write_text_once("key", "a b")
            formatter.write_text_once("key", "ignored a b")
        with pushed(a):
            formatter.write_text_once("key", "a a")
        formatter.write_text_once("key", "ignored a")

    with pushed(b):
        formatter.write_text_once("key", "b")
        with pushed(a):
            formatter.write_text_once("key", "b a")
        with pushed(b):
            formatter.write_text_once("key", "b b")

    with pushed(a):
        with pushed(b):
            formatter.write_text_once("key", "still ignored a b")

    assert formatter.getvalue() == "a\na b\na a\nb\nb a\nb b\n"


# AC5
def test_chain_transitions_and_formatter_isolation():
    from click.globals import get_context_chain

    first = click.HelpFormatter(width=80)
    second = click.HelpFormatter(width=80)
    ctx = make_context("ctx")
    assert get_context_chain() == ()

    first.write_text_once("key", "empty first")
    second.write_text_once("key", "empty second")

    with pushed(ctx):
        first.write_text_once("key", "context first")
        second.write_text_once("key", "context second")
        first.write_text_once("key", "ignored in context")

    first.write_text_once("key", "ignored in empty")
    second.write_text_once("key", "also ignored in empty")
    with pushed(ctx):
        first.write_text_once("key", "ignored after return")
        first.write_text_once("new", "new in context")

    assert first.getvalue() == "empty first\ncontext first\nnew in context\n"
    assert second.getvalue() == "empty second\ncontext second\n"


# AC5
def test_sequential_threads_share_records_for_identical_chains():
    from click.globals import get_context_chain

    formatter = click.HelpFormatter(width=80)
    ctx = make_context("shared")
    formatter.write_text_once("empty", "main empty")

    def worker():
        assert get_context_chain() == ()
        formatter.write_text_once("empty", "worker empty ignored")
        with pushed(ctx):
            assert get_context_chain()[0] is ctx
            formatter.write_text_once("shared", "worker shared ignored")
            formatter.write_text_once("worker", "worker new")
        assert get_context_chain() == ()

    with pushed(ctx):
        formatter.write_text_once("shared", "main shared")
        with ThreadPoolExecutor(max_workers=1) as executor:
            executor.submit(worker).result()
        formatter.write_text_once("worker", "main worker ignored")

    formatter.write_text_once("empty", "main empty ignored")
    assert formatter.getvalue() == "main empty\nmain shared\nworker new\n"


# AC6
def test_direct_write_text_does_not_consult_or_change_once_records():
    formatter = click.HelpFormatter(width=80)
    formatter.write_text("direct before")
    formatter.write_text_once("key", "once")
    formatter.write_text("direct after")
    formatter.write_text_once("key", "suppressed")
    formatter.write_text_once("direct before", "new key")
    formatter.write_text("direct after")

    assert formatter.getvalue() == (
        "direct before\nonce\ndirect after\nnew key\ndirect after\n"
    )


# AC7
def test_write_text_failure_propagates_and_does_not_record_key():
    error = ValueError()

    class FailingFormatter(click.HelpFormatter):
        def __init__(self):
            super().__init__(width=80)
            self.fail = True
            self.calls = []

        def write_text(self, text):
            self.calls.append(text)
            if self.fail:
                raise error
            super().write_text(text)

    formatter = FailingFormatter()
    with pytest.raises(ValueError) as exc_info:
        formatter.write_text_once("key", "failed")
    assert exc_info.value is error
    assert formatter.getvalue() == ""

    formatter.fail = False
    formatter.write_text_once("key", "retry")
    formatter.write_text_once("key", "ignored")

    formatter.fail = True
    with pytest.raises(ValueError) as exc_info:
        formatter.write_text_once("other", "failed again")
    assert exc_info.value is error

    formatter.fail = False
    formatter.write_text_once("key", "still ignored")
    formatter.write_text_once("other", "other")
    formatter.write_text_once("other", "also ignored")
    assert formatter.calls == ["failed", "retry", "failed again", "other"]
    assert formatter.getvalue() == "retry\nother\n"


# AC8
def test_help_command_uses_context_scoped_text():
    class HelpCommand(click.Command):
        def format_help(self, ctx, formatter):
            super().format_help(ctx, formatter)
            formatter.write_text_once("notice", "outer notice")
            formatter.write_text_once("notice", "ignored outer notice")
            with ctx.scope():
                formatter.write_text_once("notice", "inner notice")
                formatter.write_text_once("notice", "ignored inner notice")
            formatter.write_text_once("notice", "ignored after return")

    @click.command(cls=HelpCommand)
    def command():
        """A sample command."""

    result = CliRunner().invoke(command, ["--help"])
    assert result.exit_code == 0, result.output
    assert "Usage:" in result.output
    assert "A sample command." in result.output
    assert result.output.count("outer notice") == 1
    assert result.output.count("inner notice") == 1
    assert "ignored" not in result.output
