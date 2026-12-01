# Custom display formatting for prompt defaults

## Problem Description

`click.prompt` currently uses its default value both to display a preview and to supply a value when the user enters an empty response. Add an optional formatter that changes only the displayed preview. This allows commands using custom parameter types to present readable defaults without changing conversion behavior.

## Acceptance Criteria

- **AC1**: `prompt` accepts a keyword-only `default_formatter` argument. Omitting it preserves existing behavior.
- **AC2**: When `show_default` is `True` and `default` is not `None`, `prompt` calls the formatter once with the original default object before reading input. Its returned string replaces the normal default preview. An empty returned string displays an empty preview.
- **AC3**: The formatter is not called when `show_default` is false, when `default` is `None`, or when `show_default` is a string. A string `show_default` retains its existing precedence and display behavior.
- **AC4**: Formatting does not replace or modify the default used by `prompt`. An empty response supplies the original default to the existing conversion path; the return value remains the conversion result. Non-empty input follows the existing conversion path.
- **AC5**: Exceptions raised by the formatter propagate unchanged, before input is read. They are not treated as input conversion errors.
- **AC6**: Retries and confirmation prompts retain their existing behavior and do not cause additional formatter calls.
- **AC7**: Cover the behavior with tests, including a decorated command using a custom parameter type, a non-string default, an empty formatted string, suppressed previews, formatter exceptions, and conversion of an empty response.
- **AC8**: Document the new parameter and its display-only behavior.

## Interface

### Symbols

- `click.termui.prompt`
- `click.prompt`

### Contract Details

`click.prompt` remains the public re-export of `click.termui.prompt`. The existing overloads gain the keyword-only parameter shown below; all existing parameters, defaults, and return types remain unchanged.

- String overload: `prompt(text: str, default: str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: None = None, value_proc: None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True, *, default_formatter: t.Callable[[str], str] | None = None) -> str`
- Generic overload and runtime signature: `prompt(text: str, default: V | str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: ParamType[V, str] | type[V] | None = None, value_proc: t.Callable[[str], V] | None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True, *, default_formatter: t.Callable[[V | str], str] | None = None) -> V`

Here, `V` is the existing generic type variable and `t` denotes `typing`. The formatter must return a string; behavior for a non-string return is outside this contract.

- The formatter receives the default supplied to `prompt`, including a falsey non-`None` value, without first applying the existing default display formatting. If a caller resolves a default before calling `prompt`, the formatter receives that resolved value. `prompt` does not invoke a callable default to resolve it.
- With `show_default=True`, the preview is exactly ` [<formatted string>]`, inserted after the prompt text and any existing choices display and before `prompt_suffix`. For example, an empty formatted string produces ` []`. Existing stream and ANSI handling still apply.
- A non-empty string `show_default` continues to display exactly ` [(<show_default>)]`, even if no default is available. An empty string is false and displays no preview.
- Formatter exceptions retain their original type, value, and message; this feature defines no new exception or error string.

## Compatibility & Out of Scope

- Existing positional arguments remain valid. No new decorator or option parameter is required; decorated commands can call `prompt` directly.
- This feature does not change default resolution, type conversion, confirmation, choice display, hidden input, or `confirm`.
- Preserve existing startup import constraints, including avoiding new eager top-level standard-library imports that would regress startup behavior.
- The entire existing repository test suite must continue to pass with zero regressions.