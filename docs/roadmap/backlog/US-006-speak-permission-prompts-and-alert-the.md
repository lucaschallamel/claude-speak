---
story_id: 'US-006'
story_type: 'user_story'
title: 'Speak permission prompts and alert the avatar'
epic: '3 Smarter speech'
priority: 'High'
story_points: 2
status: 'Done'
assignee: ''
author: 'Claude Code'
created: '2026-11-07'
last_modified: '2026-11-29'
github_issue: 6
---

> [!note]- Progress updates
>
> - **2026-11-29**: [S10_MERGE] Merged as PR #49 (0d9ea2d), CI 4/4 green; issue #6 closed; story Done, card DONE.
> - **2026-11-29**: [S9_CLOSE] AC1-AC5 ticked as met with their evidence; close docs committed; status stays In Progress until the merge.
> - **2026-11-29**: [S8_CAPTURE] Dev journal written; memory bank updated (activeContext rolled, patterns, anti-patterns, tmux probe recipe); README lanes bullet names permission prompts and the faster start.
> - **2026-11-29**: [S7_CRITICAL_REVIEW] Fresh DoD verification PASS (29 pass, 0 fail, 4 warn). AC1 tightened at Lucas's request: urgent speech keeps its first sentence alone, first audio +0.57-0.81 s (was +1.0-1.8 s); plugin-name issue filed (#48); fresh review of the chunking change found a stored replay misaligned, fixed; 187 tests.
> - **2026-11-28**: [S5_ARCH_SEC_COMP_REVIEW] Fresh review PASS (1 medium, 3 low, 4 info); all mitigated at Lucas's request: the wrapper exits 0 for `hook` (exit 2 could deny), the description is said as Claude's claim, tool names capped at 64 characters, an approved prompt is hushed on PostToolUse (live: hush 0.1 s after approval), log exposure documented; story kept not security-sensitive; 180 tests.
> - **2026-11-28**: [S4_CODE_REVIEW] Ponytail review: 3 nice-to-have findings fixed (bc4d4bc); live check: prompts in one turn come one at a time, and the dialog does not wait for the hook (a decision within the timeout still counts), so the docs were corrected; 175 tests.
> - **2026-11-28**: [S4_CODE_REVIEW] Fresh review PASS (1 medium, 4 low, 5 info); all mitigated at Lucas's request: MCP names spoken as words, description capped at 80 characters, wrapper stderr, hook timeout 2 s; 175 tests.
> - **2026-11-28**: [S3_EXECUTE] PermissionRequest hook, `permission_text`, hook errors to stderr; 9 tests; live run: playback 1.1-1.4 s after the dialog (server up), auto mode raises no PermissionRequest.
> - **2026-11-28**: [S2_PLAN] Plan written (one hook entry, one helper, one branch; 9 alternatives rejected, 9 risks guarded). AC1 reworded: playback starts within about 1 s, lead-in kept (Lucas).
> - **2026-11-28**: [S1_KICKOFF] Notification measured at 6 s and generic; switched to an observe-only PermissionRequest hook (Lucas). ACs rewritten (AC3-AC5 added); other notification types split to US-047; points stay 2.
> - **2026-11-28**: [S0_SELECT] Story selected, branch created, pipeline initiated (standard profile).
> - **2026-11-16**: Backlog review: Kept, first story of the next release. Priority High.
> - **2026-11-14**: Story file created from GitHub issue #6 (filed 2026-11-07); status Draft.

# US-006: Speak permission prompts and alert the avatar

> GitHub issue [#6](https://github.com/lucaschallamel/claude-speak/issues/6) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

When Claude waits for permission, say so aloud, e.g. "Claude wants to run a command. Claude describes it as: Create empty file. Approve?". The avatar also shows an attention state.

Permission prompts are where hands-free use stalls. Nothing tells you today.

## Acceptance Criteria

- [x] **AC1**: Playback of a permission prompt starts within about 1 s of the dialog appearing (server up). After a quiet spell the first word follows `CLAUDE_SPEAK_LEAD_IN` of silence (default 2 s, lower it for wired speakers), so a sleeping Bluetooth device does not lose the start. The line names the tool and, for Bash, the command's own description, then asks to approve: "Claude wants to run a command. Claude describes it as: Create empty probe-marker.txt. Approve?", or "Claude wants to use Edit. Approve?" for other tools. The raw command is never read aloud. Met: first audio +0.57-0.81 s on a warm server (AC1 latency section); wording and no-command tests in `PermissionPromptTest`.
- [x] **AC2**: Nothing is spoken when the session is headless (`CLAUDE_CODE_ENTRYPOINT=sdk*` without `CLAUDE_SPEAK_HEADLESS=1`), or when auto-speak is off. Met: `test_headless_and_auto_speak_off_are_silent`.
- [x] **AC3**: The hook only observes. It prints nothing on stdout and exits 0, so Claude Code always shows its own dialog and never takes an approval or denial from claude-speak. Met: separate-process tests (`run_main`, the wrapper with a failing interpreter and without python3): empty stdout, exit 0.
- [x] **AC4**: An `AskUserQuestion` call is spoken once, by the existing `PreToolUse` path, not again by the permission path. Met: `test_question_is_left_to_pretooluse`.
- [x] **AC5**: The spoken prompt carries the `[fear handup]` cue in the `/speak` body (US-034 contract), so the player gets mood `fear` and gesture `handup` on chunk 1. No summary call is made. Met: `test_worker_sends_cue_in_body_without_summary`; live: mood and gesture on chunk 1.

## Technical Requirements

- Add a `PermissionRequest` hook (matcher `*`) in `hooks/hooks.json`, routed to `claude-speak hook`, with a 2 s timeout. Claude Code shows the dialog at once and runs the hook alongside it. A decision the hook printed within its timeout would still settle the request, and one after the timeout is ignored (measured at S4). So the short timeout narrows the window in which a stray decision could count. The hook itself returns in about 50 ms (`spawn_worker`, detached).
- In `cmd_hook`, on `PermissionRequest`: skip `AskUserQuestion`. Otherwise build the line from `tool_name` and, when present, `tool_input.description`, prefix `[fear handup]` and call `spawn_worker(..., force_full=True, priority="urgent")`. `force_full` guarantees no summary call whatever the length.
- Write nothing to stdout on this path (AC3); a test asserts it.
- Unchanged: a new prompt hushes the session (`UserPromptSubmit`), and the reply spoken at `Stop` replaces the prompt in the session's queue.

## Check first (done at S1, 2026-11-28)

Measured with a throwaway logging hook on a real interactive session (Claude Code 2.1.332, driven in tmux; installed claude-speak silenced with `CLAUDE_SPEAK_NESTED=1`):

| Event | Time relative to the dialog | Payload |
| --- | --- | --- |
| `PreToolUse` | -0.06 to -0.20 s | `tool_name`, `tool_input` |
| `PermissionRequest` | -0.012 s | `tool_name`, `tool_input`, `permission_mode` |
| `Notification` (`permission_prompt`) | +6.0 s | `message` "Claude needs your permission", no tool name |

- `Notification` is not fired when the prompt is answered within the 6 s.
- `AskUserQuestion` raises `PermissionRequest` and, 6 s later, `Notification` (`permission_prompt`).

`Notification` misses AC1 and cannot tell an `AskUserQuestion` from a tool permission, so it would speak questions twice.

### AC1 latency (S7, 2026-11-29)

Measured by piping a `PermissionRequest` event into `bin/claude-speak hook` against a warm dev server (scratch `CLAUDE_SPEAK_DATA`, real Kokoro, a logging `CLAUDE_SPEAK_PLAYER`), 3 runs per description, times from the hook call (the dialog shows 12 ms after the event):

| Build | Hook returns | Device woken | First speech chunk |
| --- | --- | --- | --- |
| Line packed as one chunk (before S7) | 0.07-0.10 s | +0.12-0.19 s | +1.00-1.84 s (median about 1.2 s) |
| First sentence alone for urgent speech (S7) | about 0.07 s | +0.14-0.23 s | +0.57-0.81 s (median about 0.67 s) |

Synthesis was the cost: "Claude wants to run a command." takes about 0.35 s, the whole 74-character line about 0.9 s. Live runs in Claude Code before S7: 1.13-1.36 s.

## Decisions (S1, 2026-11-28, Lucas)

- Speak permission prompts from an observe-only `PermissionRequest` hook. This reopens the 2026-11-07 decision only for observing: the hook never returns a decision, and voice approval stays out of scope.
- `elicitation_dialog` and `agent_needs_input` move to a follow-up story, US-047 (#47), to be measured there.
- Wording: tool name plus Bash's `description` field; never the raw command.
- Clearing the avatar's attention state is deferred to the avatar's sticky-outline story, which needs the clear signal. claude-speak only sends the cue with the spoken prompt.
- No `idle_prompt` setting (backlog review). Story points stay at 2.
- S2: the server's lead-in stays as it is. AC1 measures the start of playback; the first word follows the lead-in after a quiet spell (Lucas).
- S7: urgent speech (questions, permission prompts) keeps its first sentence in a chunk of its own, so it starts about 0.5 s sooner; replies and status lines keep today's packing (Lucas). The Bash line became "Claude wants to run a command. Claude describes it as: ... Approve?" so the first sentence is short.

## Settled decisions (from the issue thread)

**2026-11-07**:

Decisions (2026-11-07):
- Speak `permission_prompt`, `elicitation_dialog` and `agent_needs_input` through the `Notification` hook, which can't block or approve anything.
- `idle_prompt` is a setting, off by default.
- No voice approval. `PermissionRequest` exists and can allow or deny, but it stays out of scope for security.

## Backlog review (2026-11-16)

- Deliver voice-only first, reusing the existing `[fear handup]` cue through `/cue`. The avatar's sticky attention outline follows as its own avatar story and does not block this one.
- The attention state must also clear on UserPromptSubmit and Stop: a denied prompt fires no PostToolUse, so "clear on the next tool event" alone leaves it stuck.
- Drop the `idle_prompt` setting: nobody will toggle it.
- Check first: the installed Claude Code (2.1.325) carries `notification_type` and `permission_prompt` in its binary, but the payload and the latency are not measured. If Notification arrives too late for AC1, an observe-only `PermissionRequest` hook is the faster fallback, which reopens the decision that put PermissionRequest out of scope; ask before building it.
- Decided 2026-11-16 (Lucas): at S1, wire a throwaway Notification hook and measure its delay on a real permission prompt. Reopen an observe-only `PermissionRequest` hook (which never returns a decision) only if Notification is too slow for AC1.
- Speak through `spawn_worker(..., priority="urgent")` (priority lanes now exist).
