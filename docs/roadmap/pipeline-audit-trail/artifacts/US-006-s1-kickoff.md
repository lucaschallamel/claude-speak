# US-006 S1 Kickoff: Speak permission prompts and alert the avatar

**Date**: 2026-11-28 | **Profile**: standard | **Story**:
[US-006](../../backlog/US-006-speak-permission-prompts-and-alert-the.md) (issue #6)

**Purpose**: S1 review of US-006 (scope, ACs, feasibility, risks) and the input to the S2 plan.
**Audience**: Lucas and the agent running the pipeline.

Issue #6 was re-read on 2026-11-28. It has two comments: the decisions of 2026-11-07 and the
backlog review of 2026-11-16, both already copied into the story file.

## Measurement (the story's "check first")

A throwaway logging hook (`PreToolUse`, `PermissionRequest` and `Notification`, matcher `*`) was
passed with `claude --settings` to a real interactive session. The session ran Claude Code
2.1.332 and Haiku, in a scratch folder, driven in tmux. The installed claude-speak was silenced
with `CLAUDE_SPEAK_NESTED=1`. A poller read the tmux pane every 50 ms and timestamped the first
frame that showed the dialog ("Do you want to proceed?").

| Probe | Event | Time relative to the dialog | Payload |
| --- | --- | --- | --- |
| Bash, prompt left open | `PreToolUse` | -0.200 s | `tool_name`, `tool_input` |
| | `PermissionRequest` | -0.012 s | `tool_name`, `tool_input`, `permission_mode` |
| | `Notification` | +6.002 s | `notification_type: permission_prompt`, `message: "Claude needs your permission"` |
| Bash, approved after 1.5 s | `PreToolUse` | -0.063 s | |
| | `PermissionRequest` | -0.014 s | |
| | `Notification` | not fired | |
| `AskUserQuestion` | `PreToolUse` | dialog at about +0 | |
| | `PermissionRequest` | +0.128 s after `PreToolUse` | `tool_name: AskUserQuestion` |
| | `Notification` | +6.149 s after `PreToolUse` | `permission_prompt`, the same generic message |

Conclusions:

- `Notification` misses AC1 by about 5 s. It gives no tool name, and it cannot tell an
  `AskUserQuestion` from a tool permission, so it would speak every question a second time.
- `PermissionRequest` arrives before the dialog is drawn and names the tool. The dialog waits for
  the hook, so the hook must return fast.

## Findings from the code

- **Hook dispatch.** `cmd_hook` (`scripts/claude_speak.py:670`) checks the recursion guard
  (`CLAUDE_SPEAK_NESTED`) and the headless guard (`CLAUDE_CODE_ENTRYPOINT=sdk*`), then dispatches
  on `hook_event_name`. A new `PermissionRequest` branch sits after `load_settings` and the
  `auto_speak` check, next to the `PreToolUse` branch (`:710`). It inherits AC2 for free.
- **No summary for short text.** `prepare()` (`:437`) summarizes only text over
  `SUMMARY_THRESHOLD` (280). Passing `force_full=True` makes "no summary call" hold whatever the
  length (AC5).
- **The cue already travels with the speech.** `cmd_worker` (`:763`) strips a leading
  `[mood gesture]` and passes it in the `/speak` body (US-034). A line starting `[fear handup]`
  gives the player `fear`/`handup` on chunk 1, with no new code.
- **Urgent lane exists.** `spawn_worker(..., priority="urgent")` (`:648`) is what `PreToolUse`
  already uses for questions.
- **Stdout.** Nothing on the hook path prints to stdout. `bin/claude-speak` prints one plain line
  and exits 0 only when neither python3 nor uv is present. Claude Code ignores non-JSON stdout
  and exit 0 from a `PermissionRequest` hook. Exit code 2 would deny the request, so the hook
  must never exit 2.

## Review

**Scope.** Bounded: one hook entry, one dispatch branch, tests, docs. The backlog review had
already dropped `idle_prompt`. The other `Notification` types are now split to US-047 (#47).
Clearing the avatar's attention is deferred to the avatar's sticky-outline story. Re-estimated:
2 points.

**INVEST.** Independent of other open stories. Small. Testable with the existing stub harness
(hook event in, `spawn_worker` call or no call out, stdout captured).

**Security.** The diff touches `hooks/hooks.json` and `scripts/claude_speak.py`, both on the
trust-boundary list. A `PermissionRequest` hook *can* approve a tool by printing a decision.
This one never does: AC3 makes it print nothing and exit 0, and a test proves it. Proposed
`security_sensitive: false`, with the trust-boundary line at S5 stating that control. Lucas may
raise it to a full `cu:security-audit`.

## Decisions (Lucas, 2026-11-28, via AskUserQuestion; all the recommended options)

1. Speak permission prompts from an observe-only `PermissionRequest` hook. This reopens the
   2026-11-07 decision for observing only: voice approval stays out of scope.
2. `elicitation_dialog` and `agent_needs_input` are left for a follow-up story: filed as #47
   (US-047), milestone 3.
3. Wording: tool name plus Bash's own `description` field, then "Approve?". The raw command is
   never read aloud.
4. Clearing the attention state is deferred to the avatar story. claude-speak sends the cue only
   with the spoken prompt.

## Implementation plan (input to S2)

- [ ] Add `PermissionRequest` (matcher `*`, timeout 5) to `hooks/hooks.json`.
- [ ] Add a `permission_text(tool_name, tool_input)` helper and a `PermissionRequest` branch in
      `cmd_hook`: skip `AskUserQuestion`, `spawn_worker(f"[fear handup] {line}", ...,
      force_full=True, priority="urgent")`.
- [ ] Tests in `tests/test_client.py`: Bash line with a description, other tool, missing input,
      `AskUserQuestion` skipped, headless skipped, auto-speak off, empty stdout and exit 0,
      urgent priority and `force_full`.
- [ ] Measure on a real session (tmux, as above): time from dialog to first audio with a dev
      `CLAUDE_SPEAK_DATA`, and whether auto mode fires `PermissionRequest` for calls it approves
      itself.
- [ ] Docs: README fork additions, CLAUDE.md hook flow, `docs/avatar-interface.md` if the cue
      list names its sources.

## Risk register

| ID | Risk | Probability | Impact | Mitigation |
| --- | --- | --- | --- | --- |
| R1 | The hook prints a decision or exits 2 and approves or denies a tool | Low | High | AC3; the test asserts empty stdout and exit 0; there is no code path that writes JSON |
| R2 | The hook delays the dialog | Low | Medium | Detached `spawn_worker` (about 50 ms); timeout 5 s caps a stall; measured at S3 |
| R3 | Auto mode raises `PermissionRequest` for calls its classifier then approves, so a prompt is spoken that never shows | Medium | Medium | Measure at S3 in `--permission-mode auto`. If it does, skip on `permission_mode` (and ask Lucas) |
| R4 | First audio misses about 1 s on a cold server (model load) | Medium | Low | AC1 is about the dialog-to-speech path with the server up; record the cold-start figure separately at S3 |
| R5 | Mood/gesture not shown on the avatar until agent-avatar #16 | Certain | Low | Known gap from US-034; the voice part is complete without it |
| R6 | Upstream divergence: a new hook event in `hooks.json` | Low | Low | One entry and one branch, both self-contained |

## Challenge Log

**Story**: US-006 | **Profile**: standard | **Entries**: 6

| #   | Aspect               | Challenge | Disposition | Status |
| --- | -------------------- | --------- | ----------- | ------ |
| 1   | Scope stress-test    | The 2026-11-07 decision covered three notification types; does one hook still cover them? | No: `PermissionRequest` covers permission prompts only. The other two types split to US-047 (#47) (Lucas) | resolved |
| 2   | AC testability       | "Within about 1 s of the notification" is measured from the wrong event: the notification itself comes 6 s late | AC1 now measures from the dialog appearing; checked by the tmux probe at S3, and the hook path by unit tests | resolved |
| 3   | Risk surfacing       | A `PermissionRequest` hook can approve tools; the story's security premise ("can't block or approve") no longer holds | AC3 (empty stdout, exit 0) plus a test; S5 states the trust-boundary control; Lucas may raise to a full audit | resolved |
| 4   | Risk surfacing       | `AskUserQuestion` raises `PermissionRequest` too, so it would be spoken twice | AC4: skip `AskUserQuestion` on the permission path; tested | resolved |
| 5   | Dependency freshness | US-005 lanes and US-034 cue-in-body were assumed; are they merged and on this branch? | Both on `main` at f4ca175 (`priority="urgent"` in `spawn_worker`, cue parsed in `cmd_worker`) | resolved |
| 6   | Open question        | Does auto mode fire `PermissionRequest` before its classifier approves? | Not measurable without building; checked at S3 (R3) | open |
