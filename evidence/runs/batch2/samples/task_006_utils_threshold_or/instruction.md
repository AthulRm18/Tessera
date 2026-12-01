# Scoped output budgets for CLI rendering

## Problem Description

Add a scoped, cumulative output budget for `echo`. A budget limits the total size of payloads emitted by `echo` calls in its execution context, including calls directed to different streams. Nested scopes enforce all active budgets.

Click exception diagnostics must remain reportable when a budget has been exhausted. In particular, `ClickException.show` must render without consuming or enforcing active budgets.

## Acceptance Criteria

- **AC1**: A budget scope starts with its specified allowance and is removed on normal or exceptional exit. Leaving an inner scope preserves the enclosing scope’s remaining allowance.
- **AC2**: Each `echo` call counts its final payload after existing message conversion, newline insertion, and applicable ANSI color handling. Count Unicode code points for text and bytes for binary payloads, regardless of the destination’s encoding.
- **AC3**: A successful call counts against every active budget, including when it writes to an explicit file, stdout, or stderr. A payload exactly equal to the remaining allowance is permitted. An empty payload consumes nothing.
- **AC4**: If a payload would exceed any active budget, the call raises `OutputLimitExceeded` without writing or flushing that call’s payload and without changing any active allowance. A later call that fits can still succeed.
- **AC5**: Existing `echo` behavior is retained outside budget scopes. If no default stream is available and `echo` returns without output, no budget is consumed. If conversion, writing, or flushing raises another exception, all allowances remain unchanged; already performed stream side effects need not be reversed.
- **AC6**: The base `ClickException.show` implementation neither enforces nor consumes active budgets. It retains its existing diagnostic formatting, stream selection, and error behavior. This includes reporting `OutputLimitExceeded` while a budget is exhausted.
- **AC7**: Budgets are local to the execution context. A copied context, including a newly created asynchronous task’s context, starts with the active budgets and remaining allowances of its source at the time of copying; subsequent consumption and scope changes in either context do not affect the other. A new thread without explicit context propagation starts without active budgets.
- **AC8**: Add tests covering nested limits, exact boundaries, rejected calls followed by successful calls, text and binary payloads, newline and color handling, multiple destinations, exception diagnostics, scope restoration, and execution-context isolation.
- **AC9**: The entire existing repository test suite must continue to pass without regression.

## Interface

### Symbols

- `click.utils.echo`
- `click.echo`
- `click.utils.output_budget`
- `click.output_budget`
- `click.exceptions.OutputLimitExceeded`
- `click.OutputLimitExceeded`
- `click.exceptions.ClickException.show`
- `click.ClickException.show`

### Contract Details

- `click.utils.output_budget(limit: int) -> typing.ContextManager[None]` returns a context manager whose entered value is `None`. `click.output_budget` is the same public API.
  - `limit` must be an integer other than `bool`. A different type raises `TypeError` with exactly `limit must be an integer`.
  - A negative integer raises `ValueError` with exactly `limit must be non-negative`.
  - Validation occurs when `output_budget` is called, before a scope is entered. Zero is valid.
- `click.exceptions.OutputLimitExceeded()` is a `ClickException` subclass. `click.OutputLimitExceeded` is the same class.
  - Its message and `str()` value are exactly `Output limit exceeded.`.
  - It uses the inherited Click exception exit code of `1`.
- `click.utils.echo(message: object = None, file: typing.IO[typing.Any] | None = None, nl: bool = True, err: bool = False, color: bool | None = None) -> None` retains its existing signature. `click.echo` remains its public alias.
  - Budget accounting applies to the payload that existing `echo` behavior would write. In particular, ANSI stripping applies to text according to the existing color rules; binary payloads retain their existing treatment.
  - A call that returns normally after writing counts the full payload length, even if a stream reports a short write. A zero-length call retains its existing flushing behavior without consuming allowance.
- `click.exceptions.ClickException.show(self, file: typing.IO[typing.Any] | None = None) -> None` retains its existing signature; `click.ClickException.show` refers to the same method.
  - With the standard English diagnostic formatting and an available destination, showing `OutputLimitExceeded` emits exactly `Error: Output limit exceeded.\n`. Existing localization behavior and explicit-file handling remain unchanged.
  - The exemption applies to the base `show` implementation; it does not change the behavior of independently overridden `show` methods.

## Compatibility & Out of Scope

- Direct stream writes and output APIs that do not call `echo` are not budgeted.
- This feature does not change `echo`’s parameters, encoding rules, color policy, or normal stream selection.
- Preserve Click’s startup import constraints: do not introduce eager top-level standard-library imports that expand the module’s import-time footprint.
- The entire existing repository test suite must continue to pass with zero regressions.