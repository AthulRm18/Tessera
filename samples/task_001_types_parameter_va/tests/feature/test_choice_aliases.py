# TEST_CODE
from __future__ import annotations

import enum
import inspect

import click
import pytest
from click.testing import CliRunner


def require_aliases() -> None:
    assert "aliases" in inspect.signature(click.Choice.__init__).parameters


# AC1
def test_aliases_are_optional_and_keyword_only() -> None:
    require_aliases()
    signature = inspect.signature(click.Choice.__init__)
    aliases_param = signature.parameters["aliases"]
    assert aliases_param.kind is inspect.Parameter.KEYWORD_ONLY
    assert aliases_param.default is None

    for choice in (click.Choice(["red"]), click.Choice(["red"], aliases=None)):
        assert choice.convert("red", None, None) == "red"
        with pytest.raises(click.BadParameter) as exc:
            choice.convert("r", None, None)
        assert str(exc.value) == "'r' is not 'red'."

    assert click.Choice(["red"], False, aliases={"r": "red"}).convert(
        "R", None, None
    ) == "red"
    with pytest.raises(TypeError):
        click.Choice(["red"], True, {"r": "red"})


# AC2
def test_alias_returns_original_string_and_non_string_objects() -> None:
    require_aliases()

    class Text(str):
        pass

    original = Text("red")
    equal_target = Text("red")
    assert equal_target == original and equal_target is not original
    choice = click.Choice([original], aliases={"r": equal_target})
    assert choice.convert("r", None, None) is original
    assert choice.convert("red", None, None) is original

    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    colors = click.Choice(Color, aliases={"r": Color.RED})
    assert colors.convert("r", None, None) is Color.RED
    assert colors.convert("BLUE", None, None) is Color.BLUE
    assert colors.convert(Color.RED, None, None) is Color.RED

    numbers = click.Choice([1, 2], aliases={"one": 1})
    assert numbers.convert("one", None, None) == 1
    assert numbers.convert("2", None, None) == 2


# AC3
def test_aliases_use_case_and_context_normalization() -> None:
    require_aliases()

    choice = click.Choice(
        ["Dark-Blue", "Light-Green"],
        case_sensitive=False,
        aliases={"Deep_Water": "Dark-Blue"},
    )
    ctx = click.Context(
        click.Command("test"), token_normalize_func=lambda value: value.replace("_", "-")
    )

    assert choice.convert("DEEP-WATER", None, ctx) == "Dark-Blue"
    assert choice.convert("dark_blue", None, ctx) == "Dark-Blue"
    assert choice.convert("deep_water", None, None) == "Dark-Blue"
    with pytest.raises(click.BadParameter):
        choice.convert("deep-water", None, None)

    sensitive = click.Choice(["Red"], aliases={"R": "Red"})
    assert sensitive.convert("R", None, None) == "Red"
    with pytest.raises(click.BadParameter):
        sensitive.convert("r", None, None)


# AC3
def test_subclass_normalization_applies_to_all_tokens() -> None:
    require_aliases()

    class CompactChoice(click.Choice[str]):
        def normalize_choice(self, choice: object, ctx: click.Context | None) -> str:
            value = super().normalize_choice(choice, ctx)
            return value.replace("-", "").replace("_", "").casefold()

    choice = CompactChoice(["Red-Apple", "Pear"], aliases={"R_A": "Red-Apple"})
    assert choice.convert("r-a", None, None) == "Red-Apple"
    assert choice.convert("RED_APPLE", None, None) == "Red-Apple"
    assert choice.convert("PEAR", None, None) == "Pear"

    ambiguous = CompactChoice(["Red-Apple", "Pear"], aliases={"red_apple": "Pear"})
    with pytest.raises(click.BadParameter) as exc:
        ambiguous.convert("REDAPPLE", None, None)
    assert str(exc.value) == "'REDAPPLE' is ambiguous."


# AC4
def test_construction_validation_and_first_equal_target() -> None:
    require_aliases()

    with pytest.raises(TypeError) as exc:
        click.Choice(["red"], aliases={1: "red"})
    assert str(exc.value) == "Alias keys must be strings."

    with pytest.raises(ValueError) as exc:
        click.Choice(["red"], aliases={"r": "blue"})
    assert str(exc.value) == "Alias target is not in choices."

    with pytest.raises(ValueError) as exc:
        click.Choice([], aliases={"r": "red"})
    assert str(exc.value) == "Alias target is not in choices."

    class Text(str):
        pass

    first, second, target = Text("red"), Text("red"), Text("red")
    choice = click.Choice([first, second], aliases={"r": target})
    assert choice.convert("r", None, None) is first
    assert choice.convert("red", None, None) is first


# AC5
@pytest.mark.parametrize(
    ("choices", "aliases", "value"),
    [
        (["Red", "RED"], {}, "red"),
        (["red", "blue"], {"X": "red", "x": "blue"}, "x"),
        (["red", "blue"], {"RED": "blue"}, "red"),
    ],
)
def test_unequal_token_collisions_are_ambiguous(
    choices: list[str], aliases: dict[str, str], value: str
) -> None:
    require_aliases()

    choice = click.Choice(choices, case_sensitive=False, aliases=aliases)
    param = click.Option(["--color"], type=choice)
    ctx = click.Context(click.Command("test"))
    with pytest.raises(click.BadParameter) as exc:
        choice.convert(value, param, ctx)

    assert str(exc.value) == f"{value!r} is ambiguous."
    assert exc.value.param is param
    assert exc.value.ctx is ctx


# AC5
def test_collisions_are_context_dependent_and_equal_matches_are_safe() -> None:
    require_aliases()

    choice = click.Choice(["red", "blue"], aliases={"a_b": "red", "a-b": "blue"})
    assert choice.convert("a_b", None, None) == "red"
    ctx = click.Context(
        click.Command("test"), token_normalize_func=lambda value: value.replace("_", "-")
    )
    with pytest.raises(click.BadParameter) as exc:
        choice.convert("a_b", None, ctx)
    assert str(exc.value) == "'a_b' is ambiguous."

    same = click.Choice(
        ["red", "blue"], case_sensitive=False, aliases={"RED": "red", "R": "red"}
    )
    assert same.convert("red", None, None) == "red"
    assert same.convert("r", None, None) == "red"


# AC5
def test_ambiguous_cli_error_uses_parameter_formatting() -> None:
    require_aliases()

    @click.command()
    @click.option(
        "--color",
        type=click.Choice(["red", "blue"], aliases={"red": "blue"}),
    )
    def command(color: str) -> None:
        click.echo(color)

    result = CliRunner().invoke(command, ["--color", "red"])
    assert result.exit_code == 2
    assert "Error: Invalid value for '--color': 'red' is ambiguous." in result.output


# AC6
def test_canonical_only_presentation_and_invalid_messages() -> None:
    require_aliases()

    choice = click.Choice(
        ["Red", "Blue"], case_sensitive=False, aliases={"azure": "Blue"}
    )
    plain = click.Choice(["Red", "Blue"], case_sensitive=False)
    param = click.Option(["--color"], type=choice)
    ctx = click.Context(click.Command("test"))

    assert choice.get_metavar(param, ctx) == "[red|blue]"
    assert choice.get_missing_message(param, ctx) == "Choose from:\n\tred,\n\tblue"
    assert choice.get_invalid_choice_message("bad", ctx) == (
        "'bad' is not one of 'red', 'blue'."
    )
    with pytest.raises(click.BadParameter) as exc:
        choice.convert("bad", param, ctx)
    assert str(exc.value) == "'bad' is not one of 'red', 'blue'."
    assert exc.value.param is param and exc.value.ctx is ctx

    assert choice.to_info_dict() == plain.to_info_dict()
    assert choice.to_info_dict()["choices"] == ("Red", "Blue")
    assert repr(choice) == "Choice(['Red', 'Blue'])"
    assert [item.value for item in choice.shell_complete(ctx, param, "")] == [
        "red",
        "blue",
    ]
    assert choice.shell_complete(ctx, param, "a") == []


# AC6
def test_cli_help_missing_invalid_and_alias_input() -> None:
    require_aliases()

    @click.command()
    @click.option(
        "--color",
        required=True,
        type=click.Choice(["red", "blue"], aliases={"azure": "blue"}),
    )
    def command(color: str) -> None:
        click.echo(f"selected={color}")

    runner = CliRunner()
    help_result = runner.invoke(command, ["--help"])
    assert help_result.exit_code == 0
    assert "[red|blue]" in help_result.output
    assert "azure" not in help_result.output

    missing = runner.invoke(command, [])
    assert missing.exit_code == 2
    assert "Choose from:" in missing.output
    assert "red" in missing.output and "blue" in missing.output
    assert "azure" not in missing.output

    invalid = runner.invoke(command, ["--color", "bad"])
    assert invalid.exit_code == 2
    assert "'bad' is not one of 'red', 'blue'." in invalid.output
    assert "azure" not in invalid.output

    valid = runner.invoke(command, ["--color", "azure"])
    assert valid.exit_code == 0
    assert valid.output == "selected=blue\n"


# AC7
def test_iterable_consumed_once_and_alias_mapping_snapshotted() -> None:
    require_aliases()

    iterations = 0

    def choices():
        nonlocal iterations
        iterations += 1
        yield "red"
        yield "blue"

    aliases = {"r": "red"}
    choice = click.Choice(choices(), aliases=aliases)
    assert iterations == 1

    aliases["r"] = "blue"
    aliases["b"] = "blue"
    assert choice.convert("r", None, None) == "red"
    with pytest.raises(click.BadParameter):
        choice.convert("b", None, None)

    aliases.clear()
    assert choice.convert("r", None, None) == "red"
    assert choice.convert("blue", None, None) == "blue"
    assert iterations == 1


# AC8
def test_context_normalization_keeps_presentation_canonical() -> None:
    require_aliases()

    choice = click.Choice(["Red_Apple", "Blue_Berry"], aliases={"fruit": "Red_Apple"})
    ctx = click.Context(
        click.Command("test"), token_normalize_func=lambda value: value.replace("_", "-")
    )
    param = click.Option(["--fruit"], type=choice)

    assert choice.convert("fruit", param, ctx) == "Red_Apple"
    assert choice.convert("Red-Apple", param, ctx) == "Red_Apple"
    assert choice.get_metavar(param, ctx) == "[Red-Apple|Blue-Berry]"
    assert choice.get_missing_message(param, ctx) == (
        "Choose from:\n\tRed-Apple,\n\tBlue-Berry"
    )
    assert [item.value for item in choice.shell_complete(ctx, param, "Red")] == [
        "Red-Apple"
    ]
    assert choice.shell_complete(ctx, param, "fruit") == []
