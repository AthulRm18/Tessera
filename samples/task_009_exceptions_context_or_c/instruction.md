# Identify Chained Commands in Type Validation Errors

## Problem Description

Type conversion errors in a command chain do not identify which command failed. When `ParamType.fail` raises a `BadParameter` for a chained subcommand, its formatted message should include that command’s full context command path.

The change must preserve the existing parameter hint and validation message. It must not change errors from non-chain commands or `BadParameter` exceptions raised directly by application code.

## Acceptance Criteria

- **AC1**: Every `BadParameter` raised by `ParamType.fail` is classified as a type-validation error, including when `param` or `ctx` is `None`. The classification remains effective if Click attaches a parameter or context later.
- **AC2**: When a classified error has a context whose direct parent context belongs to a group with `chain=True`, `BadParameter.format_message()` prefixes the existing formatted message with the failing context’s full `command_path` followed by `: `.
- **AC3**: Errors from different subcommands in the same chain identify their respective failing commands. A chain nested beneath other commands uses the full context command path, including those ancestors.
- **AC4**: A classified error without a context, an error for the chain group’s own parameter, and an error whose direct parent is not a chain group retain their existing formatting.
- **AC5**: A `BadParameter` constructed and raised directly by application code retains its existing formatting, even if it has a chained-subcommand context or is raised during type conversion. Calling `ParamType.fail` is classified according to AC1, including when application code calls it.
- **AC6**: Existing hint selection, hint quoting and joining, validation messages, localization, exception status, and usage/help output remain unchanged apart from the specified prefix. Repeated calls to `format_message()` do not accumulate prefixes.
- **AC7**: Tests cover built-in and custom type failures, different commands in one chain, a nested chain path, missing context, later context attachment, non-chain commands, and directly raised `BadParameter` exceptions.

## Interface

### Symbols

- `BadParameter`
- `BadParameter.__init__`
- `BadParameter.format_message`
- `ParamType.fail`

### Contract Details

- `BadParameter.__init__(self, message: str, ctx: Context | None = None, param: Parameter | None = None, param_hint: Sequence[str] | str | None = None) -> None` retains its existing signature and defaults. Direct construction does not classify the exception as a type-validation error.
- `ParamType.fail(self, message: str, param: Parameter | None = None, ctx: Context | None = None) -> NoReturn` retains its existing signature and raises a `BadParameter` carrying the supplied message, parameter, and context. The resulting exception is classified as a type-validation error. No new public classification attribute is required.
- `BadParameter.format_message(self) -> str` retains its existing signature. For an eligible classified error, it returns `{command_path}: {existing_formatted_message}`. The path is the failing context’s `command_path`, evaluated when the message is formatted; eligibility is likewise determined from the current context.
- In the default English locale, an eligible error with command path `pipeline import`, parameter hint `'--count'`, and validation message `not a valid integer` formats exactly as `pipeline import: Invalid value for '--count': not a valid integer`. Without a parameter hint, the existing `Invalid value: {message}` form is preserved after the prefix.
- When Click displays an eligible error, its error line uses the existing `Error: {message}` format, with the prefixed formatted message substituted for `{message}`. Existing usage and help lines are unchanged.

## Compatibility & Out of Scope

- Only direct children of a chain-enabled group receive the prefix. An ancestor chain group alone does not make an otherwise non-chain child eligible.
- Other exception types, missing-parameter formatting, command parsing, and chain execution behavior are unchanged.
- Do not introduce new eager top-level standard-library imports that increase Click’s startup import footprint.
- The entire existing repository test suite must continue to pass with zero regressions.