# Context-aware completion response

## Problem Description

Consumers of shell completion need structured completion items alongside the command chain that Click has already resolved. Add a `complete_context` instruction that uses the selected shell’s existing argument parsing and completion behavior, then emits a JSON response through Click’s echo facility.

The response must distinguish insertion values from display values, particularly for filesystem completions, without changing existing shell completion output.

## Acceptance Criteria

- **AC1**: For a registered shell, the `{shell}_complete_context` instruction returns the structured response described below with status `0`.
- **AC2**: The response contains the command names resolved from completed arguments, in resolution order. It excludes the root program name and the incomplete token. Nested commands and resolved sibling commands in a chain group are included. Use the names Click resolved, including aliases or normalized names where applicable.
- **AC3**: An empty command chain produces `"commands":[]`. If command resolution is unresolved, the response has `"commands":[]` rather than a partially resolved chain, provided the existing completion logic returns normally.
- **AC4**: The selected shell’s argument parsing and `get_completions` behavior determine the items. Preserve their order, duplicates, insertion values, types, and help values. Do not apply shell-specific item formatting to the JSON response.
- **AC5**: For items of type `file` or `dir`, `display` is the result of `click.utils.format_filename(value, shorten=False)`. For every other type, `display` equals `value`.
- **AC6**: Existing `source` and `complete` instructions retain their current behavior and output, including shell-specific formatting. Unregistered shells and unsupported instructions retain their existing status and output behavior.
- **AC7**: Add tests covering nested and chained commands, empty and unresolved chains, shell argument parsing, item ordering and metadata, filesystem display formatting, and existing instruction compatibility.

## Interface

### Symbols

- `ShellComplete.complete`
- `ShellComplete.get_completions`
- `shell_complete`

### Contract Details

Existing public signatures remain unchanged:

- `ShellComplete.complete(self) -> str`
- `ShellComplete.get_completions(self, args: list[str], incomplete: str) -> list[CompletionItem[str]]`
- `shell_complete(cli: Command, ctx_args: MutableMapping[str, Any], prog_name: str, complete_var: str, instruction: str) -> Literal[0, 1]`

None of these parameters has a default. The `complete` method continues to produce the existing shell-formatted response. The new instruction uses the selected shell’s `get_completion_args` and `get_completions` behavior, including subclass overrides; it does not require an override of `complete` or `format_completion` to produce JSON.

For `instruction="{shell}_complete_context"`, where `{shell}` identifies a registered completion class:

- Emit exactly one JSON object followed by one newline through `click.utils.echo`, and return `0`.
- The object has keys in this order: `commands`, `items`. Each item has keys in this order: `value`, `type`, `help`, `display`.
- Serialize as ASCII JSON with non-ASCII characters escaped and no whitespace between tokens, equivalent to JSON serialization with `ensure_ascii=True` and separators `(",", ":")`. Thus surrogate characters in insertion values remain representable.
- `commands` is a JSON array of strings. `items` is a JSON array of objects. `help` is a string or JSON `null`; the remaining item fields are strings.
- For example, an empty response is exactly `{"commands":[],"items":[]}` followed by a newline.
- Extra `CompletionItem` metadata is not included.

A registered shell with an unsupported instruction, or an unregistered shell, returns `1` without emitting a response, as before. Exceptions from existing argument parsing or completion behavior are not converted into JSON or suppressed; no new exception message is specified by this feature.

## Compatibility & Out of Scope

- The structured response contract applies to completion items with string values and types and string-or-`None` help, as represented by the existing `get_completions` signature. Behavior for other custom item value types is out of scope.
- Do not change shell scripts, shell-specific completion formats, command invocation, or the semantics of existing completion instructions.
- Preserve startup import constraints: do not add eager top-level standard-library imports solely for this feature.
- The entire existing repository test suite must continue to pass with zero regressions.