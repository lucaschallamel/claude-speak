---
story_id: 'US-009'
story_type: 'user_story'
title: 'Skip trivial replies'
epic: '3 Smarter speech'
priority: 'High'
story_points: 1
status: 'Done'
assignee: ''
author: 'Claude Code'
created: '2026-11-07'
last_modified: '2026-11-29'
github_issue: 9
---

> [!note]- Progress updates
>
> - **2026-11-29**: [S10_MERGE] Merged as PR #53 (69153d5), CI 4/4 green; issue #9 closed; story Done, card DONE.
> - **2026-11-29**: [S9_CLOSE] AC1-AC5 ticked (verified by the S7 fresh review, AC2 and AC5b re-verified on c13ae4e); close docs committed; status stays In Progress until the merge.
> - **2026-11-29**: [S8_CAPTURE] Dev journal written, memory bank updated (US-006 block archived), READMEs reviewed (no change needed).
> - **2026-11-29**: [S7_CRITICAL_REVIEW] Fresh DoD review FAIL on AC2 (a mid-turn prompt logged after a queue-operation or attachment entry hid the tool step); fixed with a second gap found in the re-scan (prompt at the top of a cut tail); 72 of 72 real mid-turn prompts caught; 209 tests.
> - **2026-11-29**: [S5_ARCH_SEC_COMP_REVIEW] Fresh review PASS (1 medium, 1 low, 3 info), all mitigated: 40-character cap before the trim regex (quadratic on long non-letter runs), malformed entries speak; trust boundary touched, not security-sensitive; 208 tests.
> - **2026-11-29**: [S4_CODE_REVIEW] Fresh review PASS (2 low, 3 info) plus an author medium; all mitigated: a prompt typed while Claude worked no longer starts the turn, server tools count; 206 tests, 10 mutations caught.
> - **2026-11-29**: [S3_EXECUTE] Gate, text check and tool check in scripts/claude_speak.py; 16 tests (203 total, green); 7 mutations each fail the suite; README and CLAUDE.md updated.
> - **2026-11-29**: [S1_KICKOFF] Scope reviewed, 6 challenges (all resolved or deferred); AC1 trims every non-letter at both ends; no user prompt in the tail means speak; profile standard, 1 point kept.
> - **2026-11-29**: [S0_SELECT] Story selected, branch lucaschallamel/US-009-verbosity-levels-and-skipping-trivial-replies (Orca worktree), pipeline initiated; status In Progress, card DOING.
> - **2026-11-29**: Groomed: scope narrowed to skipping acknowledgements when no tool ran; renamed "Skip trivial replies"; 2 points to 1; status Ready. The file name keeps the old slug so links stay valid.
> - **2026-11-16**: Backlog review: Narrowed to skipping trivial replies. Priority High.
> - **2026-11-14**: Story file created from GitHub issue #9 (filed 2026-11-07); status Draft.

# US-009: Skip trivial replies

> GitHub issue [#9](https://github.com/lucaschallamel/claude-speak/issues/9) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

As Lucas, I want claude-speak to stay silent when Claude's whole reply is a bare acknowledgement such as "Done." or "OK." and no tool ran in that turn, so that a quick exchange doesn't end with spoken noise.

When a tool did run, the acknowledgement is still spoken: after a long tool run, "Done." is the only spoken sign that the turn finished.

## Acceptance Criteria

- [x] **AC1**: A Stop reply whose whole text, lowercased and with every leading and trailing character that is not a letter removed (whitespace, punctuation, markdown, emoji), is one of `done`, `ok`, `okay`, `got it`, `noted`, `sure`, `will do`, `understood`, `thanks` is not spoken when no assistant `tool_use` appears in the turn. No worker is spawned.
- [x] **AC2**: The same reply is spoken when the turn used a tool.
- [x] **AC3**: Anything else is spoken as today, including bare "Yes." and "No.", replies with extra words ("Done, the tests pass."), and acknowledgements in a longer reply.
- [x] **AC4**: Questions (`PreToolUse` AskUserQuestion), permission prompts (`PermissionRequest`), interjections and `/speak` are never skipped.
- [x] **AC5**: Unit tests cover the text check (each listed word, punctuation, case, markdown and emoji variants, yes/no, longer replies) and the tool check (tool in the turn, tool only before the last user prompt, no tool, no user prompt in the tail, unreadable transcript), using fixture transcripts.

## Technical Requirements

- Gate in the Stop path of `cmd_hook`, just before `spawn_worker`. The urgent paths return earlier, so they can't reach it.
- Cheap first: a pure text check (`is_trivial(text)`) with no IO. Only when it is true, read the transcript tail (`TRANSCRIPT_TAIL`, as `current_status` does) and look for an assistant `tool_use` block after the last real user prompt (`_is_user_prompt`). If the tail holds no user prompt, the turn is longer than the tail, which only tool output makes, so it counts as a tool turn and the reply is spoken. An unreadable transcript is spoken too.
- The word list is a named constant (`TRIVIAL_REPLIES`). No new setting: `/speak` still reads any reply on demand.
- Hook latency stays around 50 ms. Long replies cost nothing extra.

## Out of scope

- The `chime` and `detailed` verbosity levels (parked at the 2026-11-16 review): `summarize=false` already gives more, and a chime needs a bundled sound and a new server path.
- A setting to turn the skip off.

Effort: XS. Could go upstream: yes. Profile: standard (runtime code).

## S1 decisions (2026-11-29)

Kickoff: [US-009-s1-kickoff.md](../pipeline-audit-trail/artifacts/US-009-s1-kickoff.md).

- Trimming: every non-letter at both ends goes, so "**Done.**", "Done ✅" and "OK 👍" are skipped; inner text is kept, so "Done, the tests pass." is spoken (Lucas).
- No user prompt in the 256 KB tail means a long, tool-made turn: speak. The groomed rule ("the whole tail counts as the turn") could skip "Done." after one large tool result (Lucas).
- French acknowledgements are not added: multilingual replies are US-010 (parked).

## S3-S4 notes (2026-11-29)

- The turn starts at the last real user prompt, unless that prompt directly follows a tool step: a message typed while Claude works is logged mid-turn (72 such entries in 150 local transcripts), and the turn has then already used a tool. Server tools (`server_tool_use`) count as tools (S4).
- At S7 the fresh DoD review found that 29 of those 72 prompts have another entry type (`queue-operation`, `attachment` and the like) between the tool step and the prompt, which hid the tool step. The check now looks past entries that are neither user nor assistant. A re-scan then found one prompt whose tool step sat behind a 1.4 MB attachment, outside the tail: a prompt at the top of a cut tail now counts as a tool turn, since what came before it is unknown. All 72 are caught (S7). The cost, measured over 3,476 end-of-turn points in 150 local transcripts: no tool turn is taken for chat-only, and 24 of 562 chat-only turns count as tool turns (20 by the no-prompt-in-tail rule, 4 by the cut-tail rule), so a bare acknowledgement there is spoken: in doubt, speak.
- Text longer than 40 characters (`TRIVIAL_MAX_CHARS`) is never trivial, so the trim regex, quadratic on a long run of non-letters, never sees a long reply (S5). A malformed transcript entry counts as a tool turn: in doubt, speak (S5).
- The transcript tail read is shared with `current_status` (`_tail_lines`). It now keeps the first line of a transcript shorter than the tail; before, that whole entry was dropped. Interjections are unaffected in practice (Claude Code writes a non-prompt first line).

## Grooming decisions (2026-11-29)

- Trivial means an acknowledgement from the fixed list. "Yes" and "No" are not on it: after a quick question they are the answer.
- The tool check reads the transcript tail, and only for trivial text.
- No setting, as decided at the backlog review.
- Renamed and re-estimated to 1 point.

## Backlog review (2026-11-16)

- Keep only: skip replies like "Done." or "OK." when no tool ran. No new setting.
- The `chime` and `detailed` levels are parked: `summarize=false` already gives more, and a chime needs a bundled sound and a new server path.
- Never skip urgent speech (questions, permission prompts).
