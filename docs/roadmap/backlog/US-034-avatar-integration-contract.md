---
story_id: 'US-034'
story_type: 'user_story'
title: 'Avatar integration contract: what each player run carries'
epic: '4 Characters'
priority: 'Medium'
story_points: 3
status: 'Done'
assignee: ''
author: 'Claude Code'
created: '2026-11-16'
last_modified: '2026-11-28'
github_issue: 34
---

> [!note]- Progress updates
>
> - **2026-11-16**: Story file created from GitHub issue #34, filed by the backlog review of 2026-11-16; status Draft.
> - **2026-11-28**: [S0_SELECT] Story selected, Orca worktree and branch `lucaschallamel/US-034-avatar-integration-contract` cut from main d480bb3, pipeline initiated (standard profile); status In Progress.
> - **2026-11-28**: [S1_KICKOFF] Scope refined, ACs rewritten (AC4 replay, AC5 client), three decisions by Lucas, profile standard, points stay 3.
> - **2026-11-28**: [S3_EXECUTE] Built: player env contract in server.py, cue in the /speak body, docs/avatar-interface.md; 157 tests green, real-server smoke passed.
> - **2026-11-28**: [S8_CAPTURE] Dev journal, memory bank (four files, archive rolled) and README review captured.
> - **2026-11-28**: [S9_CLOSE] Close docs committed (journal, memory bank, pipeline record); AC1-AC5 ticked as verified at S7; status stays In Progress until the merge.
> - **2026-11-28**: [S10_MERGE] PR #45 squash-merged as d26b54a after CI 4/4 green; issue #34 closed; status Done, card DONE.

# US-034: Avatar integration contract: what each player run carries

> GitHub issue [#34](https://github.com/lucaschallamel/claude-speak/issues/34) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

- One written contract (`docs/avatar-interface.md`) for what claude-speak gives an avatar player: per run and through `/cue`.
- The server passes an explicit environment to each player run: utterance id, chunk `i/n`, session, mood, gesture, persona, the chunk text, lead-in in ms, and `kind` (`warm` or `speech`).

The server runs the player once per ~80-character chunk, plus warm-up silence runs, and it inherits the environment of whichever session started it. A mood or gesture set per run would fire once per chunk, captions would arrive as fragments, and a persona read from the server's own environment would belong to the first session. Several avatar features (cues tied to their clip, persona channels, captions) depend on this.

## Acceptance Criteria

- [x] **AC1**: A fake player in the tests receives, on every speech run, `CLAUDE_SPEAK_KIND=speech`, `UTTERANCE`, `CHUNK` (1-based) and `CHUNKS`, `SESSION`, `PERSONA`, `TEXT` (that chunk's text) and `LEAD_IN_MS`, once per chunk; `MOOD` and `GESTURE` only on chunk 1; the same utterance id across a resume, with the chunk index continuing and no cue on the resumed runs.
- [x] **AC2**: Warm-up runs are marked `KIND=warm`, carry no utterance, text or cue, and `LEAD_IN_MS=0`.
- [x] **AC3**: The contract is documented in `docs/avatar-interface.md`: every field, when it is set, what the player should do with it, and that `/cue` is for cues without audio.
- [x] **AC4**: A replay is a new utterance id with the text and cue of the speech it replays.
- [x] **AC5**: For spoken replies the client sends mood and gesture in the `/speak` body and no longer posts `/cue`; no `CLAUDE_SPEAK_*` variable of the server's own environment reaches the player.

Effort: M. Could go upstream: partly (the environment contract; the cue fields are fork-only).

## Technical Requirements

- `Speaker._spawn` builds the env from a base with every `CLAUDE_SPEAK_*` removed, plus the fields above; `_resumed` keeps the utterance id, cue and persona.
- For spoken replies, mood, gesture and an optional persona travel in the `/speak` body with the text; the cue applies once per utterance (chunk 1 only). `/cue` stays for cues without audio.
- A field with no value is passed empty, never omitted. `LEAD_IN_MS` is the silence actually prepended to that run's clip (a resumed job gets a lead-in too).
- The stored `Clip` keeps text, mood, gesture and persona, so a replay can carry them.
- Generic: no avatar-specific code beyond passing documented fields. The server does not know the cue vocabulary; it coerces each field to a string, removes NUL bytes (a NUL in an env value makes `Popen` raise) and caps lengths. The client keeps validating cues against `AVATAR_MOODS` and `AVATAR_GESTURES`.
- Not built: the project label as a field, a `replay` kind, captions, any avatar-side code.

## Decisions (2026-11-28, S1)

- Switch now: spoken replies stop posting `/cue`. Until the avatar side forwards the new fields (a separate story in the avatar repository), the avatar shows no mood for spoken replies.
- Persona is reserved and passed through as `CLAUDE_SPEAK_PERSONA`, empty until US-016 fills it.
- The cue rides on chunk 1 only, so a simple player fires it once and a resumed reply never repeats it.
- Story points re-estimated: stay at 3.
