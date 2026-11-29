# Active context

**Last Updated**: 2026-11-29

**Purpose**: the current focus. Rolling: keep the last one or two sessions, move older ones to
[archive/](archive/activeContext-archive.md).

## Currently working on

Nothing in flight. US-049 merged as PR #55 (ed0529d) on 2026-11-29 and closed; release 0.5.0 is
on main. Next story per `docs/ROADMAP.md` (0.6.0, rest of milestone 3).

## Current phase

Milestone 2 Quiet shipped as v0.4.0 (2026-11-15). Release 0.5.0 shipped early with US-049 (PR #55,
2026-11-29): it carries US-030, US-031, US-006, US-009 (milestone 3), US-034 (milestone 4) and
US-049 (decision of 2026-11-29). The rest of milestone 3 Smarter speech ships as 0.6.0; order in
`docs/ROADMAP.md`.

## Session 2026-11-29: US-049 , send_cue never uses a proxy; release 0.5.0

- **Focus**: eighth story through `/cu:pipe` (lightweight profile), S0-S8 in the Orca worktree
  `US-049-send-cue-no-proxy`; local card only, no GitHub issue. Fresh reviews at S4, S5, S7 and
  one ponytail review; every finding mitigated at Lucas's request.
- **Delivered**: `send_cue` posts through `build_opener(ProxyHandler({}))`, so `http_proxy`, the
  other proxy variables and macOS system proxy settings no longer swallow a cue; README and
  `docs/avatar-interface.md` say so. `plugin.json` is 0.5.0. A real-socket test with a dead proxy
  fails on the old code; the mocked tests patch `OpenerDirector.open` so a revert to `urlopen` is
  caught. 210 tests after merging main (US-009).
- **Key decisions**: 0.5.0 ships now with US-030, US-031, US-034, US-006 and US-049 (US-009 merged
  first, so it ships too); the rest of milestone 3 ships as 0.6.0 (Lucas, S1). Not
  security-sensitive (Lucas, S1). A remote avatar behind a proxy is out of scope. Opener built per
  call, not at import (hooks start fast).
- **Learnings**: `urlopen` and a custom opener share only `OpenerDirector`; mock there when a test
  must notice which opener runs. A 0.4.0 server cannot `/quit`: the README `pkill` pattern was
  checked against the live installed server before the bump.
- **Journal**: [2026-11-29-us-049-send-cue-no-proxy](../docs/dev-journal/2026/11/2026-11-29-us-049-send-cue-no-proxy.md)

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

- [x] US-049: merged as PR #55 (ed0529d), CI 4/4 green; closed. Release 0.5.0 is on main.
- [x] 0.5.0 installed on the desktop (2026-11-29): `marketplace update` then `plugin update`
      in place, the `pkill` line once; data dir and pluginConfigs survived; `claude-speak status`
      shows server and client 0.5.0. Sessions pick it up when restarted. Still to check:
      `claude-speak status` across a real 0.5.0 to 0.5.x update.
- [ ] 0.6.0: milestone 4 Session control (#32, #7, #33, then #35, #37, #12, #47). Created on
      2026-11-29; milestone 3 closed as shipped in v0.5.0; Characters renumbered 5; parked #8,
      #10 and #14 have no milestone.
- [x] US-034: merged as PR #45 (d26b54a), CI 4/4 green; closed. The 0.5.0 release notes repeat
      the custom-player change (no `CLAUDE_SPEAK_*` in the player env).
- [x] agent-avatar #16: avatar-play forwards mood and gesture from the player env (closed).
- [x] US-006: merged as PR #49 (0d9ea2d), CI 4/4 green; closed. The 0.5.0 bump retires a
      running 0.4.0 server, which until then packs urgent speech as before.
- [x] US-009: merged as PR #53 (69153d5), CI 4/4 green; closed.
- [-] #48 (reserved plugin name): closed as not planned (Lucas, 2026-11-29); the name stays.
- [ ] Laptops: Lucas runs the 0.5.0 update block (marketplace update, plugin update, the
      `pkill` line once) on each when he is on it.
- [ ] From now on: `in progress` label at S0 (removed by the close PR); re-estimate points at S1.
