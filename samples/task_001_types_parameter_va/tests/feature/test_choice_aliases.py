# TEST_CODE
from __future__ import annotations

import enum

import click
import pytest
from click.testing import CliRunner


# AC1
def test_aliases_return_original_objects_and_capture_mapping():
    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    aliases = {"r": Color.RED, "b": Color.BLUE}
    choice = click.Choice((c for c in Color), aliases=aliases)
    aliases["r"] = Color.BLUE
    aliases["new"] = Color.RED

    assert choice.convert("r", None, None) is Color.RED
    assert choice.convert("b", None, None) is Color.BLUE
    assert choice.convert("RED", None, None) is Color.RED
    with pytest.raises(click.BadParameter):
        choice.convert("new", None, None)


# AC1
def test_equal_target_resolves_to_first_original_choice():
    class Label(str):
        pass

    first = Label("red")
    second = Label("red")
    target = Label("red")
    assert first == second == target
    assert first is not target

    choice = click.Choice([first, second], aliases={"r": target})
    assert choice.convert("r", None, None) is first
    assert choice.choices[1] is second


# AC2
def test_case_and_context_normalization_apply_to_aliases():
    choice = click.Choice(
        ["Red-Color", "Blue-Color"], False, aliases={"R-Shortcut": "Red-Color"}
    )
    ctx = click.Context(
        click.Command("cmd"), token_normalize_func=lambda value: value.replace("-", "_")
    )

    assert choice.convert("R_SHORTCUT", None, ctx) == "Red-Color"
    assert choice.convert("RED_COLOR", None, ctx) == "Red-Color"
    assert choice.convert("r-shortcut", None, None) == "Red-Color"
    with pytest.raises(click.BadParameter):
        choice.convert("R_SHORTCUT", None, None)


# AC2
def test_subclass_normalization_applies_to_all_values():
    class CompactChoice(click.Choice):
        def normalize_choice(self, choice, ctx):
            value = super().normalize_choice(choice, ctx)
            return value.replace("-", "").replace("_", "")

    choice = CompactChoice(["red-color", "blue"], aliases={"r-short": "red-color"})
    assert choice.convert("r_short", None, None) == "red-color"
    assert choice.convert("red_color", None, None) == "red-color"
    assert choice.convert("blue", None, None) == "blue"


# AC3
def test_invalid_alias_configuration_and_validation_order():
    with pytest.raises(TypeError, match="^aliases must be a mapping$"):
        click.Choice(["red"], aliases=[("r", "red")])
    with pytest.raises(TypeError, match="^aliases must be a mapping$"):
        click.Choice(["red"], aliases="red")
    with pytest.raises(TypeError, match="^alias keys must be strings$"):
        click.Choice(["red"], aliases={"bad": "missing", 1: "red"})
    with pytest.raises(ValueError, match="^alias target is not a choice$"):
        click.Choice(["red"], aliases={"r": "missing"})
    with pytest.raises(TypeError):
        click.Choice(["red"], True, {"r": "red"})


# AC4
def test_alias_collisions_are_checked_before_any_result():
    alias_collision = click.Choice(
        ["red", "blue"], False, aliases={"R": "red", "r": "blue"}
    )
    canonical_collision = click.Choice(
        ["red", "blue"], False, aliases={"BLUE": "red"}
    )

    for choice in (alias_collision, canonical_collision):
        for value in ("red", "unknown"):
            with pytest.raises(ValueError, match="^normalized alias collision$"):
                choice.convert(value, None, None)

    same_target = click.Choice(
        ["red", "blue"], False, aliases={"RED": "red", "Red": "red"}
    )
    assert same_target.convert("red", None, None) == "red"
    assert same_target.convert("blue", None, None) == "blue"


# AC4
def test_collision_checks_every_canonical_choice():
    choice = click.Choice(["red", "RED"], False, aliases={"Red": "red"})
    with pytest.raises(ValueError, match="^normalized alias collision$"):
        choice.convert("red", None, None)

    canonical_only_collision = click.Choice(
        ["red", "RED"], False, aliases={"shortcut": "red"}
    )
    assert canonical_only_collision.convert("red", None, None) == "red"
    assert canonical_only_collision.convert("shortcut", None, None) == "red"


# AC4
def test_context_collisions_are_rechecked_on_each_conversion():
    choice = click.Choice(["red", "blue"], aliases={"r-ed": "blue"})
    plain = click.Context(click.Command("plain"))
    compact = click.Context(
        click.Command("compact"), token_normalize_func=lambda value: value.replace("-", "")
    )

    assert choice.convert("r-ed", None, plain) == "blue"
    with pytest.raises(ValueError, match="^normalized alias collision$"):
        choice.convert("blue", None, compact)
    assert choice.convert("r-ed", None, plain) == "blue"

    alias_pair = click.Choice(
        ["red", "blue"], aliases={"r-ed": "red", "red": "blue"}
    )
    with pytest.raises(ValueError, match="^normalized alias collision$"):
        alias_pair.convert("red", None, compact)


# AC5
def test_no_aliases_preserve_canonical_collision_and_errors():
    choices = ["red", "RED", "blue"]
    explicit_none = click.Choice(choices, False, aliases=None)
    empty = click.Choice(choices, False, aliases={})
    omitted = click.Choice(choices, False)

    for choice in (explicit_none, empty, omitted):
        assert choice.convert("ReD", None, None) == "red"
        assert choice.convert("BLUE", None, None) == "blue"
        with pytest.raises(click.BadParameter) as exc:
            choice.convert("missing", None, None)
        assert exc.value.message == "'missing' is not one of 'red', 'red', 'blue'."


# AC6
def test_help_completion_introspection_repr_and_errors_hide_aliases():
    aliased = click.Choice(["red", "blue"], aliases={"shortcut": "red"})
    plain = click.Choice(["red", "blue"])
    param = click.Option(["--color"], type=aliased)
    ctx = click.Context(click.Command("cmd"))

    assert aliased.choices == plain.choices
    assert aliased.to_info_dict() == plain.to_info_dict()
    assert repr(aliased) == repr(plain) == "Choice(['red', 'blue'])"
    assert aliased.get_metavar(param, ctx) == plain.get_metavar(param, ctx)
    assert aliased.get_missing_message(param, ctx) == plain.get_missing_message(param, ctx)
    assert [item.value for item in aliased.shell_complete(ctx, param, "")] == [
        "red",
        "blue",
    ]
    assert aliased.shell_complete(ctx, param, "shortcut") == []

    with pytest.raises(click.BadParameter) as exc:
        aliased.convert("missing", param, ctx)
    assert exc.value.message == "'missing' is not one of 'red', 'blue'."

    @click.command()
    @click.option("--color", type=aliased)
    def command(color):
        click.echo(color)

    runner = CliRunner()
    help_result = runner.invoke(command, ["--help"])
    assert help_result.exit_code == 0
    assert "[red|blue]" in help_result.output
    assert "shortcut" not in help_result.output

    result = runner.invoke(command, ["--color", "shortcut"])
    assert result.exit_code == 0
    assert result.output == "red\n"


# AC7
def test_single_consumption_and_single_choice_error():
    seen = []

    def choices():
        for value in ("red",):
            seen.append(value)
            yield value

    choice = click.Choice(choices(), aliases={"r": "red"})
    assert seen == ["red"]
    assert choice.convert("r", None, None) == "red"
    assert choice.convert("red", None, None) == "red"
    assert seen == ["red"]
    with pytest.raises(click.BadParameter) as exc:
        choice.convert("missing", None, None)
    assert exc.value.message == "'missing' is not 'red'."
