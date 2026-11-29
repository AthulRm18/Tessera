# Aliases for choice values

## Problem Description

Extend `click.Choice` in `src/click/types.py` to accept alternate string tokens for canonical choices. An alias must convert to the corresponding original choice object, using the same normalization rules as canonical choice tokens.

Aliases are input-only: help, error listings, introspection, and shell completion continue to present canonical choices.

## Acceptance Criteria

- **AC1**: `Choice` accepts an optional keyword-only `aliases` mapping. Omitting it or passing `None` provides no aliases.
- **AC2**: Converting an alias returns the corresponding object from `choices`, not the alias string or merely an equal target object. This works for string choices and supported non-string choices, including enums.
- **AC3**: Alias tokens, canonical choices, and input values use `normalize_choice`, including subclass overrides, context token normalization, and case sensitivity. Conversion works when `param` and `ctx` are `None`.
- **AC4**: Construction rejects a non-string alias key or an alias target that is not equal to a member of `choices`, with the exceptions specified below. Alias targets equal to multiple choice objects resolve to the first equal object in `choices`.
- **AC5**: If a normalized input matches tokens associated with more than one unequal canonical choice, conversion raises `BadParameter` with the ambiguity message specified below. This includes collisions between canonical choices, between aliases, and between an alias and a canonical choice. Multiple matching tokens associated with equal choices are not ambiguous.
- **AC6**: An unmatched input retains the existing invalid-choice behavior. Help, missing-value messages, invalid-choice listings, introspection, and shell completion include only canonical choices, using their existing formatting and normalization behavior.
- **AC7**: The choice iterable is still consumed only once. Later changes to the supplied aliases mapping do not change the constructed `Choice` instance.
- **AC8**: Add tests covering construction validation, canonical and alias conversion, non-string choices, case and context normalization, overridden normalization, collisions, canonical-only presentation, and mapping mutation. The entire existing repository test suite must continue to pass without regression.

## Interface

### Symbols

- `Choice`
- `Choice.__init__`
- `Choice.convert`
- `Choice.normalize_choice`
- `Choice.get_metavar`
- `Choice.get_missing_message`
- `Choice.get_invalid_choice_message`
- `Choice.shell_complete`
- `Choice.to_info_dict`

### Contract Details

`Choice` remains generic in its canonical choice value type `_ValueT_co`.

- `Choice.__init__(self, choices: collections.abc.Iterable[_ValueT_co], case_sensitive: bool = True, *, aliases: collections.abc.Mapping[str, _ValueT_co] | None = None) -> None`
  - Each mapping key is an alternate input token; each value identifies a canonical choice by equality.
  - A non-string key raises `TypeError` with the exact message `Alias keys must be strings.`.
  - A target unequal to every choice raises `ValueError` with the exact message `Alias target is not in choices.`.
  - Collisions between normalized tokens are evaluated during conversion, using that conversion's context; they do not themselves cause construction to fail.
- `Choice.convert(self, value: typing.Any, param: Parameter | None, ctx: Context | None) -> _ValueT_co`
  - Returns the canonical choice object for an unambiguous match.
  - For an ambiguous match, raises `click.BadParameter` with message `"{value!r} is ambiguous."`, where `{value!r}` is the input value's Python representation. Preserve the supplied `param` and `ctx` on the parameter error so Click formats it normally.
  - For no match, retains the existing `BadParameter` message and formatting.
- `Choice.normalize_choice(self, choice: object, ctx: Context | None) -> str` retains its existing signature and behavior. It is also applied to alias tokens.
- `Choice.get_metavar(self, param: Parameter, ctx: Context) -> str | None`
- `Choice.get_missing_message(self, param: Parameter, ctx: Context | None) -> str`
- `Choice.get_invalid_choice_message(self, value: typing.Any, ctx: Context | None) -> str`
- `Choice.shell_complete(self, ctx: Context, param: Parameter, incomplete: str) -> list[CompletionItem]`
- `Choice.to_info_dict(self) -> ChoiceInfoDict[_ValueT_co]`

The last five methods retain their existing output formats and expose no alias entries.

## Compatibility & Out of Scope

- Existing positional arguments, generic typing, canonical choice representation, and public normalization overrides remain supported.
- This task does not add aliases to help or completion, change other parameter types, or expand the set of supported choice object types.
- Preserve Click's startup import constraints; do not introduce eager top-level standard-library imports that regress startup behavior.
- The entire existing repository test suite must continue to pass with zero regressions.