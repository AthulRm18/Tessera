# Opt-in completion providers in command help

## Problem Description

Command help cannot currently display the registered shell completion providers. Add an opt-in help section controlled by `Context.meta` that reflects the current provider registry in `click.shell_completion`.

## Acceptance Criteria

- **AC1**: When `ctx.meta["show_completion_providers"]` is truthy, the base `Command.get_help` appends a `Shell completion` section after the existing help text.
- **AC2**: The section lists every currently registered provider name once, in Python string sort order. If the registry is empty, it displays `No completion providers registered.` instead.
- **AC3**: Registrations and replacements through `add_completion_class` are reflected in subsequent help renders. Rendering help does not change the registry or instantiate providers.
- **AC4**: When the metadata key is absent or falsey, help is unchanged from existing behavior.
- **AC5**: The behavior applies through both direct help calls and the existing automatic help option, provided the metadata is set before help is rendered. Existing parent and child context metadata sharing remains intact.
- **AC6**: Existing custom help formatting remains intact: the new section is appended to the text produced by the existing formatting path. A command that overrides `get_help` only receives this behavior if it delegates to the base implementation.
- **AC7**: The entire existing repository test suite must continue to pass with zero regressions.

## Interface

### Symbols

- `click.core.Command.get_help`
- `click.core.Command.format_help`
- `click.core.Context.meta`
- `click.core.Context.get_help`
- `click.shell_completion.add_completion_class`

### Contract Details

- `Command.get_help(self, ctx: Context) -> str` retains its signature. First, its existing help formatting produces the baseline text, with trailing newline characters removed as before. The opt-in decision and provider names are evaluated for each render after that formatting.
  - For a nonempty baseline, append `"\n\n"` followed by the section. For an empty baseline, return the section without a leading separator.
  - The section starts with exactly `"Shell completion:\n"`.
  - For a nonempty registry, append each registered name literally, prefixed by two spaces, with `"\n"` between entries. Add no trailing newline of its own.
  - For an empty registry, append exactly `"  No completion providers registered."`.
  - Names are registry keys, sorted using Python’s normal string ordering. Do not filter, translate, wrap, or otherwise alter them.
- `Command.format_help(self, ctx: Context, formatter: HelpFormatter) -> None` retains its existing signature and behavior. Its output forms the baseline before the opt-in section is appended.
- `Context.meta` remains a read-only property returning a mutable `dict[str, t.Any]`. The key `"show_completion_providers"` is evaluated using Python truthiness; a missing key is falsey. Help rendering does not modify the metadata.
- `Context.get_help(self) -> str` retains its existing signature and delegates to the context’s command, so it exposes the same opt-in behavior.
- `click.shell_completion.add_completion_class(cls: type[ShellComplete], name: str | None = None) -> None` retains its existing signature and registration semantics. A replacement under an existing name does not add a second entry to help.
- The feature introduces no new validation errors or exception strings. Existing exceptions from formatting, metadata access, or registration retain their existing behavior.
- For the existing automatic help option, the displayed help text follows the same format above, with the existing CLI output mechanism’s terminating newline.

## Compatibility & Out of Scope

- No new command parameter, CLI option, or public symbol is required.
- Completion provider behavior, registration semantics, and help formatting outside the appended section are unchanged.
- Importing `click.core` must not eagerly import `click.shell_completion` for this feature or add eager top-level standard-library imports. Opted-out help must not require importing `click.shell_completion` solely for this feature.
- The entire existing repository test suite must continue to pass with zero regressions.