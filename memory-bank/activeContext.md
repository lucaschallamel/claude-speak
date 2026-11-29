# Active context

**Last Updated**: 2026-11-29

**Purpose**: the current focus. Rolling: keep the last one or two sessions, move older ones to
[archive/](archive/activeContext-archive.md).

## Currently working on

US-009 Skip trivial replies (#9), `/cu:pipe` S8 capture done (S0-S7 complete), Orca worktree
`US-009-verbosity-levels-and-skipping-trivial-replies`. Before it: US-006 merged as PR #49 (0d9ea2d) on 2026-11-29 and closed; next story per
`docs/ROADMAP.md` (milestone 3).

## Current phase

Milestone 2 Quiet shipped as v0.4.0 (2026-11-15). Milestone 3 Smarter speech (release 0.5.0) is
under way: US-030 and US-031 merged (2026-11-20). US-034, the first story of milestone 4
Characters, was taken next (2026-11-28); order in `docs/ROADMAP.md`.

## Session 2026-11-29: US-009 , skip trivial replies

- **Focus**: seventh story through `/cu:pipe` (standard profile), S0-S8 in the Orca worktree
  `US-009-verbosity-levels-and-skipping-trivial-replies`. Fresh reviews at S4, S5 and S7 (S7
  re-verified after its fix) and one ponytail review; every finding mitigated at Lucas's request.
- **Delivered**: the `Stop` hook drops a bare acknowledgement (`is_trivial`: at most 40
  characters, one of nine words after trimming non-letters at both ends) when the turn called no
  tool (`turn_used_tool`). "Yes" and "No", tool turns, questions, permission prompts,
  interjections and `/speak` are always spoken. No setting. 209 tests. Not pushed yet.
- **Key decisions**: S1, Lucas: no prompt in the tail or an unreadable transcript speaks; trim every
  non-letter. S4: a prompt typed mid-turn does not start the turn. S5: 40-character cap before the
  quadratic trim regex; malformed entries speak. S7: look past non-conversation entries before a
  prompt; a prompt at the top of a cut tail speaks.
- **Learnings**: transcript entry order differs from the fixtures: prompts typed mid-turn,
  `queue-operation` and `attachment` entries between a tool step and a prompt, attachments over
  1 MB. Scan local transcripts (`~/.claude/projects/*/*.jsonl`) before trusting turn logic. Cost of
  "in doubt, speak": 24 of 562 chat-only turns speak a bare acknowledgement.
- **Journal**: [2026-11-29-us-009-skip-trivial-replies](../docs/dev-journal/2026/11/2026-11-29-us-009-skip-trivial-replies.md)

## Next steps

- [ ] 0.5.0 release (end of milestone 3): bump `plugin.json`, keep `pkill` once in the update
      block for the 0.4.x server, then `claude-speak status` across a real 0.5.0 to 0.5.x update.
- [x] US-034: merged as PR #45 (d26b54a), CI 4/4 green; closed. The 0.5.0 release notes repeat
      the custom-player change (no `CLAUDE_SPEAK_*` in the player env).
- [ ] agent-avatar #16: avatar-play forwards mood and gesture from the player env; until then
      spoken replies show no mood on the avatar.
- [x] US-006: merged as PR #49 (0d9ea2d), CI 4/4 green; closed. The 0.5.0 bump retires a
      running 0.4.0 server, which until then packs urgent speech as before.
- [/] US-009: S9 close docs, S10 push and PR (merge only on Lucas's approval), then the
      post-merge close PR.
- [-] #48 (reserved plugin name): closed as not planned (Lucas, 2026-11-29); the name stays.
- [ ] US-047 (#47): other notification types (MCP elicitation, agent needs input).
- [ ] Laptops: Lucas runs the 0.4.0 update block on each when he is on it.
- [ ] From now on: `in progress` label at S0 (removed by the close PR); re-estimate points at S1.
