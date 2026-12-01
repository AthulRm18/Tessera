# Scoped scripted answers for prompts

## Problem Description

Add a context-managed way to supply scripted answers to Click prompts. A scope belongs to a `Context` and is available to that context and its descendants while active. `prompt` and `confirm` consume answers in FIFO order before falling back to terminal input.

Scripted input must participate in the existing prompt conversion, validation, confirmation, and abort behavior. Nested scopes take precedence without destroying outer scopes.

## Acceptance Criteria

- **AC1**: `Context.with_prompt_answers` creates a scope of answer queues keyed by exact prompt text. Answers are consumed in order and are not removed from or otherwise mutated in the caller’s mapping or sequences.
- **AC2**: `prompt` and `confirm` use an available scripted answer in place of one terminal read. Empty and invalid answers consume an entry and follow the existing default, retry, conversion, validation, and abort rules.
- **AC3**: Prompt confirmation reads use their own prompt-text key. A confirmation mismatch follows existing behavior, including retrying the original prompt.
- **AC4**: A scope applies to its owning context and descendant contexts, including descendants created before the scope was entered. Scopes on unrelated contexts do not apply. Nested applicable scopes are searched according to the precedence in the Interface contract and are restored after normal or exceptional exit.
- **AC5**: When no applicable scripted answer is available, the existing terminal input path is used, including its interrupt and EOF behavior. Calls without an active Click context retain their existing behavior.
- **AC6**: Scripted answers are not echoed, including for hidden input. Prompt display, error output, stream selection, and hidden-input error masking follow the Interface contract.
- **AC7**: The behavior also applies to prompts initiated by existing command and option machinery in `src/click/core.py`, without changing those APIs.
- **AC8**: Add tests covering FIFO consumption, retries and defaults, confirmation and abort, nested and child contexts, terminal fallback, hidden input, and command or option prompting.

## Interface

### Symbols

- `click.Context`
- `click.Context.with_prompt_answers`
- `click.prompt`
- `click.confirm`

### Contract Details

#### `Context.with_prompt_answers`

Signature:

`Context.with_prompt_answers(self, answers: collections.abc.Mapping[str, collections.abc.Sequence[str]]) -> typing.ContextManager[None]`

- `answers` maps prompt-text keys to sequences of raw input strings. Each key and each answer must be a `str`; a sequence itself must not be a `str` or `bytes`.
- Validation and copying occur when the returned context manager is entered. Invalid input raises `TypeError` with the exact message `answers must be a mapping of strings to sequences of strings`. No scope is activated on validation failure.
- The context manager yields `None`. Each returned manager is single-use; a second entry raises `RuntimeError` with the exact message `prompt answer scope cannot be entered more than once`.
- Entering the manager does not itself make `self` the current Click context. Its scope is applicable when the current Click context is `self` or a descendant of `self`.
- For each read, search applicable active scopes from most recently entered to least recently entered. Use the first scope with a remaining answer for that key. A missing or exhausted queue does not block searching an outer scope. If no scope has an answer, read from the terminal.
- Exiting removes that scope even if the body raises. Unconsumed entries in the exited scope are discarded; outer scopes retain their remaining entries.

#### `prompt`

Existing signatures and defaults remain unchanged:

`prompt(text: str, default: str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: None = None, value_proc: None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True) -> str`

`prompt(text: str, default: V | str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: ParamType[V, str] | type[V] | None = None, value_proc: typing.Callable[[str], V] | None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True) -> V`

- The initial read is keyed by the exact `text` argument, before adding choices, defaults, or `prompt_suffix`.
- A confirmation read is keyed by the custom `confirmation_prompt` string, or by the translated `Repeat for confirmation` text when `confirmation_prompt` is `True`. Formatting and suffixes are not part of the key.
- Scripted strings are processed exactly as input strings would be, including empty-input handling, `value_proc` or type conversion, `UsageError` retries, and raw-value confirmation comparison.
- Existing diagnostic formats remain unchanged, including `Error: {message}` and `Error: The two entered values do not match.` in the default locale. Hidden-input validation errors retain the existing masking behavior.

#### `confirm`

Existing signature and defaults remain unchanged:

`confirm(text: str, default: bool | None = False, abort: bool = False, prompt_suffix: str = ": ", show_default: bool = True, err: bool = False) -> bool`

- Each read is keyed by the exact `text` argument, before default display or suffix formatting.
- Scripted strings undergo the existing whitespace stripping, case normalization, yes/no interpretation, default handling, and retry behavior.
- Invalid input retains the existing diagnostic `Error: invalid input` in the default locale. A negative result with `abort=True` raises the existing `click.Abort` exception.

#### Output for scripted reads

- Display the same formatted prompt that the corresponding terminal read would display, on the stream selected by `err`, with the same ANSI stripping behavior. Do not append an extra newline.
- Do not echo the scripted answer or invoke the terminal input function for that read. Existing diagnostics may still describe invalid visible input; hidden-input diagnostics must retain existing masking.
- Subsequent diagnostics and prompts use their existing output formats and stream selection.

## Compatibility & Out of Scope

- Do not add parameters to `prompt`, `confirm`, or command and option APIs.
- Scripted answers are strings representing individual terminal reads, not pre-converted values or simulated interrupts.
- Preserve existing prompt behavior when no applicable scope is active or when its queues are exhausted.
- Preserve existing startup import constraints; do not introduce eager top-level standard-library imports that violate repository import tests.
- The entire existing repository test suite must continue to pass with zero regressions.