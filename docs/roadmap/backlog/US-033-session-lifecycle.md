---
story_id: 'US-033'
story_type: 'user_story'
title: 'Session cleanup: SessionEnd, pruning, log rotation'
epic: '4 Session control'
priority: 'High'
story_points: 2
status: 'Ready'
assignee: ''
author: 'Claude Code'
created: '2026-11-16'
last_modified: '2026-11-29'
github_issue: 33
---

> [!note]- Progress updates
>
> - **2026-11-29**: Groomed: split; the state registry moved to US-037, its first consumer. This story is cleanup only: SessionEnd, 7-day pruning, log rotation. Renamed "Session cleanup: SessionEnd, pruning, log rotation"; 3 points to 2; status Ready. The file name keeps the old slug so links stay valid.
> - **2026-11-16**: Story file created from GitHub issue #33, filed by the backlog review of 2026-11-16; status Draft.

# US-033: Session cleanup: SessionEnd, pruning, log rotation

> GitHub issue [#33](https://github.com/lucaschallamel/claude-speak/issues/33) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

As Lucas, I want claude-speak's data dir and logs to stay small on their own, so that months of sessions don't leave thousands of files and an ever-growing log behind.

Every hook event leaves per-session files that are never removed. On 2026-11-29 the installed data dir held 80 `hush-`, 71 `interject-` and 107 `sessions/` files, and `server.log` was 1.2 MB.

## Acceptance Criteria

- [ ] **AC1**: When a session ends (`SessionEnd`), its `hush-`, `interject-`, `skip-`, `perm-` and `mute-` markers and its `sessions/<id>` record are removed. Its speech still playing or being prepared is not stopped, and the hook never starts the server.
- [ ] **AC2**: At `SessionStart`, those per-session files of any session are removed when their mtime is older than 7 days. A live session's files stay, because its record is rewritten on every hook.
- [ ] **AC3**: Just before the client starts the server, `server.log` is renamed to `server.log.1` (replacing an older one) when it is over 1 MB. `claude-speak.log` is rotated the same way.
- [ ] **AC4**: Cleanup runs whether auto-speak is on or off, and never fails a hook: a file that vanishes or can't be removed is skipped.
- [ ] **AC5**: Unit tests cover the SessionEnd removal, the age pruning (old removed, fresh kept, other files untouched) and both rotations.

## Technical Requirements

- Register `SessionEnd` in `hooks/hooks.json`, routed to `claude-speak hook` like the other events. `cmd_hook` handles it before the `auto_speak` check, next to `SessionStart`.
- One list of per-session prefixes (`hush-`, `interject-`, `skip-`, `perm-`, `mute-`) used by both the SessionEnd removal and the pruning, so a new marker is added in one place. `_safe_id` guards the session id.
- Pruning globs the data dir for those prefixes plus `sessions/*`. No pid checks. `summaries/` already prunes itself after 7 days.
- Shared files are never pruned: `options.json`, `overrides.json`, `server.lock`, `retire-overran`, `silence.wav`, `models/`.
- Rotation sits in `ensure_server()` before it opens `server.log`. The server holds the file open, so rotating anywhere else would leave its output in the old file.
- Non-speaking hook paths stay fast: no extra work on `PostToolUse`.
- US-032's mute, "until unmuted or the session ends", also ends after 7 days idle.

## Out of scope

- The session state registry (working, waiting or idle, since when, label, terminal pid): moved to US-037, its first consumer.
- More than one rotated log file, or time-based rotation.

Effort: S. Could go upstream: yes. Profile: standard (runtime code).

## Grooming decisions (2026-11-29)

- Split: cleanup only here; the state registry moves to US-037.
- Prune per-session files older than 7 days, mute markers included; no pid checks.
- SessionEnd lets the session's last speech finish.
- Rotate `server.log` and `claude-speak.log` at server start, over 1 MB, keeping one old copy.
