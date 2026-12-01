# Aliases for Choice Values

## Problem Description

Extend `Choice` to accept alternate input strings that resolve to existing canonical choice values. Aliases must use the same normalization rules as canonical choices, including context-dependent normalization and `normalize_choice` overrides.

When aliases are omitted, existing behavior must remain unchanged.

## Acceptance Criteria

- **AC1**: `Choice` accepts an optional keyword-only `aliases` mapping from strings to values in `choices`. Conversion of a matching alias returns the corresponding original choice object.
- **AC2**: Alias keys, canonical choices, and conversion inputs are normalized through `normalize_choice` with the conversion context. This includes case sensitivity, the context token normalizer, and subclass overrides.
- **AC3**: Construction rejects alias targets that are not equal to a choice, and rejects invalid alias mapping or key types as specified below.
- **AC4**: Conversion rejects a normalized alias collision when the same normalized string would resolve to different choices. This includes alias-to-alias and alias-to-canonical collisions, including collisions introduced by the conversion context. Collisions resolving to the same choice are allowed.
- **AC5**: Omitted, `None`, or empty aliases preserve existing conversion and validation behavior, including existing handling of collisions among canonical choices.
- **AC6**: Help, completion, introspection, representations, and invalid-choice messages continue to show canonical choices as before; they do not advertise aliases.
- **AC7**: Add tests covering successful aliases, invalid configuration, collisions, context and subclass normalization, canonical object return values, and behavior without aliases.

## Interface

### Symbols

- `Choice`
- `Choice.convert`
- `Choice.normalize_choice`

### Contract Details

- `Choice.__init__(self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True, *, aliases: cabc.Mapping[str, _ValueT_co] | None = None) -> None`
  - `choices` retains its existing iterable and single-consumption behavior.
  - `aliases` maps alternate input strings to canonical choice values. `None` and an empty mapping mean no aliases.
  - The mapping is captured at construction; later mutations to the supplied mapping do not change the `Choice`.
  - A target belongs to `choices` if it compares equal to a choice. If more than one choice compares equal, the first such original choice is the alias result.
  - If `aliases` is neither `None` nor a mapping, raise `TypeError` with exactly `aliases must be a mapping`.
  - If any alias key is not a string, raise `TypeError` with exactly `alias keys must be strings`.
  - If any alias target is not equal to a choice, raise `ValueError` with exactly `alias target is not a choice`.
  - Validate mapping type, key types, and target membership during construction, in that order. Normalized collision validation occurs during conversion, not construction.

- `Choice.convert(self, value: t.Any, param: Parameter | None, ctx: Context | None) -> _ValueT_co`
  - Normalize the input, alias keys, and canonical choices using `normalize_choice` with the supplied `ctx`. Resolve a matching alias to its original canonical choice object.
  - When aliases are present, validate normalized alias collisions for the supplied context before returning any conversion result. If an alias shares a normalized string with another alias or canonical choice that resolves to a different choice, raise `ValueError` with exactly `normalized alias collision`.
  - Choices are considered the same for collision validation when they compare equal. A collision involving an alias and multiple canonical choices is invalid if any of those choices differs from the alias target.
  - Re-evaluate context-dependent collisions on each conversion. Preserve existing canonical-choice matching behavior when no alias matches and no alias collision exists.
  - For an unrecognized value, retain the existing `BadParameter` behavior and existing localized invalid-choice message format, listing canonical choices only.

- `Choice.normalize_choice(self, choice: object, ctx: Context | None) -> str`
  - Its signature and existing default behavior remain unchanged. Subclass overrides apply to alias keys as well as canonical choices and inputs.

## Compatibility & Out of Scope

- Existing positional arguments to `Choice` remain valid. `aliases` is keyword-only.
- Do not change the display or completion of choices to include aliases, or add aliases to existing introspection output.
- Do not change the existing treatment of canonical-only normalized collisions or broaden support for choice values beyond existing behavior.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that violate them.
- The entire existing repository test suite must continue to pass with zero regressions.