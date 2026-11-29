---
entry_date: 2026-11-29
author: 'Lucas Challamel'
focus_area: 'US-006: speak permission prompts from an observe-only PermissionRequest hook'
status: completed
session_duration: 'two sessions, 2026-11-28 and 2026-11-29'
tags: [us-006, permission-prompt, hooks, permission-request, observe-only, latency, chunking, cu-pipe, fresh-review, mutation-testing]
version: '1.0.0'
last_updated: '2026-11-29'
maintained_by: 'Lucas Challamel'
---

**Session summary**: US-006 makes Claude Code's permission prompts audible: an observe-only
`PermissionRequest` hook says which tool is waiting (and for Bash, Claude's own description of the
command), with the `[fear handup]` cue, and the urgent lane now starts that line about 0.5 s sooner.

## Why (High-Level Context)

Hands-free use stalled at every permission dialog: nothing was said until the reply at the end of
the turn, which never came while the dialog waited. Story:
[US-006](../../../roadmap/backlog/US-006-speak-permission-prompts-and-alert-the.md), issue #6,
milestone 3 Smarter speech. The story assumed a `Notification` hook and an AC of "within about 1 s
of the notification".

**Session objectives**:

- Speak a permission prompt within about 1 s of the dialog, never the raw command (AC1).
- Silent when headless or with auto-speak off (AC2); never approve or deny anything (AC3).
- Speak an `AskUserQuestion` once (AC4); send the cue in the `/speak` body, no summary (AC5).

## How (The Journey)

### S1: measure before building

A throwaway logging hook on a real session (Claude Code 2.1.332, driven in tmux, a poller reading
the pane every 50 ms) settled the design. `Notification` (`permission_prompt`) arrives 6.0 s after
the dialog with a generic message, is not fired at all if the prompt is answered sooner, and cannot
tell an `AskUserQuestion` from a tool. `PermissionRequest` arrives 12 ms before the dialog and names
the tool. Lucas reopened the earlier decision for observing only: the hook never returns a
decision. The other notification types moved to US-047 (#47).

### S3: one entry, one helper, one branch

`hooks/hooks.json` gained a `PermissionRequest` entry; `permission_text()` builds the line from the
tool name and Bash's `description` (never `command`, which can hold secrets); a `cmd_hook` branch
spawns the urgent worker with `force_full=True`. The urgent lane (US-005) and the cue in the body
(US-034) needed no change. Live: playback 1.1-1.4 s after the dialog with the server up; auto mode
raises no `PermissionRequest` for calls it approves itself.

### What the reviews and live checks changed

- **S4 fresh review**: MCP names (`mcp__github__create_issue`) were read as one run-together word
  because `speakable()` strips `__` as bold; now "github: create issue". The description is folded
  to one line and capped at 80 characters at a word. The wrapper's no-runtime message moved to
  stderr. Hook timeout 2 s.
- **A wrong belief corrected by a live check**: the S4 reasoning assumed the dialog waits for the
  hook. It does not: the dialog shows at once and the hook runs alongside; a deny printed 1.5 s in
  still closed it, one after the timeout was ignored. Story, CLAUDE.md and a test name were
  corrected.
- **S5 fresh review**: `bin/claude-speak` used `exec`, so `python3`'s own exit 2 (missing script)
  became the hook's, and exit 2 is documented as a denial. A live test showed 2.1.332 did not deny
  on exit 2, but the wrapper now runs the interpreter without `exec` for `hook` and always exits 0.
  The description is said as Claude's claim. Tool names are capped at 64 characters. An approved
  prompt is hushed on `PostToolUse` through a `perm-<session>` marker holding a hash of the call
  (live: the hash matches across both events for Bash and Write; hush 0.1 s after approval).
- **S6**: ruff caught an assigned lambda in a new test. `claude plugin validate` fails on the
  reserved name `claude-speak`, also on `main`: filed as #48 (US-048).
- **S7 fresh DoD review**: AC1 had no file evidence and the live figures were over 1 s. Timing the
  path showed synthesis was the cost: the 74-character line was one chunk (about 0.9 s to make),
  "Claude wants to run a command." alone about 0.35 s. Lucas chose to split only urgent speech:
  `Job.first_alone` keeps the first sentence in its own chunk, every split goes through
  `Job.chunks()`, and the Bash line became "Claude wants to run a command. Claude describes it as:
  ... Approve?". First audio +0.57-0.81 s (was +1.0-1.8 s). A fresh review of that delta found a
  stored urgent clip replayed with the old split (misaligned chunk texts for the player); `Clip`
  now records the flag, and `_resumed` copies it.

### Principle codes

- **[SFT]**: the hook is neutral under any Claude Code semantics: empty stdout, exit 0 forced by
  the wrapper, a hash in the marker file, never the command.
- **[SF]**: one hook entry, one helper, one branch; the lanes and the cue path were reused.
- **[IV]**: odd payloads (no tool name, `tool_input` not a dict, long names) still give a line.
- **[TST]**: separate-process tests for stdout and exit code; every fix checked by a mutation that
  fails a test.
- **[KBT]**: two beliefs (the dialog waits; exit 2 denies) were tested live before being written
  down, and one was corrected.

## Final State & Next Steps

- **Tests**: 187 pass, also with numpy and kokoro_onnx blocked as the bare CI jobs run. Ruff clean.
- **Diff**: about 100 lines in `claude_speak.py`, 30 in `server.py`, 16 in `bin/claude-speak`, one
  hook entry, about 30 new tests; README, CLAUDE.md and `docs/avatar-interface.md` updated.
- **Accepted gaps**: the avatar shows no `fear`/`handup` until agent-avatar #16; clearing the
  attention state is deferred to the avatar's sticky-outline story.
- **Release**: a running 0.4.0 server keeps packing urgent speech until the 0.5.0 bump retires it;
  the hook works with either.
- **Next**: S9 close docs, S10 PR, then the close PR. Upstream: the hook and wrapper change are
  generic; the cue is fork-only; the urgent split touches `server.py`.
- **Open outside the story**: #48 (reserved plugin name), #47 (other notification types).

## Reflection

- **What went well**:
  - Measuring at S1 replaced the planned hook before any code existed.
  - Live tmux checks turned two plausible claims into facts, one of them the opposite of what was
    written.
  - Asking the fresh reviewer to look again at the S7 delta found a real misalignment the 185
    tests missed.
- **What could improve**: the S4 evidence recorded "the dialog waits for the hook" as the reason for
  a fix before it was checked. Measure a platform behaviour before it becomes a reason.
- **Learned**: a value that decides how text is split must travel with every copy of the job
  (resume, replay, stored clip), or chunk indexes silently stop lining up.
