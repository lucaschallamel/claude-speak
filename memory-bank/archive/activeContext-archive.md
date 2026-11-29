# Active context archive

**Purpose**: session blocks rolled out of [activeContext.md](../activeContext.md), newest first,
moved verbatim. Not part of the session-start read; consult on demand.

---

## Session 2026-11-28/29: US-006 , spoken permission prompts

- **Focus**: sixth story through `/cu:pipe` (standard profile), S0-S8 in the Orca worktree
  `US-006-speak-permission-prompts-and-alert-the`. Fresh reviews at S4, S5, S7 (plus a delta
  review of the S7 code change) and one ponytail review; every finding mitigated at Lucas's
  request.
- **Delivered**: an observe-only `PermissionRequest` hook speaks "Claude wants to run a command.
  Claude describes it as: ... Approve?" (Bash's `description`, never the command; other tools by
  name, MCP names as words) with `[fear handup]`, urgent, no summary. Empty stdout and exit 0 on
  every path (`bin/claude-speak` no longer `exec`s for `hook`). An approved prompt is hushed on
  `PostToolUse` (`perm-<session>` marker, a hash of the call). Urgent speech keeps its first
  sentence in its own chunk (`Job.first_alone`): first audio +0.57-0.81 s, was +1.0-1.8 s. 187
  tests.
- **Key decisions**: `PermissionRequest` over `Notification` (6 s late, generic); other
  notification types split to US-047 (#47); lead-in kept, AC1 measures playback start; story
  stays not security-sensitive (S5, no full audit); split only urgent speech (S7); plugin-name
  issue filed as #48 (S7, see Next steps).
- **Learnings**: measured on 2.1.332: the dialog does not wait for the hook (a decision within
  the timeout still counts), exit 2 did not deny, auto mode raises no `PermissionRequest` for
  calls it approves, parallel prompts come one at a time. A value that decides how a job's text
  is split must travel with every copy of the job (resume, replay, stored clip). Measure a
  platform behaviour before writing it down as a reason.
- **Journal**: [2026-11-29-us-006-spoken-permission-prompts](../docs/dev-journal/2026/11/2026-11-29-us-006-spoken-permission-prompts.md)

## Session 2026-11-28: US-034 , avatar integration contract

- **Focus**: fifth story through `/cu:pipe` (standard profile), S0-S8 in the Orca worktree
  `US-034-avatar-integration-contract`; first story of milestone 4, taken before the rest of
  milestone 3. Three fresh reviews (S4, S5, S7) and one ponytail review; every finding mitigated
  at Lucas's request.
- **Delivered**: each player run gets its own environment (`player_env`): the server's without
  its `CLAUDE_SPEAK_*` variables, plus `PLAYER_FIELDS` (kind, utterance id, chunk i/n, session,
  persona, chunk text, lead-in ms; mood and gesture on chunk 1 only). Resume keeps the id, replay
  gets a new one. Spoken replies send the cue in the `/speak` body; `/cue` only for a cue with no
  text. `docs/avatar-interface.md` is the contract. No request field or player failure stops
  playback any more (S5). 162 tests.
- **Key decisions**: switch `/cue` now, avatar gap accepted until agent-avatar #16; persona
  reserved, empty until US-016; cue on chunk 1 only; no contract version field yet; plugin-name
  validator failure left out of scope (Lucas, S1 and S6).
- **Learnings**: JSON can carry a lone surrogate that `Popen(env=...)` refuses; any request value
  going into an OS interface needs an explicit UTF-8 step, not only a NUL strip. A real subprocess
  as the fake player proves what the player sees. When a review fix changes behaviour, grep the
  contract doc in the same commit (S7 caught a stale sentence).
- **Journal**: [2026-11-28-us-034-avatar-integration-contract](../docs/dev-journal/2026/11/2026-11-28-us-034-avatar-integration-contract.md)

## Session 2026-11-20: US-031 , settings drift test

- **Focus**: fourth story through `/cu:pipe` (lightweight profile), S0-S8 in the Orca worktree
  `US-031-settings-drift-test`, branch `lucaschallamel/US-031-settings-drift-test`. Three fresh
  reviews (S4, S5, S7) and one ponytail review; every finding mitigated at Lucas's request.
- **Delivered**: `SettingsDriftTest` in `tests/test_client.py`, five tests: keys equal between
  `DEFAULTS` and `userConfig`; default values equal (a bool stays a bool); `OVERRIDABLE` a subset
  of `DEFAULTS`; each `OVERRIDABLE` flag in the real `config` parser (read through `config --help`)
  and on a `claude-speak config` line of the skill; every skill flag known to the parser. No
  runtime change. `CLAUDE.md` names the test and its limits. 147 tests.
- **Key decisions**: map key to flag in the test (`auto_speak` -> `--auto`), no skill edit;
  compare default values; S5 records "no trust boundary touched"; the `cmd_config` gap stays a
  note; upstream in the later batch, no version bump (Lucas, S1 and after S3).
- **Learnings**: `config` uses `parse_known_args`, so a flag the parser lacks is dropped with no
  error: drift there is silent data loss. Mutations in a scratch copy make AC evidence cheap and
  repeatable. The push guard refuses a push without a named branch, and also any shell command
  whose text merely mentions the push subcommand; name the branch, and keep such text in files.
- **Journal**: [2026-11-20-us-031-settings-drift-test](../docs/dev-journal/2026/11/2026-11-20-us-031-settings-drift-test.md)

## Session 2026-11-19/20: US-030 , restart a stale server after a plugin update

- **Focus**: third story through the full `/cu:pipe` (standard profile), S0-S10, merged as PR #40 (5eaabfa), in the
  Orca worktree `us-030-stale-server-restart`. Three fresh reviews (S4, S5, S7), one ponytail
  review, and a real-hardware run with scratch plugin copies at five versions.
- **Delivered**: both processes read `version` from `plugin.json`, and `/health` reports
  `version` and `quitting`. The client replaces only an older server: it posts `/quit` under
  `server.lock` and waits up to 120 s (gone = two health misses in a row). A quitting server
  refuses `/speak`, `/replay`, `/warm` and `/synth` with 503, finishes its queue, and exits; after
  `DRAIN_CAP` (100 s) it stops its speech and exits anyway. A 503 is retried once. On exit, the
  socket is removed only if it is still the server's own. `status` shows both versions. 142 tests.
- **Key decisions**: old servers (0.4.x) get no automatic kill; the 0.5.0 update block keeps
  `pkill` once (Lucas, S1). Newer wins. Drain, then refuse. The 120 s wait drops one utterance
  past it. Every review finding was mitigated at Lucas's request ("mitigate all").
- **Learnings**: nest the bounds (server drain cap under client wait); fresh reviewers find race
  windows the author misses; brief read-only reviewers with the exact forbidden git commands; the
  worktree guard refuses git-like text in complex commands, so use Write/Edit or script files.
- **Journal**: [2026-11-20-us-030-stale-server-restart](../docs/dev-journal/2026/11/2026-11-20-us-030-stale-server-restart.md)

## Session 2026-11-14/15: US-005 , priority lanes (urgent speech preempts chatty speech)

- **Focus**: second story through the full `/cu:pipe`, S0-S8 so far; three S3 rounds, seven fresh
  reviews (S4 x3, S5 x2, S7, plus round-1 S4/S5), two hands-on rounds through `avatar-play`.
- **Delivered**: `/speak` `priority` (urgent, normal, low) and `at`; lanes after any replay;
  another session's higher lane cuts a status line at once and a reply at its next chunk, then the
  reply resumes from its first unplayed chunk; stale status lines (5 s from the hook) dropped by
  the worker and the server; a session's status line never replaces its question or reply; one
  chunk rule for all speech (about 80 chars: sentences, long ones at commas and semicolons);
  stop-ahead plus a single prefetch worker for the waiting question's first chunk; huge or bad
  `at` clamped; CI installs numpy on the 3.13 jobs. 112 tests.
- **Key decisions** (Lucas, 23 in the story file): cut status lines, resume replies; staleness
  from the hook at both ends; fix the cold case in the story (AC6); one ~80-char chunk rule after
  hearing a 15 s wait over a reply; prefetch; AC1 bars are medians, met on a quiet machine
  (decision 23), loaded tail a known limit; offer Quiet features upstream later as a batch.
- **Measured** (quiet machine): status line median 0.74 s / worst 0.80 s; reply 0.00 s after the
  chunk (hands-on 2.0 s wait, was 15 s); cold case median 1.16 s / worst 1.39 s.
- **Learnings**: check machine load before measuring Kokoro (load 13-18 gave 0.7-9.6 s for the same
  code); Kokoro synthesis can't be interrupted, so chunk size bounds how long preempting speech
  waits; listening found the 15 s reply wait that the scripted cases missed; my ponytail review
  missed a drain-thread leak a fresh reviewer found; the avatar page needs a click before it plays.
- **Journal**: [2026-11-15-us-005-priority-lanes](../docs/dev-journal/2026/11/2026-11-15-us-005-priority-lanes.md)

## Session 2026-11-14: US-004 , instant replay and global stop/replay hotkeys

- **Focus**: first story through the full `/cu:pipe` (S0-S10); merged as PR #23 (ea64f0a).
- **Delivered**: `claude-speak again`; `POST /replay` that restarts the speech playing now (reusing
  chunks already made) or plays the last stored utterance; the playback loop no longer waits for
  the chunk being synthesised after a cancel (restart 5.3 s -> 0.2 s); double-tap guard, 1 h expiry,
  32-session cap; socket bound `600`; README hotkey wrapper and binds. 78 tests.
- **Key decisions** (Lucas): replay interrupts and keeps the queue; hotkeys via a README wrapper,
  no change to `data_dir()`; mitigate every review finding; release stays per milestone (0.4.0).
- **Learnings**: measure on real hardware (tests were green at 5.3 s); the fork now rewrites
  upstream `Speaker._run` (see systemPatterns "Fork divergences"); COPPER's worktree guard trips on
  any "git" text (even "Github" in a path), so use Edit/Write; the first Orca worktree vanished
  mid-session, recreated as `us-004-instant-replay-2` with no commit lost.
- **Journal**: [2026-11-14-us-004-instant-replay](../docs/dev-journal/2026/11/2026-11-14-us-004-instant-replay.md)

## Session 2026-11-14: COPPER setup

- **Focus**: enable the COPPER harness on this repository.
- **Delivered**: COPPER rules (`.claude/rules/cu/`, user profile filled), pre-push guard, this
  memory bank, `docs/dev-journal/`, `docs/ROADMAP.md`, a Kanban board and one story file per open
  issue in `docs/roadmap/backlog/`.
- **Decisions**: commit COPPER files in the repository; full story files named by GitHub issue
  number (`US-002` = issue #2); the GitHub issue stays the tracker, the story file holds the spec.

## Session 2026-11-13: #2 and #3

- **Delivered**: the server polls the dictation state file every 100 ms and stops speech when it
  leaves `idle` (`CLAUDE_SPEAK_DICTATION_STATE`, voxtype default). `UserPromptSubmit` posts `/stop`
  with the session id and touches `hush-<session>`, so a summary still being written is dropped.
- **Learnings**: an empty state-file read is a half-done write, not idle (double stop on macOS CI).
  `gh pr create` in a fork targets upstream: always pass `--repo lucaschallamel/claude-speak`.
