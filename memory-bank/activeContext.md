# Active context

**Last Updated**: 2026-11-28

**Purpose**: the current focus. Rolling: keep the last one or two sessions, move older ones to
[archive/](archive/activeContext-archive.md).

## Currently working on

US-006 speak permission prompts, through `/cu:pipe` (standard profile), Orca worktree
`US-006-speak-permission-prompts-and-alert-the`: S3 done (observe-only `PermissionRequest`
hook). US-034 merged as PR #45 (d26b54a) and closed earlier the same day.

## Current phase

Milestone 2 Quiet shipped as v0.4.0 (2026-11-15). Milestone 3 Smarter speech (release 0.5.0) is
under way: US-030 and US-031 merged (2026-11-20). US-034, the first story of milestone 4
Characters, was taken next (2026-11-28); order in `docs/ROADMAP.md`.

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

## Next steps

- [ ] 0.5.0 release (end of milestone 3): bump `plugin.json`, keep `pkill` once in the update
      block for the 0.4.x server, then `claude-speak status` across a real 0.5.0 to 0.5.x update.
- [x] US-034: merged as PR #45 (d26b54a), CI 4/4 green; closed. The 0.5.0 release notes repeat
      the custom-player change (no `CLAUDE_SPEAK_*` in the player env).
- [ ] agent-avatar #16: avatar-play forwards mood and gesture from the player env; until then
      spoken replies show no mood on the avatar.
- [ ] Then US-006 (measure the Notification delay at S1).
- [ ] Laptops: Lucas runs the 0.4.0 update block on each when he is on it.
- [ ] From now on: `in progress` label at S0 (removed by the close PR); re-estimate points at S1.
