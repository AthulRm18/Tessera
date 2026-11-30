# Suppress Already Used Single-Use Options in Completion

## Problem Description

When completing an option name, Click currently suggests single-use options even if they were already explicitly supplied for the command being completed. Completion should omit those options while retaining repeatable options and preserving option-value completion.

The decision must use the owning command’s parameter-source information, so aliases and nested command contexts are handled consistently without treating defaults, environment variables, or prompts as command-line use.

## Acceptance Criteria

- **AC1**: During command-level completion, omit every suggested spelling of a single-use option whose owning command context records its source as `ParameterSource.COMMANDLINE`. This includes primary aliases and secondary flag spellings.
- **AC2**: Continue suggesting an option configured with `multiple=True` or `count=True`, even when it was supplied on the command line. An option accepting multiple values per occurrence, such as one with `nargs > 1`, is still single-use unless it is configured as repeatable.
- **AC3**: Options whose values came from defaults, a default map, environment variables, or prompts remain eligible for suggestion. An option explicitly supplied on the command line is suppressed even if its supplied value equals its default.
- **AC4**: Apply the decision separately to each owning command context. A parent option does not suppress a child option merely because they share a name or spelling, and use in one nested command does not suppress an option owned by another command.
- **AC5**: Recognize explicit use according to Click’s existing command-line parsing semantics, including aliases, secondary flag spellings, attached values, and short-option combinations when supported by the parser. Only complete arguments preceding the incomplete word count as prior use.
- **AC6**: Preserve existing routing and results for completion of an option’s value, including values beginning with an option prefix. Do not filter parameter-specific completion results as option-name suggestions.
- **AC7**: For command-level completion, filter candidate values that exactly match a spelling of a suppressed option owned by that command. Preserve the order, metadata, and formatting of all remaining candidates, including command names and custom candidates that do not match such a spelling.
- **AC8**: Completion context construction and parameter callbacks must retain Click’s existing current-context behavior. In particular, a callback invoked while parsing an owning command can obtain that context through `get_current_context`, and completion must not leave a context on the current-context stack after it returns or raises.
- **AC9**: Cover direct `get_completions` calls and the `complete` path, including nested commands, parameter sources, aliases, repeatable options, and value completion. The entire existing repository test suite must continue to pass without regression.

## Interface

### Symbols

- `ShellComplete.complete`
- `ShellComplete.get_completions`
- `Context.get_parameter_source`
- `ParameterSource.COMMANDLINE`
- `get_current_context`

### Contract Details

- `ShellComplete.get_completions(self, args: list[str], incomplete: str) -> list[CompletionItem[str]]`
  - `args` contains complete command-line arguments before `incomplete`; `incomplete` is the word being completed and may be empty.
  - Return the existing completion items subject to the option-name filtering in the acceptance criteria. No new parameter or return type is introduced.
- `ShellComplete.complete(self) -> str`
  - Obtain completion arguments, obtain completions through `get_completions`, format each item using the existing shell formatter, and return the formatted items joined by `"\n"`. An empty result is exactly `""`.
  - Existing shell-specific item formats and the existing completion-entry-point output behavior remain unchanged.
- `Context.get_parameter_source(self, name: str) -> ParameterSource | None`
  - Continue to report the source for the named parameter in that context. The suppression decision uses the owning context’s source; it must not replace or alter the reported source.
- `ParameterSource.COMMANDLINE`
  - The existing enum member identifying a parameter value supplied through command-line parsing. No enum values or source precedence rules are changed.
- `get_current_context(silent: bool = False) -> Context | None`
  - Continue to return the current context, or `None` when `silent=True` and none is active. When `silent=False` and none is active, retain the existing `RuntimeError` message: `"There is no active click context."`

No new exception messages or CLI output formats are introduced.

## Compatibility & Out of Scope

- Existing completion subclass overrides and custom completion callbacks retain their public signatures. Overrides that replace the base behavior without delegating to it are not required to acquire the new filtering automatically.
- Do not change normal command invocation, parameter-source precedence, parser semantics, shell source scripts, or behavior after an end-of-options marker.
- Do not introduce a new public configuration switch or change completion formatting.
- Preserve startup import constraints, including avoiding new eager top-level standard-library imports that would regress Click’s import behavior.
- The entire existing repository test suite must continue to pass with zero regressions.