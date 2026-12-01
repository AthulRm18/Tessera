# Mutually exclusive option groups

## Problem Description

Add a decorator that declares mutually exclusive groups of option parameter names on a command callback. After Click processes the command’s parameters, reject an invocation when two or more members of a group have a command-line or environment parameter source.

The declaration must work with existing command and option decorators, while enforcement must use Click’s parameter-source information in `core.py`. Defaults, default maps, and prompts are not explicit selections.

## Acceptance Criteria

- **AC1**: `mutually_exclusive_options` declares one group on a callback. Multiple declarations create independent groups, which may overlap. Declarations work in any order relative to `option` and `argument` decorators on the callback, provided they are applied before `command` or `group` constructs the command.
- **AC2**: Command construction validates every declared name against the completed explicit parameter list, including parameters supplied through `params`. Unknown names, argument names, and ambiguous names are rejected with the specified exceptions.
- **AC3**: After parameter processing, a group conflicts when at least two distinct members have `COMMANDLINE` or `ENVIRONMENT` as their recorded parameter source. A conflict prevents the command callback from running and raises the specified usage error.
- **AC4**: `DEFAULT`, `DEFAULT_MAP`, and `PROMPT` sources do not count, regardless of their values. An explicit source counts even if its value is false, empty, or otherwise equal to a default. Repeated occurrences of one option count as one selected member.
- **AC5**: Enforcement works for flags, options with environment variables, options with `expose_value=False`, and options with callbacks. Parameter processing retains its existing behavior; parameter callbacks may have run before a conflict is reported.
- **AC6**: Existing eager help and version exits take precedence over conflict enforcement. Resilient parsing does not report group conflicts.
- **AC7**: Group commands and nested commands enforce only the declarations belonging to the command being parsed. Existing behavior remains unchanged for commands without declarations.
- **AC8**: Add tests covering declaration validation, multiple and overlapping groups, source combinations and precedence, decorator ordering, `params`, eager exits, resilient parsing, and nested commands. The entire existing repository test suite must continue to pass without regression.

## Interface

### Symbols

- `click.mutually_exclusive_options`
- `click.decorators.mutually_exclusive_options`
- `click.command`
- `click.decorators.command`
- `click.option`
- `click.decorators.option`
- `click.group`
- `click.decorators.group`

### Contract Details

- The new decorator is available from both `click` and `click.decorators`:

  **`mutually_exclusive_options(*names: str) -> Callable[[F], F]`**

  `F` is a callable type. There are no defaults for `names`; each positional value is an option’s internal parameter name, such as `output_file`, not a command-line spelling such as `--output-file`. Names are matched exactly and case-sensitively against `Parameter.name`.

- A declaration requires at least two distinct, nonempty string names. Validation occurs when `mutually_exclusive_options` is called:
  - A non-string name raises `TypeError` with exactly `Option names must be strings.`
  - Fewer than two names, an empty name, or a repeated name raises `ValueError` with exactly `A mutually exclusive option group requires at least two distinct nonempty names.`
  - If both conditions apply, the non-string error takes precedence.

- The returned decorator accepts a callback and returns that callback with the declaration attached. Applying it to an already constructed `Command`, including a `Group`, raises `TypeError` with exactly `Mutually exclusive option groups must be declared on a callback.`

- During command construction, validate groups in decorator application order, with each group’s names checked in the order supplied. A name must resolve to exactly one explicitly configured parameter, and that parameter must be an `Option` or subclass. Automatically generated help options are not part of this validation unless explicitly configured as parameters.
  - No matching parameter: `ValueError` with `Unknown option parameter: {name!r}.`
  - Exactly one matching parameter that is not an option: `ValueError` with `Parameter is not an option: {name!r}.`
  - More than one matching parameter: `ValueError` with `Ambiguous option parameter: {name!r}.`
  - In these formats, `{name!r}` means Python’s `repr` of the supplied name.

- Enforcement uses the recorded source for each named parameter after parameter processing. If several groups conflict, report the first conflicting group in decorator application order. Include all explicitly selected members of that group, in the group’s declared name order.

- Raise Click’s `UsageError` with the exact message `Mutually exclusive options selected: {names}.`, where `{names}` is the selected names’ Python `repr` values joined by `, `. For example, selecting `alpha` and `beta` produces the message `Mutually exclusive options selected: 'alpha', 'beta'.` Normal Click CLI handling renders the message with its existing `Error: ` prefix and usage-error exit status of 2.

- Existing signatures and behavior remain intact:
  - `command(name: str | Callable[..., Any] | None = None, cls: type[CmdType] | None = None, **attrs: Any) -> Command | Callable[[Callable[..., Any]], Command | CmdType]`
  - `option(*param_decls: str, cls: type[Option] | None = None, **attrs: Any) -> Callable[[FC], FC]`
  - `group(name: str | Callable[..., Any] | None = None, cls: type[GrpType] | None = None, **attrs: Any) -> Group | Callable[[Callable[..., Any]], Group | GrpType]`

  Existing overloads remain supported. `CmdType` and `GrpType` are bounded by `Command` and `Group`, respectively; `FC` is bounded by a callable or `Command`.

## Compatibility & Out of Scope

- This feature declares groups through the decorator, not a new keyword on `command` or `option`.
- It does not change option value precedence, prompt behavior, parameter callbacks, help text, or version output.
- Direct programmatic callback invocation that bypasses command parameter parsing is outside the enforcement contract. Custom command subclasses that replace normal parsing without preserving its behavior are also outside scope.
- Preserve startup import constraints; do not add eager top-level standard-library imports that violate existing startup tests.
- The entire existing repository test suite must continue to pass with zero regressions.