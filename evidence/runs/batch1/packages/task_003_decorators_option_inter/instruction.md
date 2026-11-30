# Mutually exclusive command-line options

## Problem Description

Extend `click.option` so an option can declare other option parameter names with which its explicit command-line use is mutually exclusive. A declaration on either option is sufficient. Detect conflicts after parsing and report a usage error before invoking the command callback.

## Acceptance Criteria

- **AC1**: `option` accepts `exclusive_with` as specified below. Omitting it, passing `None`, or passing an empty sequence declares no conflicts.
- **AC2**: If both the decorated option and a named option are explicitly supplied on the command line, reject the invocation regardless of their command-line order or decorator order. A reciprocal declaration is not required.
- **AC3**: Values from defaults, default maps, environment variables, and prompts do not count as explicit command-line use. Explicit use counts regardless of the resulting value, including a false flag value or a value equal to the default.
- **AC4**: Resolve names against option parameter names in the same command context, not against option spellings. Support aliases, flags, repeated options, and options with `expose_value=False`.
- **AC5**: After successful parsing, report a conflict as the specified `UsageError` before invoking the command callback. If multiple declared pairs conflict, select the pair specified in the contract.
- **AC6**: Preserve normal parsing, option callbacks, help output, and invocation behavior when no conflict exists. Existing parsing errors and eager exits retain their normal behavior.
- **AC7**: Document the new keyword and add tests covering both argument orders, one-sided declarations, non-command-line sources, multiple conflicts, and the error behavior. The entire existing repository test suite must continue to pass without regression.

## Interface

### Symbols

- `option`

### Contract Details

- Signature: `option(*param_decls: str, cls: type[Option] | None = None, exclusive_with: Sequence[str] | None = None, **attrs: Any) -> Callable[[FC], FC]`, where `FC` retains its existing meaning as a callable or `Command`.
- `exclusive_with` is a keyword-only sequence of option **parameter names**, such as `output_file`, not command-line spellings such as `--output-file`. A string by itself is not a valid sequence for this contract. Repeated names have the same effect as one occurrence.
- Each named option is resolved among the current command’s options, including options attached directly to the command. Exclusivity does not cross command or group context boundaries.
- `exclusive_with` is consumed by the decorator and is not forwarded to `cls`. Existing forwarding of `param_decls` and other `attrs` remains unchanged.
- For each conflicting pair, sort its two parameter names in ascending Python string order. If several pairs conflict, select the lexicographically smallest sorted pair.
- Raise `click.UsageError` with the exact message `Options '{first}' and '{second}' are mutually exclusive.`, substituting the selected parameter names. In standalone CLI invocation, use Click’s normal usage-error formatting and exit status `2`; the diagnostic line is exactly `Error: Options '{first}' and '{second}' are mutually exclusive.`. With standalone mode disabled, propagate the `UsageError`.

## Compatibility & Out of Scope

- Valid declarations name other options with unique parameter names in the same command. Behavior for invalid declarations, including unknown names and self-references, is outside this contract.
- This feature does not add exclusivity declarations to arguments or to directly constructed options.
- A parsing error or eager exit that occurs before successful parsing need not be replaced by a conflict error.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that violate them.
- The entire existing repository test suite must continue to pass with zero regressions.