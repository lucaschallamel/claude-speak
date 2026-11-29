# Active context

**Last Updated**: 2026-11-29

**Purpose**: the current focus. Rolling: keep the last one or two sessions, move older ones to
[archive/](archive/activeContext-archive.md).

## Currently working on

US-006 speak permission prompts, through `/cu:pipe` (standard profile), Orca worktree
`US-006-speak-permission-prompts-and-alert-the`: S8 capture done; next S9 close docs and S10 PR.

## Current phase

Milestone 2 Quiet shipped as v0.4.0 (2026-11-15). Milestone 3 Smarter speech (release 0.5.0) is
under way: US-030 and US-031 merged (2026-11-20). US-034, the first story of milestone 4
Characters, was taken next (2026-11-28); order in `docs/ROADMAP.md`.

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

## Next steps

- [ ] 0.5.0 release (end of milestone 3): bump `plugin.json`, keep `pkill` once in the update
      block for the 0.4.x server, then `claude-speak status` across a real 0.5.0 to 0.5.x update.
- [x] US-034: merged as PR #45 (d26b54a), CI 4/4 green; closed. The 0.5.0 release notes repeat
      the custom-player change (no `CLAUDE_SPEAK_*` in the player env).
- [ ] agent-avatar #16: avatar-play forwards mood and gesture from the player env; until then
      spoken replies show no mood on the avatar.
- [/] US-006: S0-S8 done on its branch; S9, S10 PR and merge approval next. The 0.5.0 bump
      retires a running 0.4.0 server, which until then packs urgent speech as before.
- [?] #48 (reserved plugin name) was filed at US-006 S7, but 2026-11-20 had already decided to
      keep the name for good: Lucas to say whether to close #48 or keep it as a tracker.
- [ ] US-047 (#47): other notification types (MCP elicitation, agent needs input).
- [ ] Laptops: Lucas runs the 0.4.0 update block on each when he is on it.
- [ ] From now on: `in progress` label at S0 (removed by the close PR); re-estimate points at S1.
