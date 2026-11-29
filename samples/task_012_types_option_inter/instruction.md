# Scoped Choice Availability

## Problem Description

Add an execution-context scope that temporarily restricts a specific `Choice` instance to a subset of its original choices. The restriction must apply consistently across conversion, help and metavar generation, error messages, and shell completion.

Scopes for the same instance intersect. Scope exit restores the previous availability, including when the scope exits because of an exception. Restrictions must not affect other `Choice` instances or leak between independent execution contexts.

## Acceptance Criteria

- **AC1**: `click.globals.choice_availability` creates a synchronous context manager for one `Choice` instance. While active, its effective choices are the intersection of its original choices and every active availability scope for that instance.
- **AC2**: Scope entry validates every supplied allowed value against the original choices. Validation is independent of currently active restrictions and does not use choice normalization. An invalid entry fails without changing availability.
- **AC3**: Effective choices retain original choice order. Duplicate allowed values have no additional effect. An empty effective set is permitted.
- **AC4**: Conversion accepts only effective choices, using the existing normalization behavior, including case sensitivity, context token normalization, enum handling, and overrides of `normalize_choice`. A successful conversion returns the original choice object.
- **AC5**: Metavars, missing-choice messages, invalid-choice messages, and shell completion reflect only effective choices. Existing formatting and completion matching behavior remain unchanged apart from the restricted choice set.
- **AC6**: Nested scopes restore the immediately preceding availability on exit, including exceptional exit. Scopes for distinct `Choice` instances do not affect each other.
- **AC7**: Availability follows Python execution-context propagation: a newly copied context inherits the active restrictions at the time of copying, and subsequent changes in either context do not alter the other. Independent asynchronous tasks and threads must not leak later scope changes into one another.
- **AC8**: The original `choices` attribute, representation, and `to_info_dict` metadata remain unchanged by a scope. Outside scopes, existing behavior remains unchanged.
- **AC9**: Tests cover nested and empty intersections, failed entry, exceptional exit, distinct instances, context isolation, normalization, help and messages, and completion.
- **AC10**: The entire existing repository test suite continues to pass without regression. Preserve existing startup import constraints, including avoiding new eager top-level standard-library imports at module import time.

## Interface

### Symbols

- `click.globals.choice_availability`
- `click.types.Choice`
- `click.types.Choice.choices`
- `click.types.Choice.case_sensitive`
- `click.types.Choice.normalize_choice`
- `click.types.Choice.convert`
- `click.types.Choice.get_metavar`
- `click.types.Choice.get_missing_message`
- `click.types.Choice.get_invalid_choice_message`
- `click.types.Choice.shell_complete`
- `click.types.Choice.to_info_dict`

### Contract Details

Types below use `T` for the choice value type. `Iterable` and `AbstractContextManager` have their standard Python meanings. `Context`, `Parameter`, `CompletionItem`, and `ChoiceInfoDict` are the existing Click types.

- `choice_availability(choice: Choice[T], allowed: Iterable[T]) -> AbstractContextManager[None]`
  - The function is public from `click.globals`; no top-level `click` re-export is required.
  - Entering the context consumes `allowed` once and yields `None`. Each supplied value must compare equal to an element of `choice.choices`; string normalization and case folding are not used for this validation.
  - A value outside the original choices raises `ValueError` with the exact message `choice_availability: allowed value is not an original choice`.
  - A `choice` that is not a `Choice` instance raises `TypeError` with the exact message `choice_availability: choice must be a Choice instance`.
  - Exceptions raised by iteration or equality comparisons propagate unchanged. Any failed entry leaves availability unchanged.
  - Use a separate context manager instance for each scope; concurrent or repeated entry of the same manager instance is not part of this contract.

- `Choice(choices: Iterable[T], case_sensitive: bool = True) -> Choice[T]`
  - Construction and existing choice storage behavior are unchanged.
  - `choices: tuple[T, ...]` remains the original stored tuple. `case_sensitive: bool` remains unchanged by scopes.

- `Choice.normalize_choice(self, choice: object, ctx: Context | None) -> str`
  - Its existing behavior and subclass override contract remain unchanged. Effective choices are normalized through this method as before.

- `Choice.convert(self, value: Any, param: Parameter | None, ctx: Context | None) -> T`
  - Only effective choices may match. If none match, the existing `BadParameter` path is used, with the restricted invalid-choice message.
  - Both `param` and `ctx` may be `None`, as in the existing API.

- `Choice.get_metavar(self, param: Parameter, ctx: Context) -> str | None`
  - Existing brackets and separators apply to effective choices: options and optional arguments use `[choice|choice]`; required arguments use `{choice|choice}`.
  - When an option hides choices, the existing type-name metavar behavior uses only effective choices.
  - An empty effective set produces `[]` or `{}`, according to the existing bracket rule.

- `Choice.get_missing_message(self, param: Parameter, ctx: Context | None) -> str`
  - The existing localized `Choose from:\n\t{choices}` format lists only normalized effective choices, separated by `,\n\t`. An empty set leaves the list empty.

- `Choice.get_invalid_choice_message(self, value: Any, ctx: Context | None) -> str`
  - The existing localized singular/plural format lists only normalized effective choices, represented with `repr` and separated by `, `. Plural selection uses the number of effective choices.
  - In English, one effective choice produces `{value!r} is not {choice}.`; zero or multiple effective choices produce `{value!r} is not one of {choices}.` For zero choices, the list portion is empty.

- `Choice.shell_complete(self, ctx: Context, param: Parameter, incomplete: str) -> list[CompletionItem]`
  - Completion values come only from effective choices, in original choice order, with existing normalization and prefix matching rules.

- `Choice.to_info_dict(self) -> ChoiceInfoDict[T]`
  - Its `choices` and `case_sensitive` entries continue to describe the original instance, not the active restriction.

## Compatibility & Out of Scope

- Availability is associated with the identity of a `Choice` instance, not with equality between instances.
- Direct mutation or reassignment of a `Choice` instance’s `choices` during an active scope is outside this contract.
- Existing behavior for custom subclasses that replace conversion, metavar, message, or completion methods is not redefined; subclasses that override `normalize_choice` remain supported.
- No changes to unrelated parameter types or to Click’s context propagation rules are required.
- The entire existing repository test suite must continue to pass with zero regressions.