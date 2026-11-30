# Group options in command help

## Problem Description

Add an optional `help_option_groups` keyword to `Command` so command help can display options in named, ordered sections. The mapping assigns option parameter names to section headings. Options not assigned to a section remain in the default Options section.

Grouping affects help display only. It must not change parsing or shell completion.

## Acceptance Criteria

- **AC1**: When `help_option_groups` is `None`, command help formatting remains unchanged.
- **AC2**: When it is set, help renders nonempty named sections in mapping order. Within each section, options appear in the order of their parameter names in the corresponding list.
- **AC3**: After the named sections, help renders a default Options section for unlisted visible options, in their normal order. This includes the generated help option when it is present and unlisted. Omit any section that has no help rows.
- **AC4**: Listed hidden options remain hidden. They count as known names for validation but do not produce help rows.
- **AC5**: During help generation, reject an unknown option parameter name or a name listed more than once with the `ValueError` specified below. Validation includes names assigned to otherwise empty or hidden-only sections.
- **AC6**: Grouping does not change usage, help text, epilog, non-option help records, command listings, parsing, or shell completion, except for the specified placement of option help rows. Existing help-generation method overrides retain their normal dispatch behavior.
- **AC7**: The entire existing repository test suite continues to pass without regression. Do not introduce eager top-level standard-library imports that violate existing startup import constraints.

## Interface

### Symbols

- `Command.__init__`
- `Command.format_options`
- `Command.format_help`

### Contract Details

All symbols are in `click.core`. The constructor signature is:

`Command.__init__(self, name: str | None, context_settings: cabc.MutableMapping[str, t.Any] | None = None, callback: cabc.Callable[..., t.Any] | None = None, params: list[Parameter] | None = None, help: str | None = None, epilog: str | None = None, short_help: str | None = None, options_metavar: str | None = "[OPTIONS]", add_help_option: bool = True, no_args_is_help: bool = False, hidden: bool = False, deprecated: bool | str = False, *, help_option_groups: cabc.Mapping[str, list[str]] | None = None) -> None`

The existing help method signatures remain:

- `Command.format_options(self, ctx: Context, formatter: HelpFormatter) -> None`
- `Command.format_help(self, ctx: Context, formatter: HelpFormatter) -> None`

`help_option_groups` is an ordered mapping from literal section headings to lists of option **parameter names**, not option spellings. Mapping iteration order determines section order; list order determines the order of named options. An empty mapping is valid.

Names are matched against option parameters available to the command for the help context, including the generated help option when present. Its reserved parameter name is `_click_default_help`; it may be explicitly grouped. Arguments are not valid option names. If multiple option parameters have the same name, a single listing assigns all of them to that section in their normal relative order.

For validation, visit names in mapping and list order. For each name, report a duplicate before checking whether that occurrence is known. The first encountered error raises:

- Unknown name: `ValueError` with message `Unknown option parameter name: {name!r}`
- Repeated name: `ValueError` with message `Option parameter name listed more than once: {name!r}`

Here `{name!r}` is the Python `repr` of the supplied name. Validation occurs during help generation, not construction, parsing, or shell completion.

Named sections use the supplied heading followed by `:` and use the existing help formatter’s section and option-row layout, including its indentation, spacing, wrapping, and help text. The default Options section uses the existing localized heading and formatter behavior. A supplied heading may itself be `Options`; if unlisted rows remain, the named and default sections are separate. Non-option help rows retain their existing section and relative order among the remaining rows.

## Compatibility & Out of Scope

- Existing constructor arguments and their positional behavior remain compatible; the new argument is keyword-only.
- This feature does not add grouping for arguments or subcommands, change option declarations, or alter completion candidates or order.
- Inputs outside the declared `help_option_groups` types are out of scope.
- The entire existing repository test suite must continue to pass with zero regressions.