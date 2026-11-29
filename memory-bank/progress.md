# Progress

**Last Updated**: 2026-11-29

**Purpose**: what works, what is left, and the history. Details per story are in
[docs/roadmap/backlog/](../docs/roadmap/backlog/).

## Works

- Spoken summaries, `/speak`, `/rephrase`, settings skill, spoken questions, mid-turn
  interjections, `[mood gesture]` avatar cues (fork additions in README).
- Released in v0.4.0 (2026-11-15): barge-in on dictation (#2), hush on new prompt (#3), instant
  replay and hotkeys (#4), priority lanes across sessions (#5, PR #26). Installed on omarchy; the
  laptops need the update block.
- Merged to main (US-030, PR #40, 2026-11-20): a plugin update takes
  effect on the next utterance. The old server drains and exits, then the new one starts; only an
  older server is replaced. Reaches installs with 0.5.0.
- Merged to main (US-031, PR #43, 2026-11-20): `SettingsDriftTest` fails when a setting is missing from one of
  its places, a default differs, or a skill flag and the `config` parser disagree.
- Merged to main (US-034, PR #45, 2026-11-28): each player run is told what it plays through
  `CLAUDE_SPEAK_*` environment variables (contract in `docs/avatar-interface.md`); spoken replies
  carry their cue in the `/speak` body; no request field or player failure stops playback.
- Merged to main (US-006, PR #49, 2026-11-29): permission prompts are spoken from an observe-only
  `PermissionRequest` hook; an approved prompt is hushed; urgent speech starts with its first
  sentence alone (first audio about 0.6-0.8 s after the dialog).
- Merged to main (US-009, PR #53, 2026-11-29): a bare acknowledgement ("Done.", "OK", "Got it.")
  after a turn with no tool call is not spoken; tool turns, "Yes"/"No" and urgent speech always are.
- Released in 0.5.0 (US-049, PR #55, 2026-11-29): the client's `/cue` post never goes through a
  proxy; the plugin version is 0.5.0.
- 210 unit tests (17 need numpy: CI runs them on the 3.13 jobs, the 3.10 jobs skip them), CI on
  Linux and macOS.

## Milestones

- [x] 1 Foundation: v0.3.3 (2026-11-07), PRs #17, #18, #19.
- [x] 2 Quiet: v0.4.0 (2026-11-15), PRs #20, #21, #23, #26.
- [ ] 3 Smarter speech: #30, #31, #6, #9 shipped in 0.5.0 (with #34 and US-049, decision of
  2026-11-29); #32, #7, #33, then #35, #37, #12 ship as 0.6.0.
- [ ] 4 Characters, after 3: #34, #36, #13, #16 (agent-avatar Foundation is done).
- Parked: #8, #10, #14. Cut (not planned): #11, #15. Order and reasons: backlog review of
  2026-11-16 in `docs/ROADMAP.md` and each story file.

## Known issues

- Until agent-avatar #16 lands, spoken replies show no mood or gesture on the avatar (US-034
  decision: `/cue` no longer sent for replies). A running 0.4.0 server ignores the new `/speak`
  fields until the 0.5.0 bump retires it.
- `claude plugin validate .` fails on the reserved name `claude-speak` (predates the fork; name
  kept by decision of 2026-11-20; #48 filed at US-006 S7 and closed as not planned).
- Lanes under heavy CPU load: with several busy sessions the question's worst-case wait over a
  status line can pass 2.5 s (Kokoro synthesis slows); met on a quiet machine (US-005 decision 23).

## Decision log

- 2026-11-29 (US-049): release 0.5.0 now with US-030, US-031, US-034, US-006, US-009 and US-049; the
  rest of milestone 3 as 0.6.0 (Lucas, S1; US-009 merged first, so it ships too). `send_cue` never
  uses a proxy (`ProxyHandler({})`, built per call); the model download keeps proxy support; a
  remote avatar behind a proxy is out of scope; not security-sensitive. Every S4, S5, S7 and
  ponytail finding mitigated (Lucas).

- 2026-11-28/29 (US-006): speak permission prompts from an observe-only `PermissionRequest`
  hook, not `Notification` (6 s late, no tool name); other notification types to US-047 (#47);
  wording names the tool and Bash's `description`, said as Claude's claim, never the command;
  lead-in kept, AC1 measures playback start; avatar attention clear deferred to the avatar's
  sticky-outline story; not security-sensitive, no full audit (S5); urgent speech keeps its first
  sentence in its own chunk, replies and status lines unchanged (S7). Every S4, S5, S7 and
  ponytail finding mitigated (Lucas).

- 2026-11-28 (US-034): spoken replies send their cue in the `/speak` body, not to `/cue`; the
  player gets the cue on chunk 1 only; persona reserved and passed through, empty until US-016; a
  replay is a new utterance id; the player env drops every `CLAUDE_SPEAK_*` of the server; no
  contract version field until a breaking change. Non-UTF-8 values replaced, spawn and job
  failures logged and survived (S5). Plugin-name validator failure stays out of scope. Every S4,
  S5, S7 and ponytail finding mitigated (Lucas).

- 2026-11-20 (US-031): the drift test maps key to `config` flag (`auto_speak` -> `--auto`)
  instead of editing the skill; default values are compared; the real parser is read through
  `config --help`, because `parse_known_args` drops unknown flags silently (S5, S7); not covered:
  how `cmd_config` handles a flag, and `with_voice()` flags. Upstream in the later batch, no
  version bump. Every S4, S5, S7 and ponytail finding mitigated (Lucas).

- 2026-11-20 (grilling after US-030): release stays per milestone (0.5.0 at the end of
  milestone 3, with `pkill` once in its update block). A feature PR's merge approval also covers
  its close PR if that PR only flips status (story, card, ROADMAP, pipeline record, memory-bank
  status lines) with CI green. If code changes after S7, a fresh delta review covers that diff.
  The plugin name `claude-speak` is kept for good. US-030 joins the later upstream batch. The
  handoff check is a manual script (`tests/manual/handoff.sh`). Next story: US-031, lightweight.

- 2026-11-19/20 (US-030): replace only an older server (newer wins); drain, then refuse with 503,
  with one retry through `ensure_server()`; 120 s client wait; 100 s server drain cap; no
  automatic kill of 0.4.x servers, so the 0.5.0 update block keeps `pkill` once (Lucas). Every
  S4, S5, S7 and ponytail finding mitigated at Lucas's request. Details are in the story file and
  on issue #30.

- 2026-11-14 (US-004): replay restarts the speech playing now rather than an older clip; a
  cancelled job stops waiting for synthesis in flight (rewrites upstream `_run`).
- 2026-11-14: release stays per milestone; `again` reaches installs with 0.4.0.
- 2026-11-16 (backlog review: four-seat adversarial council plus a judge): Smarter speech before
  Characters, milestones renamed 3 and 4 to match ("useful first", Lucas's choice over "characters first"); 8 new stories (#30-#37:
  stale-server restart, settings drift test, mute one session, session lifecycle, avatar
  contract, durable config dir, distinct voice per session, focus the waiting session); US-006
  voice-only first; US-007/009/012/013/016 reduced; #8/#10/#14 parked; #11/#15 cut.
- 2026-11-14/15 (US-005): lanes urgent > normal > low after replay; cut status lines, resume
  replies at a chunk boundary; stale status lines dropped 5 s after the hook; one ~80-char chunk
  rule for all speech (was 250) after a 15 s wait was heard over a reply; stop-ahead and a single
  prefetch worker; the latency bars are medians, met on a quiet machine. All 23 decisions are in
  the story file and on issue #5.

## History

- 2026-11-07: CLAUDE.md, tests, CI, table-reading fix; backlog of 15 issues; Serena onboarded.
- 2026-11-13: #2 barge-in and #3 hush merged.
- 2026-11-14: COPPER harness enabled (PR #22); US-004 delivered through the full pipeline (PR #23).
- 2026-11-14: trust-boundary list and workflow decisions on main (PR #25).
- 2026-11-14/15: US-005 priority lanes through S0-S8 on its branch.
- 2026-11-19/20: US-030 stale-server restart delivered through the full pipeline (PR #40, 5eaabfa).
- 2026-11-20: US-031 settings drift test delivered through the full pipeline (PR #43, de4a0ee).
- 2026-11-28: US-034 avatar integration contract delivered through the full pipeline (PR #45, d26b54a).
- 2026-11-29: US-006 spoken permission prompts delivered through the full pipeline (PR #49, 0d9ea2d).
- 2026-11-29: US-009 skip trivial replies delivered through the full pipeline (PR #53, 69153d5).
- 2026-11-29: US-049 cue without proxy and release 0.5.0 delivered through the full pipeline
  (PR #55, ed0529d).
