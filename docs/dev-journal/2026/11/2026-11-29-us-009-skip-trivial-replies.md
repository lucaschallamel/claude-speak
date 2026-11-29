---
entry_date: 2026-11-29
author: 'Lucas Challamel'
focus_area: 'US-009: skip speaking a bare acknowledgement after a turn with no tool call'
status: completed
session_duration: 'one long session, 2026-11-29'
tags: [us-009, stop-hook, trivial-replies, transcript, turn-detection, cu-pipe, fresh-review, mutation-testing]
version: '1.0.0'
last_updated: '2026-11-29'
maintained_by: 'Lucas Challamel'
---

**Session summary**: US-009 stops the `Stop` hook from speaking a bare "Done.", "OK" or "Got it."
when the turn ran no tool, and finding where a turn starts in the transcript took four rounds of
review against real transcripts.

## Why (High-Level Context)

A reply such as "Done." after a chat-only exchange adds nothing, yet it took a worker, a server call
and a few seconds of voice. Story:
[US-009](../../../roadmap/backlog/US-009-verbosity-levels-and-skipping-trivial-replies.md), issue
#9. The 2026-11-16 backlog review dropped the verbosity levels and the setting; the 2026-11-29
grooming narrowed the story to one point: a fixed list of acknowledgements, "Yes" and "No" always
spoken, and any tool in the turn means speak.

**Session objectives**:

- Skip a bare acknowledgement when the turn used no tool, with no worker spawned (AC1).
- Speak the same reply after a tool turn (AC2), and everything else (AC3).
- Never touch questions, permission prompts, interjections or `/speak` (AC4).
- Unit tests with fixture transcripts (AC5).

## How (The Journey)

### S1: two decisions before any code

The groomed rule said "the whole tail counts as the turn" when no user prompt is in the 256 KB tail.
That fails toward silence: one large tool result can push the `tool_use` out of the tail. Lucas
chose to speak in that case, and when the transcript cannot be read. The AC said "trailing
punctuation", which would still speak "**Done.**" or "Done ✅"; Lucas chose to strip every
non-letter at both ends.

### S3: one text check, one transcript check, one gate

All in `scripts/claude_speak.py`, stdlib only:

- `TRIVIAL_REPLIES` and `is_trivial`: lowercase, trim non-letters at both ends, look up the set.
- `turn_used_tool`: walk the tail backwards to the last real prompt (`_is_user_prompt`); a tool
  call or tool result on the way means a tool turn.
- `_tail_lines`: the tail read moved out of `current_status` so both share it. It now keeps the
  first line of a file shorter than the tail, which `current_status` used to drop.
- The gate sits just before `spawn_worker` in the `Stop` path. The text check runs first, so a long
  reply never reads the transcript. The urgent paths return earlier, so AC4 needed no code.

### What each review found

The interesting work was in the reviews, each run by a fresh subagent given only paths.

- **S4 (code review)**: a message typed while Claude works is logged after a tool step, so the
  "last real prompt" was mid-turn and hid the turn's tools. A scan of 150 local transcripts found
  72 such prompts. Fix: a prompt directly after a tool step does not start the turn. Server tools
  (`server_tool_use`) were counted too.
- **S5 (architecture and security)**: the trim regex `^[^a-z]+|[^a-z]+$` is quadratic on a long run
  of non-letters (the reviewer measured 46.8 s at 100k characters). Fix: `TRIVIAL_MAX_CHARS = 40`
  is checked before the regex. Malformed entries (a string where a dict was expected) now count as
  a tool turn instead of raising.
- **S7 (Definition of Done)**: the S4 fix only covered 43 of the 72 cases. In the other 29 a
  `queue-operation` or `attachment` entry sat between the tool step and the prompt. Fix: look past
  entries that are neither user nor assistant. My re-scan then found one tool step behind a 1.4 MB
  attachment, outside the tail; a prompt at the top of a cut tail now counts as a tool turn.

After the S7 fixes the reviewer replayed 3,476 end-of-turn points from 150 transcripts: no tool turn
was taken for chat-only, and 24 of 562 chat-only turns are spoken (20 by the S1 rule, 4 by the
cut-tail rule). In doubt, speak.

**Dead end**: treating several prompts in a row as mid-turn. Of 28 such chains with no tool after
them in 400 transcripts, 26 were an interrupted tool ("[Request interrupted by user for tool
use]") followed by a new prompt. That really is a new turn, so the code keeps skipping there, and a
test pins it.

**My own slip**: the S6 commit duplicated the tail of the pipeline YAML because a string search for
`pr_readiness:` matched the key under `closure_checks` first. Repaired in the next commit. Anchor
top-level keys with a leading newline.

### Principle codes

- **[SF]** one gate, three small functions, no setting.
- **[REH]** every unknown (no prompt, cut tail, unreadable or malformed transcript) speaks.
- **[DRY]** one tail reader for interjections and the tool check.
- **[TST]** 13 mutations at S4 and S5 and 3 at S7, each caught by a test.

## Final State & Next Steps

- 209 tests pass, including the bare-CI run with numpy and kokoro_onnx blocked (17 skipped); ruff
  is clean with defaults and with `E4,E7,E9,F,I`.
- The hook stays observe-only: exit 0, no stdout. A live `Stop` with "Okay." over a chat-only
  transcript spawned no worker and took 142-173 ms in total, process start included.
- The branch is not pushed. Next: S9 close docs, then S10 push and PR, merged only on Lucas's
  approval, then the post-merge close.
- Not checked live: a tool turn, which would start the server and download the model in a fresh
  data dir. Hook tests cover it.
- French acknowledgements stay out (US-010, parked).

## Reflection

- Real transcripts beat assumptions three times. The fixtures were right about the format and
  wrong about the order of entries. A scan of local transcripts belongs in every check that reads
  the transcript.
- A fresh reviewer given the story's own numbers ("72 such entries") checked them and found the
  fix covered 60 % of them. An author's self-check would not have.
- The cost of "in doubt, speak" is now measured (4.3 % of chat-only turns), so the choice can be
  revisited with numbers if it ever annoys.
