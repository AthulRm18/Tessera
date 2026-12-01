# Share Confirmed Answers Across a Command Chain

## Problem Description

Add an opt-in confirmation cache shared by commands in one Click context chain. A root command enables it through `context_settings={"cache_confirmations": True}`. While that root context is active, calls to `confirm` reuse explicit yes/no answers for the same question text.

The cache belongs to the root context, not to an individual command. It is discarded when that context closes. Outside an enabled root context, `confirm` retains its existing behavior.

## Acceptance Criteria

- **AC1**: A root command can enable confirmation caching with the `cache_confirmations` context setting. The default is disabled.
- **AC2**: Within an enabled root context, an explicit valid answer to `confirm` is cached by the exact `text` argument. Subsequent calls with the same text return that answer without prompting or writing prompt output.
- **AC3**: The answer is shared across the root and its descendant contexts, including separate commands in a chained command invocation. Closing a descendant context does not discard the root’s cache.
- **AC4**: An explicit negative answer is cached even when the call that receives it raises `Abort` because `abort=True`. A cached negative answer also raises `Abort` when a later call has `abort=True`; it returns `False` when that call has `abort=False`.
- **AC5**: An answer selected by pressing Enter for a default is not cached, including when it causes an abort. Invalid input is not cached and continues to produce the existing error and retry behavior. A later explicit valid answer after invalid input is cached.
- **AC6**: Cache keys are case-sensitive exact question text. Other `confirm` arguments do not distinguish cache entries. A cached answer takes precedence over a later call’s default and display settings.
- **AC7**: Closing the root context discards its cached answers. A subsequent invocation or independently rooted context starts with an empty cache. Calls without an active enabled root context behave as before.
- **AC8**: Add tests covering enabled and disabled roots, chained commands, positive and negative answers, default and invalid input, abort behavior, exact-text keys, and cache cleanup.

## Interface

### Symbols

- `click.confirm`
- `click.core.Context`
- `click.core.Context.__init__`

### Contract Details

- `click.confirm(text: str, default: bool | None = False, abort: bool = False, prompt_suffix: str = ": ", show_default: bool = True, err: bool = False) -> bool`
  - Its signature remains unchanged.
  - Explicit input is recognized using the existing case-insensitive, whitespace-stripped forms: `y` and `yes` mean `True`; `n` and `no` mean `False`.
  - An empty stripped input uses a non-`None` default without caching it. With `default=None`, it remains invalid input.
  - Invalid input emits the existing localized message `Error: invalid input` followed by a newline, to the stream selected by `err`, and retries.
  - A cache hit performs no input read and emits no prompt or confirmation output, regardless of `prompt_suffix`, `show_default`, or `err`.
  - A negative result with `abort=True` raises `click.exceptions.Abort()` with no message, whether the result is newly entered, defaulted, or cached. Existing interruption and EOF behavior remains unchanged.

- `click.core.Context.__init__(self, command: Command, parent: Context | None = None, info_name: str | None = None, obj: t.Any | None = None, auto_envvar_prefix: str | None = None, default_map: cabc.MutableMapping[str, t.Any] | None = None, terminal_width: int | None = None, max_content_width: int | None = None, resilient_parsing: bool = False, allow_extra_args: bool | None = None, allow_interspersed_args: bool | None = None, ignore_unknown_options: bool | None = None, help_option_names: list[str] | None = None, token_normalize_func: t.Callable[[str], str] | None = None, color: bool | None = None, show_default: bool | None = None, cache_confirmations: bool = False) -> None`
  - `cache_confirmations` is also accepted through a command’s existing `context_settings` mapping.
  - The root context’s setting controls caching for its entire context chain. A descendant’s setting neither enables caching for a disabled root nor disables caching for an enabled root.
  - The cache is scoped to the root context and is discarded when that root closes. If the same context is subsequently used again, it starts with no cached answers.
  - The supported setting values are `True` and `False`; behavior for other values is not part of this contract.

## Compatibility & Out of Scope

- Do not change the public `confirm` signature or the existing prompt formatting and input behavior on cache misses.
- Do not cache answers from `prompt` or its confirmation-prompt feature, persist answers across invocations, or add a public cache-management API.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that violate them.
- The entire existing repository test suite must continue to pass with zero regressions.