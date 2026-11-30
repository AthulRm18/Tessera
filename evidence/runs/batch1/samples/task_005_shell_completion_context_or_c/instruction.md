# Optional unique command completion for chained groups

## Problem Description

Add an opt-in completion policy that suppresses subcommands already invoked in the current chain. The policy must identify invocations through Click’s command parsing, not by searching raw argument strings. It must apply separately to each chained group context and must not change option or argument completions.

## Acceptance Criteria

- **AC1**: `ShellComplete.unique_chain_commands` defaults to `False`. With the policy disabled, completion behavior remains unchanged.
- **AC2**: When the policy is enabled and completion suggests subcommands for a chained group, omit suggestions whose command names have already been resolved as invocations in that group’s current chain. Retain all other suggestions that the existing completion behavior returns, in their original order and with their original metadata.
- **AC3**: Determine prior invocations from the complete arguments in `args` using Click’s command parsing semantics. An option value or positional argument that happens to equal a command name is not an invocation. The `incomplete` value is not itself a prior invocation.
- **AC4**: Apply the policy independently to each chained group context. Commands invoked in a different group context must not suppress suggestions in the current group. Non-chained groups retain their existing behavior.
- **AC5**: Option and argument completion results remain unchanged, including when their values match a previously invoked command name. Existing prefix matching, hidden-command handling, and custom completion behavior remain unchanged except for the specified removal of prior command suggestions.
- **AC6**: Support the existing Click parsing behavior for command names, options, positional arguments, and command-name normalization. Compare the resolved command name within the relevant group, not command object identity; distinct names for the same command are distinct for this policy.
- **AC7**: Determining completions must not invoke command or group callbacks merely to identify prior invocations. Existing completion error behavior remains unchanged.
- **AC8**: Add tests covering the default and enabled policies, multiple prior commands, matching and non-matching prefixes, option values and positional arguments equal to command names, option and argument completions, independent group contexts, and non-chained groups. The entire existing repository test suite must continue passing without regression.

## Interface

### Symbols

- `ShellComplete`
- `ShellComplete.unique_chain_commands`
- `ShellComplete.get_completions`

### Contract Details

- `ShellComplete` retains its existing constructor signature:
  `__init__(self, cli: Command, ctx_args: MutableMapping[str, Any], prog_name: str, complete_var: str) -> None`.
  No constructor argument is added.
- `ShellComplete.unique_chain_commands` is a class attribute with type `ClassVar[bool]` and default value `False`. Subclasses may set it to `True` to opt in; inherited values follow normal Python attribute lookup.
- `ShellComplete.get_completions(self, args: list[str], incomplete: str) -> list[CompletionItem[str]]` retains its existing signature. `args` contains complete arguments preceding the value being completed; `incomplete` is that value and may be empty.
- When enabled, the policy filters command suggestions by exact equality between a suggestion’s command name and a command name resolved as an invocation in the same chained group context. It does not deduplicate or otherwise alter retained completion items.
- No new exception messages or CLI output formats are introduced. Existing exceptions and shell-specific formatting remain unchanged, apart from the absence of filtered command suggestions.

## Compatibility & Out of Scope

- Existing shell completion classes remain opted out unless their inherited attribute is explicitly changed.
- This feature changes completion suggestions only; it does not prevent repeated command invocation during normal execution.
- No changes to public APIs in `click.utils` are required.
- Preserve startup import constraints: do not introduce eager top-level standard-library imports that regress existing import-time behavior.
- The entire existing repository test suite must continue to pass with zero regressions.