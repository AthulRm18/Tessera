# Bounded binary file reads

## Problem Description

Extend `click.open_file` with an optional cumulative byte limit for binary read streams. The limit must apply across successive read operations, including line-oriented access, and report violations through `click.exceptions.FileError`.

The feature must work with regular files, lazy opening, and `"-"` input while preserving existing stream ownership and context-manager behavior. Omitting the limit must preserve existing behavior.

## Acceptance Criteria

- **AC1**: When `max_read_bytes` is `None`, `open_file` behaves as before, including its existing modes, return behavior, lazy opening, atomic writes, and standard-stream handling.
- **AC2**: A nonnegative limit is accepted only for binary read-only mode. Invalid limits or modes are rejected before opening or accessing the requested file or standard stream.
- **AC3**: For a limited stream, bytes returned by `read`, `readline`, and `readinto` share one cumulative count. If an operation would deliver more than the remaining allowance, it raises `FileError` instead of returning partial data. A failing `readinto` leaves its destination unchanged.
- **AC4**: Exactly the limit may be delivered. A subsequent read that reaches EOF succeeds with the normal empty result; a zero-byte operation also succeeds unless a violation has already occurred. This includes a limit of zero.
- **AC5**: After a limit violation, every subsequent read operation on that stream raises the same `FileError`, including zero-byte operations. Seeking does not reset the cumulative count or clear a violation.
- **AC6**: Iteration and `readlines` enforce the same cumulative limit. Where the underlying stream supports `read1` or `readinto1`, those operations also enforce it. No failing operation returns partial data.
- **AC7**: The limit works with both eager and lazy opening and with `"-"` binary input. Leaving a context manager for `"-"`, including after an exception, does not close the underlying standard input.
- **AC8**: Preserve existing behavior for opening errors, stream capabilities, and ownership apart from the specified limit behavior. Document the new argument and its interaction with lazy opening and standard input.

## Interface

### Symbols

- `open_file`
- `FileError`

### Contract Details

- The public signature of `click.open_file` and `click.utils.open_file` is:

  `open_file(filename: str | os.PathLike[str], mode: str = "r", encoding: str | None = None, errors: str | None = "strict", lazy: bool = False, atomic: bool = False, *, max_read_bytes: int | None = None) -> t.IO[t.Any]`

  `max_read_bytes` is keyword-only. Existing positional arguments retain their meanings.

- A supplied limit must be an `int`, excluding `bool`, and must be nonnegative:
  - Any other non-`None` value raises `TypeError` with the exact message `max_read_bytes must be an integer or None`.
  - A negative integer raises `ValueError` with the exact message `max_read_bytes must be nonnegative`.
  - A valid non-`None` limit with a mode other than `"rb"` or `"br"` raises `ValueError` with the exact message `max_read_bytes requires binary read-only mode`.

  Validate in the order listed above. Other argument combinations, including `atomic=True`, retain their existing validation and behavior.

- A limited stream supports the following read interfaces, with the normal parameter names, defaults, and return types of binary file objects:
  - `read(size: int = -1) -> bytes`
  - `readline(size: int = -1) -> bytes`
  - `readinto(buffer: writable bytes-like object) -> int`
  - `readlines(hint: int = -1) -> list[bytes]`
  - `read1(size: int = -1) -> bytes` and `readinto1(buffer: writable bytes-like object) -> int`, where supported by the underlying stream.
  - Iteration yields binary lines and counts their bytes.

  Each operation counts the bytes it would return or place in the destination, not the requested size. `readlines` fails without returning a partial list if its result would exceed the remaining allowance. Normal size, hint, and EOF semantics otherwise apply. Unsupported underlying operations remain unsupported.

- A limit violation raises `click.exceptions.FileError` with the filename represented by `os.fspath(filename)` and the exact hint `Read limit of N bytes exceeded`, where `N` is the decimal limit. Its default-English message is `Could not open file {filename!r}: Read limit of N bytes exceeded`, where `filename` is the result of Click's existing filename formatting. Existing Click exception display and localization behavior remain unchanged; no new CLI output format is introduced.

- After a violation, subsequent read operations raise `FileError` with the same filename and hint, even after seeking or closing the stream. The underlying position after a failing operation is unspecified.

- Context management and explicit closing retain the existing ownership rules. In particular, context exit does not close borrowed standard input; explicit `close()` retains its existing meaning. For lazy regular files, existing early access checks and deferred opening behavior remain intact.

## Compatibility & Out of Scope

- The limit applies to reads through the returned stream's specified interfaces. Direct access through an independently obtained file descriptor or underlying stream is out of scope.
- Do not extend `click.File` or add a CLI option. Text reads, write limits, and read/write modes are out of scope.
- Preserve Click's startup import constraints; do not add eager top-level standard-library imports that increase the module's import footprint.
- The entire existing repository test suite must continue to pass with zero regressions.