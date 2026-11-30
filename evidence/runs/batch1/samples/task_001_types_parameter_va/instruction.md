# Restrict Path values by suffix

## Problem Description

Extend `click.Path` in `src/click/types.py` with an optional `allowed_suffixes` keyword. When configured, it restricts accepted paths to those ending in one of the specified suffixes. Omitting the keyword preserves existing behavior.

## Acceptance Criteria

- **AC1**: `allowed_suffixes` accepts `None` or a non-empty tuple containing only non-empty strings. Invalid configurations raise the exceptions specified below when `Path` is constructed.
- **AC2**: For a configured instance, a path passes the suffix restriction if its complete path string ends with any configured suffix. Matching is case-sensitive and does not require a dot or a particular file extension.
- **AC3**: Suffix validation supports the path input and output forms already supported by `Path`, including bytes and path-like values. When path resolution is enabled and applied, match the resolved path. Successful conversion retains the existing return behavior.
- **AC4**: A suffix mismatch raises `BadParameter` with the message specified below, retaining the supplied parameter and context. Existing path validation errors take precedence over a suffix mismatch.
- **AC5**: The special `-` value is exempt from suffix validation when it qualifies for the existing `allow_dash` behavior. Other values remain subject to the restriction.
- **AC6**: `to_info_dict` includes the configured tuple under `allowed_suffixes`. When the setting is `None`, it leaves the existing metadata unchanged.
- **AC7**: Add tests covering valid and invalid configuration, matching and mismatching paths, case sensitivity, bytes and path-like values, resolution, dash handling, metadata, and interaction with existing validation.

## Interface

### Symbols

- `Path`
- `Path.allowed_suffixes`
- `Path.convert`
- `Path.to_info_dict`
- `PathInfoDict`

### Contract Details

- `Path.__init__(self, exists: bool = False, file_okay: bool = True, dir_okay: bool = True, writable: bool = False, readable: bool = True, resolve_path: bool = False, allow_dash: bool = False, path_type: type[_PathT_co] | None = None, executable: bool = False, *, allowed_suffixes: tuple[str, ...] | None = None) -> None`
  - Existing arguments retain their behavior and positional compatibility. `allowed_suffixes` is keyword-only.
  - `None` disables the restriction. The configured value is exposed as `Path.allowed_suffixes: tuple[str, ...] | None`.
  - A non-tuple value other than `None`, or a tuple containing a non-string, raises `TypeError` with the exact message `allowed_suffixes must be a tuple of strings or None`.
  - An empty tuple or a tuple containing an empty string raises `ValueError` with the exact message `allowed_suffixes must contain at least one non-empty string`.
  - If a tuple contains both a non-string and an empty string, the `TypeError` takes precedence. Tuple and string subclasses are accepted.

- `Path.convert(self, value: str | bytes | os.PathLike[str] | os.PathLike[bytes], param: Parameter | None, ctx: Context | None) -> _PathT_co`
  - Match the filesystem path as text; bytes paths are interpreted using the filesystem decoding rules. The restriction applies to the complete path, not only its final component.
  - On mismatch, raise `BadParameter` with its message exactly `Path has an invalid suffix.` and with the supplied `param` and `ctx`.
  - CLI errors continue to use Click’s existing `BadParameter` formatting; no new CLI output format is introduced.

- `Path.to_info_dict(self) -> PathInfoDict`
  - Preserve all existing entries and values. When configured, add `allowed_suffixes` with the original tuple, preserving order and duplicates. Otherwise, do not add the key.
  - `PathInfoDict` describes `allowed_suffixes` as an optional key of type `tuple[str, ...]`, while retaining its existing fields.

## Compatibility & Out of Scope

- Do not change existing path validation, dash eligibility, return conversion, or metadata when `allowed_suffixes` is omitted or `None`.
- Case-insensitive matching, suffix normalization, extension parsing, and shell-completion filtering are out of scope.
- Preserve existing module startup import constraints; do not introduce eager top-level standard-library imports that violate them.
- The entire existing repository test suite must continue to pass with zero regressions.