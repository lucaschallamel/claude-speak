---
story_id: 'US-032'
story_type: 'user_story'
title: 'Mute one session, not all'
epic: '4 Session control'
priority: 'High'
story_points: 2
status: 'Ready'
assignee: ''
author: 'Claude Code'
created: '2026-11-16'
last_modified: '2026-11-29'
github_issue: 32
---

> [!note]- Progress updates
>
> - **2026-11-29**: Groomed: toggle semantics, stop on mute, lifetime and exceptions decided; ACs and requirements rewritten; 2 points kept; status Ready.
> - **2026-11-16**: Story file created from GitHub issue #32, filed by the backlog review of 2026-11-16; status Draft.

# US-032: Mute one session, not all

> GitHub issue [#32](https://github.com/lucaschallamel/claude-speak/issues/32) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

As Lucas, I want to silence one chatty long-running session without silencing the others, and still hear it when it needs me.

`/speak-auto off` writes the global `overrides.json`, so today silencing one session silences every session.

## Acceptance Criteria

- [ ] **AC1**: `/speak-mute` toggles mute for the current session only and prints the new state ("claude-speak: this session is muted." or "claude-speak: this session speaks again."). `/speak-mute on` and `/speak-mute off` set it explicitly.
- [ ] **AC2**: Muting stops that session's speech at once: what is playing and any reply still being prepared. Other sessions' speech is untouched.
- [ ] **AC3**: While muted, the session's replies (`Stop`) and status lines (interjections) are not spoken, and other sessions speak as usual.
- [ ] **AC4**: While muted, questions (`AskUserQuestion`), permission prompts, and an explicit `/speak` or `/rephrase` from that session are still spoken.
- [ ] **AC5**: The mute lasts until unmuted. A resumed session with the same id stays muted. (US-033 also removes it at `SessionEnd` and after 7 days idle.)
- [ ] **AC6**: Unit tests cover the toggle, the stop on mute, the gate on `Stop` and interjections, and the urgent and explicit exceptions.

## Technical Requirements

- A `mute-<session>` marker in the data dir (empty file, `_safe_id`), the same pattern as `hush-` and `skip-`. No expiry of its own. US-033 (session cleanup) removes it at `SessionEnd` and after 7 days idle; until then a stale marker is a harmless empty file.
- A `mute` subcommand in `claude_speak.py` takes `--session` and an optional `on`/`off`. Without one it toggles. Muting calls the existing `hush_session`, so the server's `/stop` for that session and the worker's hush check do the stopping. Unmuting removes the marker.
- The gate goes in `cmd_hook`: the `Stop` path, and the `PostToolUse` interjection call. The `PermissionRequest` and `PreToolUse` (AskUserQuestion) paths return before it. `/speak` and `/rephrase` do not go through `cmd_hook`, so they are unaffected.
- A thin `skills/speak-mute/SKILL.md` like `speak-auto`: one `` !`…` `` line passing `--session ${CLAUDE_SESSION_ID} $ARGUMENTS`, `disable-model-invocation: true`, and an `allowed-tools` limited to the CLI. The reply starts with `claude-speak:`, so `is_own_reply` keeps it silent.
- No new setting. `SettingsDriftTest` is unaffected.
- README "Fork additions" lists `/speak-mute`.

## Out of scope

- An expiry for forgotten mutes.
- Global do-not-disturb and focus-aware muting (US-012).
- Showing muted sessions in `claude-speak status`.

Effort: S. Could go upstream: yes. Profile: standard (runtime code).

## Grooming decisions (2026-11-29)

- `/speak-mute` without an argument toggles and says the new state.
- Muting stops the session's current speech at once, through `hush_session`.
- A mute lasts until unmuted or until the session ends (cleanup in US-033, which also prunes it after 7 days idle; decided 2026-11-29 while grooming US-033).
- Urgent speech (questions, permission prompts) and an explicit `/speak` or `/rephrase` still play.
