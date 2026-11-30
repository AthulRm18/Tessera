# Limit prompt conversion attempts

## Problem Description

Callers of `click.prompt` cannot limit retries when a custom parameter type rejects input. Add an optional limit on failed conversions so interactive callers can stop prompting after a specified number of failures.

## Acceptance Criteria

- **AC1**: `prompt` accepts the keyword-only `max_attempts` argument. Its default, `None`, preserves unlimited conversion retries.
- **AC2**: With a positive limit, each conversion that raises `UsageError` counts as one failure. Display the existing conversion error for every failure, including the last allowed failure, then raise `click.Abort` without prompting again.
- **AC3**: Successful conversion returns normally when confirmation is not requested. With confirmation, a matching confirmation returns the converted result; a mismatch does not count as a conversion failure and retains the existing retry behavior. Conversion failures remain accumulated across confirmation mismatches.
- **AC4**: The limit applies both to custom parameter types and to an explicitly supplied `value_proc`. Defaults passed through conversion are subject to the same limit. Empty input that is reprompted without conversion does not count as a failure.
- **AC5**: Validate `max_attempts` before prompting or invoking conversion. Reject non-positive integers and non-integer values as specified below.
- **AC6**: Preserve existing error masking for hidden input, output stream selection, confirmation messages, and handling of interrupts, EOF, and exceptions other than conversion `UsageError`.
- **AC7**: Document the new argument and cover the limit, unlimited retries, confirmation mismatches, custom types, `value_proc`, defaults, validation, and hidden-input behavior with tests.

## Interface

### Symbols

- `prompt`

### Contract Details

The public function is available as `click.termui.prompt` and through the existing `click.prompt` export. Its overloads are:

- `prompt(text: str, default: str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: None = None, value_proc: None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True, *, max_attempts: int | None = None) -> str`
- `prompt(text: str, default: V | str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: ParamType[V, str] | type[V] | None = None, value_proc: t.Callable[[str], V] | None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True, *, max_attempts: int | None = None) -> V`

`V` is the existing return type variable. The runtime implementation has the second overload’s signature. Existing parameters retain their positional and keyword behavior.

- `max_attempts=None` imposes no limit. A positive integer sets the maximum number of conversion failures for one call.
- A non-positive integer raises `ValueError` with the exact message `max_attempts must be a positive integer or None`.
- A non-integer other than `None` raises `TypeError` with the exact message `max_attempts must be a positive integer or None`. Boolean values follow integer semantics: `True` is a limit of one and `False` is rejected as non-positive.
- Conversion failures are those `UsageError` exceptions currently handled by `prompt`. The existing localized error format is `Error: {message}`, followed by a newline; hidden input continues to be masked as before. The error is written to the existing selected stream.
- On reaching the limit, `prompt` raises `click.Abort()` after displaying that error. The exception has an empty string representation, and `prompt` emits no additional limit-specific message.
- Confirmation mismatches retain the existing localized message `Error: The two entered values do not match.`, followed by a newline. They neither increment nor reset the conversion-failure count.

## Compatibility & Out of Scope

- This change applies to direct calls to `prompt`; adding an attempt-limit option to decorators or automatically prompted command options is out of scope.
- Existing calls that omit `max_attempts` must retain their current behavior and output.
- The entire existing repository test suite must continue to pass with zero regressions.