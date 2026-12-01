# Prioritize unused commands in chain completion

## Problem Description

When completing a command name in a chain-enabled Click group, suggest eligible commands that have not yet been invoked in that chain before commands that have. Repeated commands must remain available.

Completion values and help text supplied as bytes must be normalized with `click.utils.make_str` before command comparison or shell formatting.

## Acceptance Criteria

- **AC1**: When the resolved completion target is a chain-enabled group’s command name, reorder command completion items so unused commands precede previously invoked commands. Preserve the original relative order within each partition.
- **AC2**: Leave non-command completion items at their original list indices. Repeated commands remain in the results, and no completion item is added or removed.
- **AC3**: Determine previously invoked commands from the parsed context for the same chain group. Option values, argument values, and command names belonging to other group contexts must not count as invocations in that chain.
- **AC4**: Normalize byte-valued completion values and help text with `click.utils.make_str` before comparing or formatting them. This applies to results from custom completion providers as well as built-in providers.
- **AC5**: Apply the normalization when `ShellComplete.complete` receives items from an overridden `get_completions`, and when callers use the base `get_completions` directly. Preserve item type and arbitrary metadata.
- **AC6**: Bash, Zsh, Fish, and PowerShell completion must retain their existing shell-specific formatting and escaping, operating on normalized text.
- **AC7**: Completion for parameters, non-chain groups, and contexts outside chain command-name completion must retain its existing ordering and eligibility behavior.

## Interface

### Symbols

- `click.shell_completion.ShellComplete.get_completions`
- `click.shell_completion.ShellComplete.complete`
- `click.utils.make_str`

### Contract Details

- `ShellComplete.get_completions(self, args: list[str], incomplete: str) -> list[CompletionItem[str]]`
  - `args` contains the complete arguments before the value being completed; `incomplete` is that value and may be empty.
  - Resolve the completion target and obtain its existing completion results as before. Return those results with byte-valued `value` and `help` fields normalized.
  - Apply prioritization only when the resolved target is a chain-enabled group completing a command name. Within that result, a command item is a `plain` item whose normalized value equals a visible command name available from that group. Other items are non-command items. A custom `plain` item with the same value as such a command name is treated as a command item.
  - Classify a command item as used when that command name was resolved as an invocation in the parsed chain for that group. Respect the group’s existing command resolution and token-normalization behavior. Distinct resolved command names, including aliases, are treated as distinct names.
  - Do not introduce additional prefix filtering, deduplication, or hidden-command eligibility changes.
- `ShellComplete.complete(self) -> str`
  - Continue to obtain arguments through `get_completion_args`, obtain items through `get_completions`, and format each item through `format_completion`.
  - Normalize byte-valued item values and help text before passing items to the formatter, including when `get_completions` is overridden.
  - The returned string is exactly the formatted item strings joined by `"\n"`, with no additional trailing newline. An empty result returns `""`. Shell entry-point output retains its existing newline behavior.
- `click.utils.make_str(value: str | bytes) -> str`
  - Use the existing function’s behavior for byte values, including its decoding and error handling. Non-byte values are not newly coerced by this feature; `None` help remains `None`.
- No new public parameters, exceptions, or CLI diagnostics are introduced. Existing error and exception behavior remains unchanged.

## Compatibility & Out of Scope

- Existing completion providers, shell subclasses, command registration, and shell scripts remain supported. No new public API is required.
- Prioritization does not apply to completion of an option or argument, even when its value resembles a command name.
- Changing shell-specific output protocols, command eligibility, or command execution semantics is out of scope.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that regress startup behavior.
- The entire existing repository test suite must continue to pass with zero regressions.