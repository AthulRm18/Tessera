# Ambient context fallback for choice matching

## Problem Description

`Choice.convert` and `Choice.shell_complete` use a supplied Click context when normalizing choices. When their `ctx` argument is `None`, they should instead use the current context, if one is active. An explicitly supplied context must take precedence over the ambient context.

This behavior must respect the context stack in `click.globals`: a nested context is current until it is popped, after which the previous context is current again.

## Acceptance Criteria

- **AC1**: When `Choice.convert` or `Choice.shell_complete` receives `ctx=None`, it uses the current context for choice normalization if one is active. If none is active, it preserves its existing no-context behavior.
- **AC2**: A non-`None` `ctx` passed to either method takes precedence over the current context, even when the two contexts have different normalization functions.
- **AC3**: With nested pushed contexts, both methods use the innermost context for fallback normalization. After it is popped, both use the restored outer context. After the final context is popped, both preserve existing no-context behavior.
- **AC4**: The effective context is used consistently to normalize the input and the candidate choices. Existing case-sensitivity rules, choice ordering, collision handling, conversion return values, and completion item behavior remain unchanged.
- **AC5**: Calling either method does not push, pop, replace, or otherwise alter the active context stack. Context lookup retains its existing thread-local behavior.
- **AC6**: Add tests covering conversion and completion with no active context, an ambient context, an explicit context competing with an ambient context, and nested contexts before and after popping. Cover both matching and non-matching inputs.

## Interface

### Symbols

- `get_current_context`
- `push_context`
- `pop_context`
- `Choice.convert`
- `Choice.shell_complete`

### Contract Details

`Context` and `Parameter` refer to Click core types; `ParamTypeValue` is the choice value type, and `CompletionItem` is Click’s completion item type.

- `get_current_context(silent: bool = False) -> Context | None`
  - Returns the innermost active context. With no active context, returns `None` if `silent=True`; otherwise raises `RuntimeError` with the exact message `There is no active click context.`
  - Its existing overloads and public behavior remain unchanged.
- `push_context(ctx: Context) -> None`
  - Pushes `ctx` as the current context. Its existing behavior remains unchanged.
- `pop_context() -> None`
  - Removes the current context, restoring the previous context if present. Its existing behavior, including errors when no context can be popped, remains unchanged.
- `Choice.convert(self, value: Any, param: Parameter | None, ctx: Context | None) -> ParamTypeValue`
  - When `ctx` is `None`, uses the current context, if any, for choice normalization. Otherwise uses the supplied `ctx`.
  - Returns the same original choice value that existing matching rules select. Existing conversion failure types and messages remain unchanged.
- `Choice.shell_complete(self, ctx: Context | None, param: Parameter, incomplete: str) -> list[CompletionItem]`
  - Accepts `None` for `ctx` and applies the same context precedence as conversion to normalization of `incomplete` and the choices.
  - Returns completion items according to existing prefix-matching and ordering behavior.

No new exception messages or CLI output formats are introduced.

## Compatibility & Out of Scope

- This change concerns context fallback for choice conversion and completion; it does not change context stack operations or other parameter types.
- Direct calls to choice normalization outside these two operations are out of scope.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that regress startup behavior.
- The entire existing repository test suite must continue to pass with zero regressions.