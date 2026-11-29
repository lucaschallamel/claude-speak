# US-009 S1 kickoff: Skip trivial replies

**Purpose**: S1 evidence for US-009: scope review, AC quality, feasibility, risks and the challenge
log. **Audience**: Lucas and later pipeline stages. **Scope**: the story as groomed on 2026-11-29;
the parked `chime` and `detailed` levels are out. **Related**:
[story](../../backlog/US-009-verbosity-levels-and-skipping-trivial-replies.md), issue
[#9](https://github.com/lucaschallamel/claude-speak/issues/9), [pipeline state](../US-009.yaml).
**Last Updated**: 2026-11-29, Claude Code.

## Context read

- Story file, issue #9 and its two comments (2026-11-16 backlog review, 2026-11-29 grooming), both
  already in the story.
- `scripts/claude_speak.py`: `cmd_hook` Stop path (lines 723-818), `is_own_reply` (118),
  `_is_user_prompt` (302), `current_status` (320, the tail reader to copy), `TRANSCRIPT_TAIL` (60),
  `speakable` (384), `spawn_worker` (701).
- No ADR applies. No dependency on another open story.

## Review

### A. Scope

- [x] Bounded: one pure text check, one transcript tail read, one gate before `spawn_worker`.
- [x] No creep: no setting, no server change, no new hook.
- [x] Dependencies: none open. Uses existing helpers only.
- [x] Size fits 1 point.

### B. Requirements

- [x] AC1-AC4 state observable outcomes (spoken or not, worker spawned or not).
- [x] AC5 names the cases. Updated at S1 for the two decisions below.
- [x] Non-functional: hook latency about 50 ms, no extra cost for long replies.
- [x] Edge cases now covered: markdown and emoji around the word, a tail with no user prompt, an
  unreadable transcript.

### C. Feasibility

- [x] `last_assistant_message` (or `last_response`) already gives the text before the gate.
- [x] Tool turns are visible in the transcript: assistant entries hold `tool_use` content blocks;
  tool results are `user` entries with `tool_result` blocks, which `_is_user_prompt` already
  rejects.
- [x] Sidechain (subagent) entries are skipped as in `current_status`; the parent's `Agent`
  `tool_use` is on the main chain, so a subagent turn counts as a tool turn.
- [x] Trust boundary: `scripts/claude_speak.py` is on the list. The change reads a file the hook
  already reads, adds no input surface and prints nothing. Proposed not security-sensitive; S5
  states the trust-boundary line.

### D. Definition of Done

- [x] Unit tests with a fixture transcript (AC5), suite green on Linux and macOS CI.
- [x] Docs: README "Fork additions" line and CLAUDE.md Stop-flow note (decided at S2 how short).

## Decisions at S1 (Lucas, via AskUserQuestion, both the recommended option)

1. **No user prompt in the tail: speak.** A tail of 256 KB with no real user prompt means a long
   turn, which only tools produce. The groomed rule ("the whole tail counts as the turn") could miss
   a `tool_use` pushed out by one large tool result and skip a "Done." after a tool run. An
   unreadable transcript also speaks. Both fail toward today's behaviour.
2. **Trim every non-letter at both ends.** Lowercase, then strip leading and trailing characters
   that are not letters. "**Done.**", "Done ✅", "OK 👍" and "`Done`" are skipped; "Done, the tests
   pass." is still spoken because inner text is kept.

## Implementation plan (detail at S2)

### Phase 1: Text check

- Step 1.1: `TRIVIAL_REPLIES` frozenset and `is_trivial(text)` near `is_own_reply` **[CMV] [SF]**.
- Validation: unit tests for each word, case, markdown, emoji, yes/no, longer replies.

### Phase 2: Tool check and gate

- Step 2.1: `turn_used_tool(transcript)` reads the tail as `current_status` does, walks back to the
  last real user prompt, returns True on a `tool_use` block, on no prompt in the tail and on
  `OSError` **[REH] [DRY]**.
- Step 2.2: in `cmd_hook`, `if is_trivial(text) and not turn_used_tool(...)`: return before
  `spawn_worker`.
- Validation: fixture transcripts (tool in the turn, tool only before the last prompt, no tool, no
  prompt in the tail).

### Phase 3: Testing and quality

- Step 3.1: hook-level tests: no worker spawned for a trivial no-tool reply; spawned otherwise;
  urgent paths unaffected (AC4).
- Step 3.2: full suite `python3 -m unittest discover tests`.

### Phase 4: Documentation and closure

- Step 4.1: README fork additions line; CLAUDE.md hook flow note.
- Step 4.2: memory bank, journal at S8.

### Risk mitigation checkpoints

- After Phase 2: a deliberately broken transcript path still speaks.
- After Phase 3: a mutation check (gate removed, tool check inverted) fails the tests.

### Estimated effort

- Total: about 2 hours. Code 30 min, tests 1 h, docs and pipeline the rest.

## Risk register

| ID | Risk | Probability | Impact | Mitigation |
| -- | ---- | ----------- | ------ | ---------- |
| R1 | A meaningful reply gets skipped (false positive) | Low | Medium | Fixed list, whole-text match only; yes/no excluded; any tool in the turn speaks |
| R2 | Transcript format changes (no `tool_use` blocks) | Low | Low | Fails toward skipping only trivial no-tool turns; unknown format with a prompt and no tool block still skips only acknowledgements |
| R3 | Hook latency grows | Low | Low | Tail read only for trivial text; same 256 KB bound as interjections |
| R4 | An exception in the new code stops the Stop speech | Low | Medium | `OSError` caught and treated as "tool used"; JSON errors skipped per line as in `current_status` |
| R5 | Upstream merge friction | Low | Low | One constant, two small functions, one gate line |

## Challenge Log

**Story**: US-009 | **Profile**: standard | **Entries**: 6

| # | Aspect | Challenge | Disposition | Status |
| - | ------ | --------- | ----------- | ------ |
| 1 | Scope stress-test | Should French acknowledgements ("d'accord", "c'est fait") be on the list, since Lucas sometimes writes in French? | No: multilingual replies are US-010 (CARPARK). The list stays the groomed English one; adding a word later is a one-line change | deferred |
| 2 | AC testability | AC1 says "trailing punctuation": "**Done.**" or "Done ✅" would still be spoken, so the AC does not match the intent | Lucas chose: strip every non-letter at both ends. AC1 and AC5 reworded | resolved |
| 3 | Risk surfacing | With a 256 KB tail and one large tool result, the `tool_use` can fall out of the tail; "whole tail counts as the turn" then skips a "Done." after a tool run | Lucas chose: no user prompt in the tail means speak; an unreadable transcript also speaks. Technical Requirements reworded, AC5 gains the case | resolved |
| 4 | Risk surfacing | An exception in the new hook code would end the Stop path silently (main sends it to stderr) and lose a normal reply | `OSError` is caught and treated as a tool turn; per-line JSON errors are skipped. Test with a missing file | resolved |
| 5 | Dependency freshness | US-006 just changed `cmd_hook` (PermissionRequest, PostToolUse hush). Does the gate interact with the `perm-` marker or the `skip-` marker? | No: both urgent paths return before the Stop tail; the `skip-` check runs before the gate and is unchanged. The gate goes after `is_own_reply`, just before `spawn_worker` | resolved |
| 6 | AC testability | AC4 "interjections are never skipped": interjections come from `PostToolUse`, which returns earlier, so no code is needed; is a test still worth it? | Yes, one hook-level test per urgent path keeps the guarantee if the gate moves later | resolved |

No open entries.
