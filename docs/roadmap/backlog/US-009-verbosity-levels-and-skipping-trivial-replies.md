---
story_id: 'US-009'
story_type: 'user_story'
title: 'Skip trivial replies'
epic: '3 Smarter speech'
priority: 'High'
story_points: 1
status: 'Ready'
assignee: ''
author: 'Claude Code'
created: '2026-11-07'
last_modified: '2026-11-29'
github_issue: 9
---

> [!note]- Progress updates
>
> - **2026-11-29**: Groomed: scope narrowed to skipping acknowledgements when no tool ran; renamed "Skip trivial replies"; 2 points to 1; status Ready. The file name keeps the old slug so links stay valid.
> - **2026-11-16**: Backlog review: Narrowed to skipping trivial replies. Priority High.
> - **2026-11-14**: Story file created from GitHub issue #9 (filed 2026-11-07); status Draft.

# US-009: Skip trivial replies

> GitHub issue [#9](https://github.com/lucaschallamel/claude-speak/issues/9) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

As Lucas, I want claude-speak to stay silent when Claude's whole reply is a bare acknowledgement such as "Done." or "OK." and no tool ran in that turn, so that a quick exchange doesn't end with spoken noise.

When a tool did run, the acknowledgement is still spoken: after a long tool run, "Done." is the only spoken sign that the turn finished.

## Acceptance Criteria

- [ ] **AC1**: A Stop reply whose whole text, after trimming whitespace, case and trailing punctuation, is one of `done`, `ok`, `okay`, `got it`, `noted`, `sure`, `will do`, `understood`, `thanks` is not spoken when no assistant `tool_use` appears in the turn. No worker is spawned.
- [ ] **AC2**: The same reply is spoken when the turn used a tool.
- [ ] **AC3**: Anything else is spoken as today, including bare "Yes." and "No.", replies with extra words ("Done, the tests pass."), and acknowledgements in a longer reply.
- [ ] **AC4**: Questions (`PreToolUse` AskUserQuestion), permission prompts (`PermissionRequest`), interjections and `/speak` are never skipped.
- [ ] **AC5**: Unit tests cover the text check (each listed word, punctuation and case variants, yes/no, longer replies) and the tool check (tool in the turn, tool only before the last user prompt, no tool), using a fixture transcript.

## Technical Requirements

- Gate in the Stop path of `cmd_hook`, just before `spawn_worker`. The urgent paths return earlier, so they can't reach it.
- Cheap first: a pure text check (`is_trivial(text)`) with no IO. Only when it is true, read the transcript tail (`TRANSCRIPT_TAIL`, as `current_status` does) and look for an assistant `tool_use` block after the last real user prompt (`_is_user_prompt`). If the tail holds no user prompt, the whole tail counts as the turn.
- The word list is a named constant (`TRIVIAL_REPLIES`). No new setting: `/speak` still reads any reply on demand.
- Hook latency stays around 50 ms. Long replies cost nothing extra.

## Out of scope

- The `chime` and `detailed` verbosity levels (parked at the 2026-11-16 review): `summarize=false` already gives more, and a chime needs a bundled sound and a new server path.
- A setting to turn the skip off.

Effort: XS. Could go upstream: yes. Profile: standard (runtime code).

## Grooming decisions (2026-11-29)

- Trivial means an acknowledgement from the fixed list. "Yes" and "No" are not on it: after a quick question they are the answer.
- The tool check reads the transcript tail, and only for trivial text.
- No setting, as decided at the backlog review.
- Renamed and re-estimated to 1 point.

## Backlog review (2026-11-16)

- Keep only: skip replies like "Done." or "OK." when no tool ran. No new setting.
- The `chime` and `detailed` levels are parked: `summarize=false` already gives more, and a chime needs a bundled sound and a new server path.
- Never skip urgent speech (questions, permission prompts).
