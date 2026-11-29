# US-009 S2 plan: Skip trivial replies

**Purpose**: the S2 implementation plan for US-009, with the alternatives weighed and what could go
wrong. **Audience**: Lucas and the S3-S7 reviewers. **Scope**: client code in
`scripts/claude_speak.py`, its tests and two doc lines; no server change. **Related**:
[story](../../backlog/US-009-verbosity-levels-and-skipping-trivial-replies.md),
[S1 kickoff](US-009-s1-kickoff.md), [pipeline state](../US-009.yaml). **Last Updated**:
2026-11-29, Claude Code.

## Approach

Three additions and one gate line, all in `scripts/claude_speak.py` (stdlib only, as the client
must stay).

1. **`TRIVIAL_REPLIES`**: a frozenset of the nine acknowledgements, next to `is_own_reply`.
   **[CMV]**
2. **`is_trivial(text)`**: `re.sub(r"^[^a-z]+|[^a-z]+$", "", text.lower()) in TRIVIAL_REPLIES`.
   Pure, no IO. "Got it." becomes `got it` (inner space kept); "Done, the tests pass." keeps its
   inner text and misses the set. `[^a-z]` is safe here because every listed word is plain ASCII.
   **[SF]**
3. **`turn_used_tool(transcript)`**: reads the tail, walks back over non-sidechain entries; returns
   True at the first assistant `tool_use` block, False at the first real user prompt
   (`_is_user_prompt`), True when the tail holds no prompt, True on `OSError`. **[REH]**
4. **`_tail_lines(transcript)`**: the tail read moved out of `current_status` so both share it.
   **[DRY]** It drops the first line only when the read started mid-file (offset > 0). Today
   `current_status` always drops it, so on a file shorter than the tail it ignores a whole first
   entry. Harmless there (Claude Code writes a non-prompt first line), but for the tool check a
   first-line prompt matters, so the shared helper fixes it for both.
5. **Gate** in `cmd_hook`, Stop path, the existing last line becomes:

   ```python
   if text and not is_own_reply(text):
       if is_trivial(text) and not turn_used_tool(Path(transcript)):
           return  # a bare "Done." after a chat-only turn is noise
       spawn_worker(data, text, settings, session=session_id, label=label)
   ```

   `transcript` is known to exist at that point (checked a few lines above). The urgent paths
   (`PermissionRequest`, `PreToolUse`) and interjections (`PostToolUse`) return earlier, so AC4
   needs no code.

## Tests (`tests/test_client.py`)

- **`TrivialReplyTest`** (pure): each of the nine words with case, punctuation, markdown and
  emoji variants (`"DONE!"`, `"**Done.**"`, `"Done ✅"`, `"OK 👍"`, `` "`ok`" ``, `"Got it."`);
  not trivial: `"Yes."`, `"No."`, `"Done, the tests pass."`, `"OK. I also fixed the import."`,
  `""`.
- **`TurnToolTest`** (fixtures): `turn.jsonl` (tool in the turn) True; `meta_entry.jsonl` (no tool,
  ends "Done.") False; a temp transcript with a tool only before the last prompt False; a prompt
  as the very first line with no tool False (covers the `_tail_lines` fix); no prompt in the tail
  (`TRANSCRIPT_TAIL` patched small) True; a missing file True.
- **Hook level** (reuses `PromptHushTest.run_hook`, as `LanesTest` does): a trivial reply over
  `meta_entry.jsonl` spawns no worker; over `turn.jsonl` it spawns one; a non-trivial reply over
  `meta_entry.jsonl` spawns one; `PreToolUse` and `PermissionRequest` with a trivial-looking text
  still spawn (AC4); `PostToolUse` interjection path unchanged (existing `LanesTest`).
- Existing `LanesTest.test_a_reply_is_normal` sends "Done." over an empty transcript: no prompt in
  the tail, so it is still spoken and the test stays green unchanged.
- Existing `current_status` tests must stay green after the `_tail_lines` move.

## Docs

- README "Fork additions": one bullet, "Bare acknowledgements are skipped".
- CLAUDE.md hook flow, `Stop` bullet: one sentence on the gate.

## Alternatives considered

| # | Alternative | Why not |
| - | ----------- | ------- |
| A1 | Skip in the worker (`cmd_worker`) instead of the hook | A worker process is spawned for nothing; AC1 says no worker. The hook is where the text and transcript path already are |
| A2 | Skip short replies by length (say under 15 characters) | Drops "Yes." and "No." and short real answers ("Port 8080."); the groomed decision is a fixed list |
| A3 | Ask the summary model whether a reply is trivial | A `claude -p` call per reply; slow and costly for a one-word check |
| A4 | Count tools from the `Stop` event payload | The event carries no tool list; the transcript is the only record |
| A5 | Read the whole transcript (as `last_response` does) | Cost grows with the session; the tail bound already serves interjections |
| A6 | Leave `current_status` alone and write a second tail reader | Duplicates the read; the first-line quirk would differ between the two |
| A7 | A setting to turn the skip off | Out of scope by decision (backlog review and grooming); `/speak` reads any reply on demand |
| A8 | Strip with `speakable()` before the check | Leaves emoji and trailing punctuation; the non-letter trim is shorter and covers both |

## What could go wrong

| # | Risk | Guard |
| - | ---- | ----- |
| W1 | A real answer is skipped | Whole-text match on a nine-word list; yes/no excluded; any tool in the turn speaks; tests list the near misses |
| W2 | The tool check misses a tool (format change, entry outside the tail) | No prompt in the tail speaks; unreadable file speaks; the fixture mirrors the real `tool_use` block shape (checked against a live transcript at S3) |
| W3 | The `_tail_lines` move changes `current_status` | Existing interjection tests stay green; the only change is keeping a whole first line of a short file |
| W4 | An exception in the hook ends the Stop path silently | `OSError` caught; JSON errors skipped per line; non-dict entries guarded as in `current_status` |
| W5 | Hook latency | Tail read only for trivial text (rare); measured at S3 against the 50 ms budget |
| W6 | A `Stop` hook re-entry (Claude continues after a blocking Stop hook) makes the "turn" look tool-free | The walk stops at the last real prompt, so earlier tool calls of the same prompt still count |
| W7 | Upstream merge friction | One constant, three small functions, one gate; nothing renamed in shared code except the tail helper |

## Verification at S3

- `python3 -m unittest discover tests`, exit 0.
- Mutation checks: gate removed; `turn_used_tool` returning False on no prompt; trim back to
  trailing punctuation; `_tail_lines` dropping line 1 always. Each must fail a test.
- One live check: a real transcript from this machine, a chat-only "OK." turn and a tool turn,
  through `claude-speak hook` with a private `CLAUDE_SPEAK_DATA` and a logging player.

## Deviation from S1

None; S1 decisions applied as recorded.
