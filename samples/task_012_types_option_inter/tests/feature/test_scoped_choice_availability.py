# TEST_CODE
from __future__ import annotations

import asyncio
import contextvars
import enum
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import click
import pytest
from click.testing import CliRunner


# AC1
def test_scope_intersects_and_yields_none():
    from click.globals import choice_availability

    choice = click.Choice(["red", "green", "blue"])
    with choice_availability(choice, ["blue", "green"]) as result:
        assert result is None
        assert choice.convert("green", None, None) == "green"
        with choice_availability(choice, ["red", "green"]):
            assert choice.convert("green", None, None) == "green"
            with pytest.raises(click.BadParameter):
                choice.convert("blue", None, None)
        assert choice.convert("blue", None, None) == "blue"


# AC2
def test_entry_validation_is_original_exact_and_atomic():
    from click.globals import choice_availability

    choice = click.Choice(["Alpha", "Beta"], case_sensitive=False)
    consumed = []

    def allowed():
        for value in ("Beta", "Beta"):
            consumed.append(value)
            yield value

    with choice_availability(choice, ["Alpha"]):
        with choice_availability(choice, allowed()):
            assert consumed == ["Beta", "Beta"]
            with pytest.raises(click.BadParameter):
                choice.convert("Alpha", None, None)

        with pytest.raises(
            ValueError,
            match="^choice_availability: allowed value is not an original choice$",
        ):
            with choice_availability(choice, ["Alpha", "beta"]):
                pytest.fail("invalid scope entered")

        assert choice.convert("alpha", None, None) == "Alpha"
        with pytest.raises(click.BadParameter):
            choice.convert("beta", None, None)

    with pytest.raises(
        TypeError, match="^choice_availability: choice must be a Choice instance$"
    ):
        with choice_availability(object(), []):
            pass
    assert choice.convert("beta", None, None) == "Beta"


# AC2
def test_entry_propagates_iteration_and_equality_errors():
    from click.globals import choice_availability

    choice = click.Choice(["a", "b"])

    class EntryError(Exception):
        pass

    def broken():
        yield "a"
        raise EntryError("iteration")

    class BrokenEquality:
        def __eq__(self, other):
            raise EntryError("equality")

    with choice_availability(choice, ["a"]):
        with pytest.raises(EntryError, match="^iteration$"):
            with choice_availability(choice, broken()):
                pass
        with pytest.raises(EntryError, match="^equality$"):
            with choice_availability(choice, [BrokenEquality()]):
                pass
        assert choice.convert("a", None, None) == "a"
        with pytest.raises(click.BadParameter):
            choice.convert("b", None, None)


# AC3
def test_order_duplicates_and_empty_intersection():
    from click.globals import choice_availability

    choice = click.Choice(["first", "second", "third"])
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=choice)

    with choice_availability(choice, ["third", "first", "third"]):
        assert choice.get_metavar(option, ctx) == "[first|third]"
        assert [item.value for item in choice.shell_complete(ctx, option, "")] == [
            "first",
            "third",
        ]
        with choice_availability(choice, ["second"]):
            assert choice.get_metavar(option, ctx) == "[]"
            assert choice.shell_complete(ctx, option, "") == []
            with pytest.raises(click.BadParameter):
                choice.convert("first", None, None)
        assert choice.get_metavar(option, ctx) == "[first|third]"


# AC4
def test_conversion_normalization_enum_and_override():
    from click.globals import choice_availability

    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    choice = click.Choice(list(Color), case_sensitive=False)
    ctx = click.Context(
        click.Command("cmd"), token_normalize_func=lambda value: value.replace("-", "_")
    )
    with choice_availability(choice, [Color.RED]):
        assert choice.convert("red", None, ctx) is Color.RED
        assert choice.convert(Color.RED, None, None) is Color.RED
        with pytest.raises(click.BadParameter):
            choice.convert("blue", None, ctx)

    class DashChoice(click.Choice):
        def normalize_choice(self, choice, ctx):
            return super().normalize_choice(choice, ctx).replace("_", "-")

    custom = DashChoice(["HELLO_WORLD", "OTHER"], case_sensitive=False)
    with choice_availability(custom, ["HELLO_WORLD"]):
        assert custom.convert("hello-world", None, None) == "HELLO_WORLD"
        assert custom.convert("HELLO_WORLD", None, ctx) == "HELLO_WORLD"
        with pytest.raises(click.BadParameter):
            custom.convert("other", None, None)


# AC5
def test_metavars_messages_and_completion():
    from click.globals import choice_availability

    choice = click.Choice(["Alpha", "Alpine", "Beta"], case_sensitive=False)
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=choice)
    hidden = click.Option(["--hidden"], type=choice, show_choices=False)
    required = click.Argument(["value"], type=choice, required=True)
    optional = click.Argument(["value"], type=choice, required=False)

    with choice_availability(choice, ["Beta", "Alpha"]):
        assert choice.get_metavar(option, ctx) == "[alpha|beta]"
        assert choice.get_metavar(required, ctx) == "{alpha|beta}"
        assert choice.get_metavar(optional, ctx) == "[alpha|beta]"
        assert choice.get_metavar(hidden, ctx) == "[TEXT]"
        assert choice.get_missing_message(option, ctx) == "Choose from:\n\talpha,\n\tbeta"
        assert (
            choice.get_invalid_choice_message("x", ctx)
            == "'x' is not one of 'alpha', 'beta'."
        )
        assert [item.value for item in choice.shell_complete(ctx, option, "A")] == [
            "alpha"
        ]

    with choice_availability(choice, ["Beta"]):
        assert choice.get_invalid_choice_message("x", None) == "'x' is not 'beta'."
        assert choice.get_missing_message(option, None) == "Choose from:\n\tbeta"

    with choice_availability(choice, []):
        assert choice.get_metavar(option, ctx) == "[]"
        assert choice.get_metavar(required, ctx) == "{}"
        assert choice.get_metavar(hidden, ctx) == "[]"
        assert choice.get_missing_message(option, None) == "Choose from:\n\t"
        assert choice.get_invalid_choice_message("x", None) == "'x' is not one of ."
        assert choice.shell_complete(ctx, option, "") == []


# AC5
def test_cli_help_and_errors_use_scoped_choices():
    from click.globals import choice_availability

    choice = click.Choice(["red", "green", "blue"])

    @click.command()
    @click.option("--color", type=choice, required=True)
    def cli(color):
        click.echo(color)

    runner = CliRunner()
    with choice_availability(choice, ["green"]):
        help_result = runner.invoke(cli, ["--help"])
        assert help_result.exit_code == 0
        assert "--color [green]" in help_result.output
        assert "red|green|blue" not in help_result.output

        invalid = runner.invoke(cli, ["--color", "red"])
        assert invalid.exit_code != 0
        assert "'red' is not 'green'." in invalid.output

        missing = runner.invoke(cli, [])
        assert missing.exit_code != 0
        assert "Choose from:" in missing.output
        assert "green" in missing.output
        assert "red" not in missing.output

        assert runner.invoke(cli, ["--color", "green"]).output == "green\n"

    assert "[red|green|blue]" in runner.invoke(cli, ["--help"]).output


# AC6
def test_exceptional_exit_and_distinct_instances():
    from click.globals import choice_availability

    first = click.Choice(["a", "b"])
    second = click.Choice(["a", "b"])

    with choice_availability(first, ["a"]):
        with choice_availability(second, ["b"]):
            assert first.convert("a", None, None) == "a"
            assert second.convert("b", None, None) == "b"
            with pytest.raises(RuntimeError, match="^stop$"):
                with choice_availability(first, ["b"]):
                    with pytest.raises(click.BadParameter):
                        first.convert("a", None, None)
                    raise RuntimeError("stop")
            assert first.convert("a", None, None) == "a"
            with pytest.raises(click.BadParameter):
                second.convert("a", None, None)
        assert second.convert("a", None, None) == "a"
    assert first.convert("b", None, None) == "b"


# AC6
def test_unrelated_instance_uses_original_choices_with_active_scope():
    from click.globals import _effective_choices
    from click.globals import choice_availability

    scoped = click.Choice(["a", "b"])
    unrelated = click.Choice(["a", "b"])
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=unrelated)

    with choice_availability(scoped, ["a"]):
        assert _effective_choices(unrelated) is unrelated.choices
        assert unrelated.convert("b", None, None) == "b"
        assert unrelated.get_metavar(option, ctx) == "[a|b]"
        assert [item.value for item in unrelated.shell_complete(ctx, option, "")] == [
            "a",
            "b",
        ]

    assert _effective_choices(unrelated) is unrelated.choices
    assert unrelated.convert("a", None, None) == "a"


# AC7
def test_copied_context_inherits_snapshot_and_changes_are_independent():
    from click.globals import choice_availability

    choice = click.Choice(["a", "b", "c"])
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=choice)

    def metavar():
        return choice.get_metavar(option, ctx)

    with choice_availability(choice, ["a", "b"]):
        copied = contextvars.copy_context()
        assert copied.run(metavar) == "[a|b]"
        with choice_availability(choice, ["a"]):
            assert metavar() == "[a]"
            assert copied.run(metavar) == "[a|b]"

        def in_copy():
            with choice_availability(choice, ["b"]):
                assert metavar() == "[b]"

        copied.run(in_copy)
        assert metavar() == "[a|b]"
        assert copied.run(metavar) == "[a|b]"

    assert metavar() == "[a|b|c]"
    assert copied.run(metavar) == "[a|b]"


# AC7
def test_async_tasks_and_threads_do_not_leak_scopes():
    from click.globals import choice_availability

    choice = click.Choice(["a", "b", "c"])
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=choice)

    def metavar():
        return choice.get_metavar(option, ctx)

    async def run_tasks():
        ready = asyncio.Event()
        count = 0

        async def worker(value):
            nonlocal count
            assert metavar() == "[a|b]"
            with choice_availability(choice, [value]):
                count += 1
                if count == 2:
                    ready.set()
                await ready.wait()
                await asyncio.sleep(0)
                return metavar()

        with choice_availability(choice, ["a", "b"]):
            results = await asyncio.gather(worker("a"), worker("b"))
            assert metavar() == "[a|b]"
        return results

    assert asyncio.run(run_tasks()) == ["[a]", "[b]"]
    assert metavar() == "[a|b|c]"

    barrier = threading.Barrier(2)

    def thread_worker(value):
        assert metavar() == "[a|b|c]"
        with choice_availability(choice, [value]):
            barrier.wait(timeout=5)
            result = metavar()
            barrier.wait(timeout=5)
        assert metavar() == "[a|b|c]"
        return result

    with choice_availability(choice, ["a", "b"]):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(thread_worker, value) for value in ("a", "c")]
            assert [future.result(timeout=10) for future in futures] == ["[a]", "[c]"]
        assert metavar() == "[a|b]"
    assert metavar() == "[a|b|c]"


# AC8
def test_unscoped_choices_before_availability_variable_exists(monkeypatch):
    import click.globals as click_globals

    monkeypatch.delattr(click_globals, "_choice_availability_var", raising=False)
    choice = click.Choice(["a", "b"])
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=choice)

    assert click_globals._effective_choices(choice) is choice.choices
    assert choice.convert("b", None, None) == "b"
    assert choice.get_metavar(option, ctx) == "[a|b]"
    assert choice.get_invalid_choice_message("x", None) == "'x' is not one of 'a', 'b'."
    assert [item.value for item in choice.shell_complete(ctx, option, "")] == ["a", "b"]


# AC8
def test_original_metadata_and_representation_are_unchanged():
    from click.globals import choice_availability

    choice = click.Choice(iter(["A", "B"]), case_sensitive=False)
    choices = choice.choices
    representation = repr(choice)
    info = choice.to_info_dict()

    with choice_availability(choice, ["B"]):
        assert choice.choices is choices
        assert choice.choices == ("A", "B")
        assert choice.case_sensitive is False
        assert repr(choice) == representation
        assert choice.to_info_dict() == info
        assert choice.to_info_dict()["choices"] == ("A", "B")
        assert choice.convert("b", None, None) == "B"
    assert choice.convert("a", None, None) == "A"


# AC9
def test_nested_empty_scope_restores_all_observable_surfaces():
    from click.globals import choice_availability

    choice = click.Choice(["one", "two"])
    ctx = click.Context(click.Command("cmd"))
    option = click.Option(["--value"], type=choice)

    with choice_availability(choice, ["one"]):
        with choice_availability(choice, ["two"]):
            assert choice.get_metavar(option, ctx) == "[]"
            assert choice.get_missing_message(option, ctx) == "Choose from:\n\t"
            assert choice.shell_complete(ctx, option, "") == []
            with pytest.raises(click.BadParameter) as exc:
                choice.convert("one", option, ctx)
            assert exc.value.message == "'one' is not one of ."
        assert choice.get_metavar(option, ctx) == "[one]"
        assert choice.convert("one", option, ctx) == "one"
    assert choice.get_metavar(option, ctx) == "[one|two]"


# AC10
def test_import_remains_light_and_unscoped_cli_still_works():
    from click.globals import choice_availability

    script = """
import builtins
import sys

real_import = builtins.__import__
seen = []
def tracking_import(name, globals=None, locals=None, fromlist=(), level=0):
    if globals and globals.get("__name__", "").startswith("click") and level == 0:
        seen.append(name)
    return real_import(name, globals, locals, fromlist, level)
builtins.__import__ = tracking_import
import click
assert "contextvars" not in seen, seen
"""
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr

    choice = click.Choice(["a", "b"])

    @click.command()
    @click.argument("value", type=choice)
    def cli(value):
        click.echo(value)

    runner = CliRunner()
    assert runner.invoke(cli, ["a"]).output == "a\n"
    with choice_availability(choice, ["b"]):
        assert runner.invoke(cli, ["b"]).output == "b\n"
    assert runner.invoke(cli, ["a"]).output == "a\n"
