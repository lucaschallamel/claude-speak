# US-006 S2 Plan: Speak permission prompts and alert the avatar

**Date**: 2026-11-28 | **Profile**: standard | **Story**:
[US-006](../../backlog/US-006-speak-permission-prompts-and-alert-the.md) | **Input**:
[S1 kickoff](US-006-s1-kickoff.md)

**Purpose**: how US-006 will be built, the options rejected and what could go wrong.
**Audience**: Lucas, the S4 to S7 reviewers.

## Approach

One hook entry, one helper, one dispatch branch. Everything else already exists: the urgent
lane (US-005), the cue in the `/speak` body (US-034), and the headless and auto-speak guards in
`cmd_hook`.

### 1. `hooks/hooks.json`

Add `PermissionRequest`, matcher `*`, command `"${CLAUDE_PLUGIN_ROOT}"/bin/claude-speak hook`,
`timeout: 5`. The dialog waits for this hook, so the timeout caps how long a stall can delay it.

### 2. `scripts/claude_speak.py`

- `PERMISSION_CUE = "[fear handup]"`, a named constant beside the cue vocabulary **[CMV]**.
- `permission_text(tool_name, tool_input) -> str`:
  - `Bash` with a non-empty string `description`: `"Claude wants to run a command: <description>. Approve?"`. One trailing full stop in the description is dropped, so the line never reads "..". 
  - `Bash` without a description: `"Claude wants to run a command. Approve?"`.
  - Any other tool: `"Claude wants to use <tool_name>. Approve?"`.
  - Missing or non-string `tool_name`: `"Claude needs your permission. Approve?"`.
  - `tool_input` that is not a dict is treated as empty **[IV]**.
  - MCP tool names (`mcp__server__tool`) are spoken as they are. `speakable()` already turns
    identifiers into words where it can; making them sound nicer is US-007's job.
- In `cmd_hook`, after the `auto_speak` check and beside the `PreToolUse` branch:

  ```python
  if event.get("hook_event_name") == "PermissionRequest":
      # Observe only: print nothing, so Claude Code always shows its own dialog.
      if event.get("tool_name") != "AskUserQuestion":  # PreToolUse already speaks it
          text = permission_text(event.get("tool_name"), event.get("tool_input"))
          spawn_worker(data, f"{PERMISSION_CUE} {text}", settings, force_full=True,
                       session=session_id, label=label, priority="urgent")
      return
  ```

  The headless guard, the recursion guard and `auto_speak` already run before this point (AC2).
  `force_full=True` skips the summary whatever the length (AC5). The worker strips the cue and
  sends it in the `/speak` body (AC5).

### 3. Tests (`tests/test_client.py`, reusing `PromptHushTest.run_hook`)

- [ ] `permission_text`: Bash with a description, Bash without one, a description ending in a
      full stop, another tool, a missing tool name, `tool_input` not a dict.
- [ ] Hook: spawns once, `priority="urgent"`, `force_full=True`, text starting with
      `[fear handup] Claude wants to run a command: ...`.
- [ ] Hook: `AskUserQuestion` spawns nothing (AC4).
- [ ] Hook: headless (`CLAUDE_CODE_ENTRYPOINT=sdk-cli`) spawns nothing; auto-speak off spawns
      nothing (AC2).
- [ ] Hook: stdout is empty and the call returns normally, so the exit code is 0 (AC3). A
      second test runs `bin/claude-speak hook` as a real subprocess with a PermissionRequest
      event, under a temporary `CLAUDE_SPEAK_DATA` and `CLAUDE_SPEAK_NESTED` unset. It asserts
      exit 0 and empty stdout, with `auto_speak` off in `overrides.json` so nothing is spawned.
- [ ] Worker: a job with `[fear handup] ...` and `force_full` reaches `send_to_server` with mood
      `fear`, gesture `handup`, the text without the cue, and no `summarize` call (AC5).

### 4. Live check (AC1 and the open question R3)

Rerun the S1 tmux probe, this time with the working copy as the plugin (`--plugin-dir .`) and a
dev `CLAUDE_SPEAK_DATA`:

- [ ] Server up: time from the dialog being drawn to the first player run, through a
      `CLAUDE_SPEAK_PLAYER` script that logs a timestamp and `CLAUDE_SPEAK_LEAD_IN_MS`. Target:
      about 1 s or less (AC1). Recorded with the lead-in, so the first-word time is known too.
- [ ] Cold server: the same, recorded separately (model load).
- [ ] `--permission-mode auto`: does `PermissionRequest` fire for a call the classifier then
      approves? If it does, ask Lucas before adding a skip.

### 5. Docs

- [ ] README "Fork additions": a "Permission prompts are spoken" bullet, beside the questions
      bullet, saying the first word follows `CLAUDE_SPEAK_LEAD_IN` after a quiet spell.
- [ ] CLAUDE.md hook flow: the `PermissionRequest` line, and why it is observe-only.
- [ ] `docs/avatar-interface.md`: list `[fear handup]` with the permission prompt, if the doc
      names where cues come from.

## Alternatives considered

| Alternative | Why rejected |
| --- | --- |
| `Notification` hook (the original plan) | Measured at 6.0 s and with a generic message; it cannot tell an `AskUserQuestion` from a tool, so questions would be spoken twice. Rejected by Lucas at S1 |
| Both hooks, de-duplicated with a marker file | Adds state and a race for no gain: `PermissionRequest` always comes first and names the tool |
| Speak from `PreToolUse` (matcher `*`) and guess whether a prompt follows | `PreToolUse` fires for every tool, prompted or not; it cannot know the permission outcome. It would speak for allowed tools |
| Send the cue to `/cue` before the speech | US-034 moved spoken cues into the `/speak` body; `/cue` is for a cue with no speech |
| Read `permission_suggestions` or the rule text for a richer line | Not in every payload (absent in the S1 probe); adds parsing for no AC |
| Speak the raw command | Rejected by Lucas: long, hard to pronounce, and it may speak secrets in the room |
| A shorter lead-in for urgent speech | Rejected by Lucas at S2: on a sleeping Bluetooth device the start ("Claude wants") would be cut off, and it changes server.py for questions too |
| A setting to turn spoken permission prompts off | Not asked for. Auto-speak off already silences it; add one if daily use asks for it |
| Pass the line through `prepare()` with `force_full=False` | Lines are short today, but a long description could reach `SUMMARY_THRESHOLD` and trigger a summary call; `force_full` makes AC5 hold by construction |

## What could go wrong

| # | Risk | Guard |
| --- | --- | --- |
| 1 | Something on the hook path prints JSON to stdout or exits 2, which Claude Code reads as a decision | The branch has no `print`; the in-process and real-subprocess tests assert empty stdout and exit 0. `bin/claude-speak`'s only stdout line (no python3, no uv) is plain text with exit 0 |
| 2 | The hook stalls (slow disk, `save_options` or `load_settings`) and delays the dialog | The same work runs on every `PostToolUse` today without complaint; `timeout: 5` caps it; the live check times it |
| 3 | Auto mode fires `PermissionRequest` for calls it approves itself, so speech for a dialog that never shows | Measured in the live check; a skip on `permission_mode` only with Lucas's agreement |
| 4 | A denied or answered prompt leaves the line playing | The next `UserPromptSubmit` hushes the session; the `Stop` reply replaces it in the session queue (one job per session) |
| 5 | Two sessions prompt at once | Lanes: both urgent, played in hook order (`at`), as for questions today |
| 6 | Avatar shows nothing for the cue | Known until agent-avatar #16 (US-034 gap); voice is complete without it |
| 7 | An odd payload (`tool_input` a list, no `tool_name`) raises and the hook exits 1 | `permission_text` checks types; a non-zero exit other than 2 is non-blocking in Claude Code anyway |
| 8 | Upstream merge friction | One hook entry and one branch, both self-contained |
| 9 | After a quiet spell the first word waits for `CLAUDE_SPEAK_LEAD_IN` (2 s): a reply hides it behind the summary call, a permission prompt has none | Lucas (S2): keep the lead-in so Bluetooth keeps the start; AC1 measures playback start; README notes the setting for wired speakers |

## Deviation from S1

AC1 reworded at S2 (lead-in decision, risk 9). The open question R3 (auto mode) is resolved by the live check in step 4.
