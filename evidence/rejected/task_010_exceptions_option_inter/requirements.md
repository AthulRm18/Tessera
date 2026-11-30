# Merge Multiple Option Values Across Sources

## Problem Description

Click currently selects one parameter source for a multiple-value option. Add an opt-in mode that combines values from the command line, environment, and default tier while preserving their order. Conversion errors must identify the source of the failing value, and the existing parameter-source API must report the highest-priority source that contributed a value.

## Acceptance Criteria

- **AC1**: A `click.option` declaration with `multiple=True` and `merge_sources=True` delivers a tuple containing values from the command line, environment, and default tier, in that order. Within each source, preserve the existing order.
- **AC2**: Use Click’s existing rules for finding and parsing command-line and environment values, including explicit and automatic environment variable names, type-specific environment splitting, and multi-argument option grouping. Convert every contributed value with the option’s existing type.
- **AC3**: The default tier uses a default-map entry when Click considers one present; otherwise it uses the option’s declared default. A present empty default-map entry suppresses the declared default but contributes no values. Callable declared defaults retain their existing meaning and are evaluated at most once per invocation.
- **AC4**: An absent source or a source containing no values contributes nothing. If no source contributes a value, preserve existing required-option, prompt, and empty-result behavior. A prompt is not displayed when at least one source contributes a value.
- **AC5**: For a successful merge, `Context.get_parameter_source` reports the highest-priority source that contributed at least one value. If no merge source contributes, it reports the source selected by existing behavior, including `PROMPT` where applicable.
- **AC6**: If type conversion raises `BadParameter` for a contributed value, identify that value’s source using the format in the interface contract. Convert sources in priority order and values in their source order; report the first conversion failure. Parser errors and errors raised by an option callback retain their existing formatting.
- **AC7**: Run the option callback once with the complete converted tuple. Preserve existing callback, context, and command invocation behavior otherwise.
- **AC8**: With `merge_sources` omitted or false, preserve existing source precedence, conversion, parameter-source reporting, and error formatting.
- **AC9**: Add tests covering combined and absent sources, default-map precedence, callable defaults, parameter-source reporting, callbacks, conversion failures from each supported source, and unchanged default behavior. Include environment splitting and a multi-argument option in the coverage.

## Interface

### Symbols

- `click.option`
- `click.BadParameter`
- `click.BadParameter.format_message`
- `click.Context.get_parameter_source`
- `click.core.ParameterSource`

### Contract Details

- `click.option(*param_decls: str, cls: type[Option] | None = None, **attrs: Any) -> Callable[[FC], FC]` accepts `merge_sources: bool = False` in `attrs`. The contract applies to declarations using Click’s standard `Option` class.
- `merge_sources=True` is supported only for non-flag options with `multiple=True`. For a single-value option, flag, or count option, declaration raises `TypeError` with exactly:
  `merge_sources requires a non-flag multiple option`
- `click.BadParameter(message: str, ctx: Context | None = None, param: Parameter | None = None, param_hint: Sequence[str] | str | None = None) -> None` keeps its existing signature.
- For a conversion failure in merge mode, append exactly ` (source: {source})` to the original `BadParameter.message`, where `{source}` is:
  - `commandline` for a command-line value;
  - `environment` for an environment value;
  - `default_map` for a default-map value;
  - `default` for a declared-default value.
- `click.BadParameter.format_message(self) -> str` retains its existing parameter-hint formatting. Thus, in the default English locale, its result is `Invalid value for {param_hint}: {message} (source: {source})` when a hint is available, or `Invalid value: {message} (source: {source})` otherwise. The normal usage-error display prefixes the formatted message with `Error: ` and terminates that line with a newline; existing usage and help-hint lines remain unchanged.
- `click.Context.get_parameter_source(self, name: str) -> ParameterSource | None` keeps its existing signature. For a successful merge it returns, in priority order, `ParameterSource.COMMANDLINE`, `ParameterSource.ENVIRONMENT`, `ParameterSource.DEFAULT_MAP`, or `ParameterSource.DEFAULT` for the first source that contributed a value.

## Compatibility & Out of Scope

- This feature does not change arguments, single-value options, flags, count options, or declarations that do not opt in.
- Custom `Option` subclasses are outside the new contract.
- Do not change the `BadParameter` constructor or annotate callback, parser, missing-parameter, or non-merge conversion errors with a source.
- Preserve existing help rendering and startup import behavior, including constraints against new eager top-level standard-library imports where applicable.
- The entire existing repository test suite must continue to pass with zero regressions.