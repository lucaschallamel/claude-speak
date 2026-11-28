# US-034 S1 Kickoff: Avatar integration contract

**Date**: 2026-11-28 | **Profile**: standard | **Story**:
[US-034](../../backlog/US-034-avatar-integration-contract.md) (issue #34)

**Purpose**: S1 review of US-034 (scope, ACs, feasibility, risks) and the input to the S2 plan.
**Audience**: Lucas and the agent running the pipeline.

Issue #34 was re-read on 2026-11-28 and has no comments, so the story file and US-016's settled
decisions held everything known.

## Findings from the code

- **One spawn site, two callers.** `Speaker._spawn(path)` (`scripts/server.py:358`) starts the
  player with no `env`, so every run inherits the server's environment: the environment of
  whichever session first started the server. It is called by `warm()` (silence, `server.py:351`)
  and by `_run()` once per chunk (`server.py:616`).
- **Lead-in lives in chunk 1 of each run of `_run`.** `produce()` prepends `lead_in()` seconds of
  silence to the first chunk it yields (`server.py:579`). On a resumed job that is the first
  unplayed chunk, so a resume also gets a lead-in; the run's lead-in in ms must be computed where
  the silence is added, not assumed to be zero after chunk 1.
- **Resume and replay build new `Job`s.** `_resumed()` (`server.py:465`) copies session, text,
  voice, speed, priority, `at` and the chunks made; it is where the utterance id and cue must be
  carried over. `replay()` (`server.py:472`) builds a job from the current job or from a stored
  `Clip`, which holds samples only: a replay of a stored clip has `text=""`, so its chunk text
  is unknown unless the clip keeps it.
- **The cue today.** `cmd_worker` (`scripts/claude_speak.py:757`) strips a leading
  `[mood gesture]` and calls `send_cue()`, which posts to `CLAUDE_SPEAK_AVATAR_URL/cue`
  immediately, before `/speak` and seconds before the audio. `send_cue` validates against
  `AVATAR_MOODS` and `AVATAR_GESTURES`.
- **The player in use.** agent-avatar's `avatar-play` reads no environment variable (URL is
  hard-coded), so removing `CLAUDE_SPEAK_*` from the player's environment breaks nothing there.
- **Tests already fake the player.** `tests/test_server.py` replaces `sp._spawn` and `sp._reap`
  (for example `run_job`, line 663), so a fake player that records the env per run fits the
  existing pattern. The fake must record what `_spawn` is asked to pass, so `_spawn`'s env
  building has to be reachable from the test (a pure helper, or `_spawn` taking the fields).
- **Persona.** No persona exists yet. US-016's backlog review (2026-11-16) moved "pass persona,
  mood and gesture to the player" into this story.

## Decisions (Lucas, 2026-11-28, via AskUserQuestion)

1. **Switch now.** Spoken replies stop posting `/cue`; their mood and gesture travel in the
   `/speak` body and reach the player run. `/cue` stays for cues without audio. The avatar side
   (avatar-play forwarding the fields to the page) is a separate story in the avatar repository
   (agent-avatar #16, filed 2026-11-28);
   until it lands the avatar shows no mood for replies. The public issue does not link the
   private repository.
2. **Persona reserved and passed through.** `/speak` accepts an optional `persona`; the server
   passes it as `CLAUDE_SPEAK_PERSONA`, empty until US-016 fills it.
3. **Cue on the first chunk only.** Only the run for chunk 1 of an utterance carries mood and
   gesture; a resumed reply (which starts after chunk 1) never fires it again.

## Decisions taken by the agent (smallest complete option; open to challenge at S2)

- **Field names** (all prefixed `CLAUDE_SPEAK_`): `KIND` (`speech` or `warm`), `UTTERANCE`,
  `CHUNK` (1-based), `CHUNKS`, `SESSION`, `MOOD`, `GESTURE`, `PERSONA`, `TEXT`, `LEAD_IN_MS`.
  A field with no value is passed empty, never omitted, so a player can read every documented
  name.
- **Base environment**: the server's environment with every `CLAUDE_SPEAK_*` key removed, then
  the fields above. Other variables (`PATH`, `XDG_RUNTIME_DIR`, `PULSE_*`) stay: players need
  them.
- **Warm runs**: `KIND=warm`; utterance, chunk, text and cue empty; `LEAD_IN_MS=0`.
- **Replay**: a new utterance id (it is a new performance) and `KIND=speech`; it carries the
  text and cue of the speech it replays. The stored `Clip` keeps the text, mood, gesture and
  persona for that.
- **Server stays generic**: it does not know the mood or gesture vocabulary. It coerces each
  field to a string, removes NUL bytes (an env value with NUL makes `Popen` raise) and caps
  lengths. The client keeps validating cues against `AVATAR_MOODS` and `AVATAR_GESTURES`.
- **Not built**: the project label as a field, a `replay` kind, captions in claude-speak, any
  avatar-side code.

## Review against the criteria

- **Scope.** Bounded: one server spawn path, one client send path, one doc, tests. Slightly
  wider than the story text because replay must carry the fields (the Clip change). Re-estimated
  at 3 points: it stays 3.
- **Requirements.** AC1 named "the documented fields" without listing them and did not cover
  warm lead-in, replay or the client side; tightened below. Non-functional: no new dependency,
  client stays stdlib only, chunk size unchanged.
- **Feasibility.** Clear; aligns with the existing fake-player tests. No ADR needed: the contract
  doc is the decision record.
- **DoD.** All tests run without model, audio or network; the contract doc names every field and
  when it is set.

## Challenge Log

**Story**: US-034 | **Profile**: standard | **Entries**: 6

| #   | Aspect               | Challenge                                                                                                                                         | Disposition                                                                                                                                                       | Status   |
| --- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
| 1   | Scope stress-test    | Does "stop posting /cue for spoken replies" belong here, given the avatar loses reply moods until the avatar repo catches up?                     | Lucas: switch now; avatar-side story filed separately. Accepted gap recorded in the story.                                                                        | resolved |
| 2   | Scope stress-test    | Persona does not exist yet; is passing it scope creep?                                                                                            | Lucas: reserve and pass through, empty until US-016. One optional body field, no logic.                                                                          | resolved |
| 3   | AC testability       | AC1 says "the documented fields" without listing them, and "once per chunk" is ambiguous about the cue.                                          | AC1 rewritten to list the fields, the 1-based chunk index and the cue on chunk 1 only; AC4 added for replay and AC5 for the client body.                         | resolved |
| 4   | Risk surfacing       | Chunk text comes from the client; a NUL byte in an env value makes `Popen` raise `ValueError`, which would kill the playback loop's run silently. | Server strips NUL from every field and caps lengths; a test feeds a NUL. Recorded in the technical requirements.                                                  | resolved |
| 5   | Risk surfacing       | A resumed reply gets a new lead-in (produce() adds it to its first unplayed chunk); a hard-coded `LEAD_IN_MS` would be wrong.                     | `LEAD_IN_MS` computed where the silence is added; test covers a resume.                                                                                           | resolved |
| 6   | Dependency freshness | US-016 and avatar features (cue sync, persona channels, captions) depend on this; does anything this depends on still need to land?             | Nothing upstream of it: US-005 (resume) and US-030 are merged. Downstream: US-016 fills persona; the avatar-repo story consumes the fields.                         | resolved |

No entry is open.
