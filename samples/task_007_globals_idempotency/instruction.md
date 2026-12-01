# Context-scoped idempotent help text

## Problem Description

Help formatters cannot currently suppress repeated text by key within a snapshot of the active context stack. Add a context-chain snapshot API and a formatter method that writes text once per key and context-chain identity.

## Acceptance Criteria

- **AC1**: `get_context_chain()` returns an immutable tuple containing the calling thread’s active contexts in bottom-to-top stack order. It returns an empty tuple when no context is active, whether the stack has never been created or has been emptied.
- **AC2**: A snapshot retains the context objects present when it was taken and does not change when contexts are subsequently pushed or popped. Taking a snapshot does not modify the stack.
- **AC3**: For each formatter instance, `write_text_once` calls `write_text` on the first call for a given key and context chain. Subsequent calls for that pair do nothing, even when their text differs.
- **AC4**: Context chains are the same only when they have the same length and contain the same context objects by identity in the same order. Repeated occurrences of a context are significant. Context equality must not substitute for identity.
- **AC5**: Different chains have independent recorded keys. Returning to a previously used chain preserves its recorded keys, including for the empty chain. Records on one formatter do not affect another formatter.
- **AC6**: A direct call to `write_text` retains its existing behavior and neither consults nor changes the records used by `write_text_once`.
- **AC7**: If `write_text` raises during a `write_text_once` call, the exception propagates unchanged and that call does not record the key as written.
- **AC8**: Add tests covering snapshots, stack transitions, chain identity, formatter isolation, differing text for a repeated key, and failure of `write_text`. The entire existing repository test suite must continue to pass without regression.

## Interface

### Symbols

- `click.globals.get_current_context`
- `click.globals.push_context`
- `click.globals.pop_context`
- `click.globals.get_context_chain`
- `click.formatting.HelpFormatter.write_text`
- `click.formatting.HelpFormatter.write_text_once`

### Contract Details

- `get_current_context(silent: bool = False) -> Context | None`: Existing overload behavior remains unchanged: the default call returns a `Context` or raises `RuntimeError` with the exact message `There is no active click context.`; `silent=True` returns `None` when no context is active.
- `push_context(ctx: Context) -> None`: Existing stack behavior remains unchanged.
- `pop_context() -> None`: Existing stack behavior and exceptions remain unchanged.
- `get_context_chain() -> tuple[Context, ...]`: Returns the calling thread’s stack snapshot as described above. It takes no parameters and does not raise merely because no context is active.
- `HelpFormatter.write_text(self, text: str) -> None`: Existing formatting and output behavior remains unchanged.
- `HelpFormatter.write_text_once(self, key: str, text: str) -> None`: Uses string equality for keys and context-object identity for chains. On a first call for the pair, it passes `text` to that formatter’s `write_text`; otherwise it produces no output. An empty string is a valid key. No new validation exception or exception message is specified; exceptions from `write_text` propagate unchanged.

The chain used by `write_text_once` is the calling thread’s chain at the time of the call. Sequential use of the same formatter from different threads with identical chains uses the same recorded pair.

## Compatibility & Out of Scope

- This task does not add a reset API or change existing `write_text` semantics.
- Concurrent or reentrant calls to the same formatter are outside the scope of this contract.
- Do not introduce eager top-level standard-library imports that violate the repository’s existing startup import constraints.
- The entire existing repository test suite must continue to pass with zero regressions.