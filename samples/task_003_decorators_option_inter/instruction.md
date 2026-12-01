# Mutually exclusive command-line options

## Problem Description

Add an `exclusive_options` decorator that declares a group of mutually exclusive option parameter names. A command may have multiple such groups. An invocation conflicts when at least two members of any one group were supplied on the command line, regardless of their parsed values.

The decorator must work on either side of `command` and interact correctly with Click’s option parsing, parameter sources, command groups, and normal error handling.

## Acceptance Criteria

- **AC1**: `exclusive_options` can decorate either a callback before it becomes a command or an existing `Command`. Repeated applications declare independent groups, including overlapping groups.
- **AC2**: After successful parsing and before the affected command’s callback runs, reject a group if at least two of its members have source `ParameterSource.COMMANDLINE`. Report all selected members of the first conflicting group, in that group’s name order.
- **AC3**: Selection depends on parameter source, not value. Explicit false-valued flags, equal values, aliases, and repeated occurrences of one option are handled according to their resulting parameter sources; repeated occurrences of one member count as one member.
- **AC4**: Defaults, environment variables, default maps, and prompts do not count as command-line selections. When no group conflicts, invoke the callback normally.
- **AC5**: Groups belong only to the command on which they are declared. Parent and child commands, including commands with identically named parameters, are checked independently.
- **AC6**: Invalid declarations and unresolved option names produce the errors specified below. Options may be attached before or after the exclusivity decorator, provided they are present when invocation begins.
- **AC7**: Existing parsing errors and eager exits retain their normal behavior. A conflict does not invoke the affected command callback; it is handled as a Click `UsageError` in both standalone and non-standalone invocation modes.
- **AC8**: Add tests covering decorator order, multiple and overlapping groups, parameter sources, flags and aliases, invalid declarations, nested commands, and error handling.

## Interface

### Symbols

- `click.decorators.exclusive_options`
- `click.exclusive_options`
- `click.decorators.command`
- `click.command`
- `click.decorators.option`
- `click.option`
- `click.decorators.group`
- `click.group`

### Contract Details

`click.exclusive_options` and `click.decorators.exclusive_options` are the same public function:

- Signature: `exclusive_options(*names: str) -> Callable[[FC], FC]`, where `FC` is a callable or `Command` subtype, matching the existing `option` decorator’s type-preserving convention.
- Each name is the exact Click option parameter name, such as `output_file`, not an option spelling such as `--output-file`. Names are case-sensitive.
- The returned decorator accepts a callback or `Command`, records one group, and returns the same object.
- A group requires at least two distinct, nonempty string names. At the call to `exclusive_options`:
  - Any non-string name raises `TypeError("Exclusive option names must be strings.")`.
  - Fewer than two names, an empty name, or a duplicate name raises `ValueError("An exclusive option group requires at least two distinct nonempty names.")`.
  - If both conditions apply, the `TypeError` takes precedence.
- At the start of an invocation, after the command’s parameters have been assembled but before parsing, each declared name must match exactly one `Option` on that command by parameter name. Otherwise raise `ValueError("Exclusive option name '<name>' must match exactly one option.")`, substituting the offending name literally. Check groups in decorator application order and names in the order passed to the decorator.

For valid declarations:

- Groups are checked in decorator application order: the decorator applied first is checked first. Within a group, names are ordered as passed to `exclusive_options`.
- For the first conflicting group, raise `click.UsageError` associated with that command’s context. Its message is exactly `Options are mutually exclusive: <names>.`, where `<names>` is the conflicting parameter names joined by `, ` in group order. For example, a group declared with names `alpha`, `beta`, `gamma` and all three selected has the message `Options are mutually exclusive: alpha, beta, gamma.`.
- Standalone invocation uses Click’s normal usage-error rendering and exit status. With `standalone_mode=False`, the `UsageError` propagates.
- The conflict check applies to normal command-line invocation after parsing. Parsing a context without invoking its command does not itself raise a conflict. Direct programmatic callback invocation through `Context.invoke` is outside this conflict-check contract.
- Parameter callbacks and other parsing behavior retain their existing timing. A parse error or eager exit that prevents invocation takes precedence over conflict checking.

Existing decorator interfaces remain unchanged, including their existing overloads and public aliases:

- `command(name: str | Callable[..., Any] | None = None, cls: type[CmdType] | None = None, **attrs: Any) -> Command | Callable[[Callable[..., Any]], Command | CmdType]`
- `option(*param_decls: str, cls: type[Option] | None = None, **attrs: Any) -> Callable[[FC], FC]`
- `group(name: str | Callable[..., Any] | None = None, cls: type[GrpType] | None = None, **attrs: Any) -> Group | Callable[[Callable[..., Any]], Group | GrpType]`

The new decorator also applies to `Group` instances and group callbacks under the same rules.

## Compatibility & Out of Scope

- Do not change the existing signatures or ordinary behavior of `command`, `option`, or `group` for commands without exclusive groups.
- Custom command classes that bypass Click’s normal parsing or invocation behavior are outside scope.
- This feature does not require changes to help text or support for mutually exclusive arguments.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that violate them.
- The entire existing repository test suite must continue to pass with zero regressions.