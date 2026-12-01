# Limit invalid custom-type prompt attempts

## Problem Description

Add an optional limit to conversion failures in `click.prompt`. Callers should be able to stop prompting after a specified number of rejected values while retaining the existing error display and abort behavior.

The limit applies both to direct calls and to calls made from a decorated command callback. By default, retries remain unlimited.

## Acceptance Criteria

- **AC1**: `prompt` accepts the keyword-only `max_invalid_attempts` parameter. Its default, `None`, preserves existing unlimited conversion retries.
- **AC2**: When conversion raises `UsageError`, display the usual conversion error and count one failure. This applies to custom parameter types, built-in types, and an explicit `value_proc`.
- **AC3**: For a positive limit, raise `click.Abort` immediately after displaying the error for the failure that reaches the limit. Do not request another value.
- **AC4**: Count failures cumulatively for one `prompt` call. A successful conversion followed by a confirmation mismatch does not reset the count, and the mismatch itself does not count as a conversion failure.
- **AC5**: Reject a non-positive limit with the specified `ValueError` before displaying or requesting any prompt input.
- **AC6**: Preserve existing handling of empty input, defaults, confirmation, hidden input, output streams, interrupts, and exceptions other than conversion `UsageError`. A rejected default counts as a conversion failure.
- **AC7**: The limit works when `prompt` is called directly and when it is called from a decorated command callback. An uncaught `Abort` in a command follows Click’s existing command-level abort handling.
- **AC8**: Add tests covering unlimited retries, the failure boundary, successful conversion before the boundary, cumulative failures across confirmation mismatches, invalid limits, custom types, `value_proc`, hidden input, and a decorated command callback.

## Interface

### Symbols

- `prompt`

### Contract Details

`click.prompt` and `click.termui.prompt` refer to the extended public function. Its existing positional parameters remain positional-or-keyword, in this order:

| Parameter | Type | Default |
|---|---|---|
| `text` | `str` | required |
| `default` | `V \| str \| None` | `None` |
| `hide_input` | `bool` | `False` |
| `confirmation_prompt` | `bool \| str` | `False` |
| `type` | `ParamType[V, str] \| type[V] \| None` | `None` |
| `value_proc` | `t.Callable[[str], V] \| None` | `None` |
| `prompt_suffix` | `str` | `": "` |
| `show_default` | `bool \| str` | `True` |
| `err` | `bool` | `False` |
| `show_choices` | `bool` | `True` |

The new parameter follows these parameters:

| Parameter | Kind | Type | Default |
|---|---|---|---|
| `max_invalid_attempts` | keyword-only | `int \| None` | `None` |

The implementation signature returns `V`. The existing overloads retain their return types and gain the same keyword-only parameter:

- The string overload uses `default: str | None = None`, `type: None = None`, and `value_proc: None = None`; it returns `str`.
- The generic overload uses the parameter types and defaults in the table above; it returns `V`.

For a non-positive `max_invalid_attempts`, raise `ValueError` with the exact message `max_invalid_attempts must be greater than 0`.

Each caught conversion `UsageError` retains the existing localized error format, `Error: {message}`, followed by a newline. The existing hidden-input masking and `err` stream selection apply, including on the final failure. After that error, the limit raises `click.Abort` without adding a new prompt-specific message. Normal command-level handling of an uncaught abort remains unchanged.

Document the new parameter and its failure-counting behavior in the public `prompt` documentation.

## Compatibility & Out of Scope

- This feature limits conversion failures, not confirmation mismatches or empty-input retries that do not invoke conversion.
- No new limit is added to declarative option prompting, `confirm`, or other prompt APIs.
- Behavior for values outside the annotated `int | None` parameter type is not specified by this task.
- Preserve existing startup and module-import behavior; do not introduce eager top-level standard-library imports that violate repository startup import constraints.
- The entire existing repository test suite must continue to pass with zero regressions.