# Inherit Parsed Option Values with Source Tracking

## Problem Description

Add a post-parsing operation to `Context` that lets one declared option inherit another option’s parsed value. The target option’s type must convert the value, and successful inheritance must be recorded as a derived parameter source.

This operation must work from a command callback and must respect existing parameter-source precedence and type behavior, including `Choice` validation.

## Acceptance Criteria

- **AC1**: Add `Context.inherit_parameter(target, source, /)`. When the target source is `DEFAULT` and the source source is not `DEFAULT`, convert the source’s current parsed value with the target option’s type, store the converted value in `ctx.params[target]`, and set the target’s source to `DERIVED`.
- **AC2**: If the target source is not `DEFAULT`, or the source source is `DEFAULT`, leave the target value and source unchanged. Do not perform conversion in these cases.
- **AC3**: Treat every recorded non-`DEFAULT` source, including `DERIVED`, as eligible to supply a value. A successfully derived option can therefore supply another inheritance operation.
- **AC4**: Validate both names and option shapes before applying the precedence rule. Reject unknown or ambiguous names, arguments, unsupported option shapes, and options without parsed values or recorded sources as specified below.
- **AC5**: Apply the target type’s existing conversion behavior, including `Choice` validation and context-dependent normalization. A conversion failure propagates unchanged and leaves the target value and source unchanged.
- **AC6**: Do not rerun parameter callbacks. When called from a command callback, update `ctx.params`; do not retroactively change arguments already passed to that callback.
- **AC7**: Add tests covering precedence, source tracking and chained inheritance, type conversion including valid and invalid choices, validation failures, callback behavior, and failure atomicity.

## Interface

### Symbols

- `Context`
- `Context.inherit_parameter`
- `Context.get_parameter_source`
- `Context.set_parameter_source`
- `ParameterSource`
- `ParameterSource.DERIVED`

### Contract Details

- `Context` retains its existing constructor signature and behavior:
  `Context(command: Command, parent: Context | None = None, info_name: str | None = None, obj: typing.Any | None = None, auto_envvar_prefix: str | None = None, default_map: collections.abc.MutableMapping[str, typing.Any] | None = None, terminal_width: int | None = None, max_content_width: int | None = None, resilient_parsing: bool = False, allow_extra_args: bool | None = None, allow_interspersed_args: bool | None = None, ignore_unknown_options: bool | None = None, help_option_names: list[str] | None = None, token_normalize_func: typing.Callable[[str], str] | None = None, color: bool | None = None, show_default: bool | None = None) -> None`.

- `Context.inherit_parameter(self, target: str, source: str, /) -> None` has no defaults. Both names are positional-only parameter names, not option spellings such as `--name`. It returns `None` on both success and a precedence-based no-op.
- Names resolve only against parameters declared on `self.command`, not against parent contexts. A name must identify exactly one declared `Option`. The same name may be used for both arguments; after validation, this is a no-op.
- A supported option has `multiple=False`, `nargs == 1`, and `expose_value=True`. Flags and count options are supported when they meet these conditions. Both options must have entries in `ctx.params` and recorded, non-`None` parameter sources.
- Validate the target first, then the source. For each name, perform the following checks in order:
  1. If it does not identify exactly one declared option, raise `ValueError` with the exact message `parameter {name!r} is not a uniquely declared option`.
  2. If its shape is unsupported, raise `ValueError` with the exact message `parameter {name!r} is not a supported single-value option`.
  3. If its value or source is missing, raise `ValueError` with the exact message `parameter {name!r} has not been parsed`.
  
  In each message, `{name!r}` means the Python `repr` of the supplied name. Validation errors do not change either option’s value or source, even when inheritance would otherwise be a no-op.
- Conversion uses the target option’s type’s normal public conversion behavior with the target option and current context, applied to the source value currently in `ctx.params`. This includes the type’s existing handling of `None`, already-converted values, and `Choice` normalization and validation.
- Propagate conversion exceptions without wrapping or changing their messages. In particular, a `BadParameter` from a type retains the exact message and parameter/context information produced by that type. The operation introduces no CLI output of its own; existing Click exception rendering remains in effect.
- `ParameterSource.DERIVED: ParameterSource` is a distinct source member. Existing members retain their values and behavior; no particular underlying value for the new member is part of this contract.
- `Context.get_parameter_source(self, name: str) -> ParameterSource | None` continues to return the recorded source or `None` when none is recorded, and returns `ParameterSource.DERIVED` after successful inheritance.
- `Context.set_parameter_source(self, name: str, source: ParameterSource) -> None` continues to record the supplied source and accepts `ParameterSource.DERIVED`.

## Compatibility & Out of Scope

- Inheritance is an explicit post-parsing operation; it does not alter normal parsing, option precedence, parameter callbacks, or values in other contexts.
- Supporting arguments, multi-value options, hidden values, or cross-context inheritance is out of scope.
- Preserve existing startup import constraints; do not add eager top-level standard-library imports that violate them.
- The entire existing repository test suite must continue to pass with zero regressions.