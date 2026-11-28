---
entry_date: 2026-11-28
author: 'Lucas Challamel'
focus_area: 'US-034: the avatar integration contract, what each player run carries'
status: completed
session_duration: 'one session, 2026-11-28'
tags: [us-034, avatar, player-env, contract, subprocess, mutation-testing, cu-pipe, fresh-review]
version: '1.0.0'
last_updated: '2026-11-28'
maintained_by: 'Lucas Challamel'
---

**Session summary**: US-034 gave every player run its own environment (utterance id, chunk i/n,
session, persona, chunk text, lead-in, and the cue on chunk 1 only), moved the spoken cue from
`/cue` into the `/speak` body, and documented it all in `docs/avatar-interface.md`. Along the way,
the reviews found a way one request field could silence the server, and it was fixed.

## Why (High-Level Context)

The server runs the player once per ~80-character chunk, and each run inherited the environment of
whichever session first started the server. A cue set per run would fire once per chunk, captions
would arrive as fragments, and a persona read from that environment would belong to the first
session. The cue itself was posted to the avatar's `/cue` seconds before the audio. Personas
(US-016), captions and cue sync all need a per-run contract first. Story:
[US-034](../../../roadmap/backlog/US-034-avatar-integration-contract.md), issue #34; first story
of milestone 4 Characters.

**Session objectives**:

- The player receives the documented fields once per chunk, with the same utterance id across a
  resume (AC1). Warm runs are marked and carry no cue (AC2). The contract is written down (AC3).
- Replay and the client side covered (AC4, AC5, added at S1).

## How (The Journey)

### S1: three contract decisions

The code had one spawn site (`Speaker._spawn`) and two callers: `warm()` and `_run()`. Lucas
chose three things:

- **Switch now:** spoken replies stop posting `/cue`, accepting that the avatar shows no reply
  mood until agent-avatar #16 (filed the same day) forwards the fields.
- **Reserve persona:** pass it through, empty until US-016.
- **Cue on chunk 1 only:** a simple player then fires it once, and a resume never repeats it.

AC1 was rewritten to list the fields, and AC4 (replay) and AC5 (client body, environment stripped)
were added.

### S3: build, and a real subprocess as the fake player

- **`player_env(base, fields)`**: a pure function. It removes every `CLAUDE_SPEAK_*` variable,
  then sets all ten `PLAYER_FIELDS`, empty when unknown, with values coerced and capped.
- **Queue items**: `_run`'s queue now carries `(path, fields)`. The producer knows each chunk's
  number (`job.played` at start + position + 1), its text and the lead-in it actually prepended.
  A resume gets a lead-in too, so `LEAD_IN_MS` is measured, not assumed.
- **Resume and replay**: `_resumed` copies the utterance id. A replay is a new id; a stored
  `Clip` now keeps the text and cue for it.
- **The fake player is a real process**: a 6-line Python script that dumps its `CLAUDE_SPEAK_*`
  variables to a JSON file per run. The tests therefore check what `Popen` really passes, not
  what a mock was handed.
- **Mutations**: five, each run in place and restored with `cmp` (no env, cue on every chunk,
  resume new id, no NUL strip, no prefix strip). Each one made a contract test fail.
- **Real-server smoke test**: a dev data dir with the installed models symlinked, and the fake
  player set as `CLAUDE_SPEAK_PLAYER`. It confirmed the whole path on real Kokoro.

### What the reviews changed

- **S4 (fresh quality review, PASS)**:
  - A test that drives a real preemption through `_run`, instead of calling `_resumed()` alone.
  - A guard against a zero sample rate.
  - `_spawn` now defaults to the warm fields instead of treating an empty dict as warm.
  - Two doc lines: players get no `CLAUDE_SPEAK_*` configuration, and `TEXT` is the words as
    spoken.
- **Ponytail review**: no findings. It noted an older gap: a player that fails to start kills the
  playback thread.
- **S5 (fresh architecture and security review, PASS with one Medium)**: JSON allows a lone
  surrogate (`"\ud800"`), and `Popen(env=…)` then raises `UnicodeEncodeError`. That escaped `_run`
  and `_loop`, killed the playback thread and left the play counter raised. Reproduced, then fixed
  in three layers:
  - values are encoded as UTF-8 with `replace`;
  - the counter is raised only after `Popen` succeeds;
  - a player that fails to start drops that utterance cleanly, and `_loop` logs any job error and
    goes on.

  The ponytail note was the same problem from a different input. Recorded as "trust boundary
  touched, not security-sensitive".
- **S6 (gates, PASS)**: unittest in three forms (local, bare CI, Python 3.10), ruff 0.15.4, the
  story validator and the pipeline audit. `claude plugin validate .` fails on the reserved
  `claude-` name rule. That rule is new, this branch doesn't touch the name, and Lucas left it out
  of scope.
- **S7 (fresh DoD review, WARN)**: the doc's "if the player fails, the server goes on" no longer
  matched the S5 fix. The doc now separates a player that exits with an error (the utterance goes
  on, now tested) from one that cannot start (the rest is dropped). One reviewer challenge
  (`CHUNKS` on a replay of speech still playing) was wrong, and an existing test showed it.

### Principle codes

- **[SF]**: one pure function and one tuple carry the contract; no avatar code in the server.
- **[REH]**: no request field or player failure can stop playback.
- **[IV]**: values are sanitised at the one place they cross into `Popen`.
- **[TST]**: a real subprocess fake, and 10 mutations that each failed a test.
- **[SCP]**: the "not built" list held: no label field, no `replay` kind, no captions, no avatar
  code.

## Final State & Next Steps

- **Tests**: 162 pass, on Python 3.10 too and without numpy. Ruff is clean.
- **Diff**: about 95 lines in `server.py`, 20 in `claude_speak.py`, one new doc, about 25 new
  tests.
- **Accepted gap**: until agent-avatar #16 lands, spoken replies show no mood or gesture on the
  avatar.
- **Release**: a running 0.4.0 server ignores the new `/speak` fields until the 0.5.0 version
  bump retires it. The PR body must also say that custom players no longer inherit
  `CLAUDE_SPEAK_*`.
- **Next**: S9 close docs, S10 PR, then the close PR. Upstream: the environment contract is
  generic; the cue fields are fork-only.
- **Open outside the story**: the reserved plugin name in `claude plugin validate`.

## Reflection

- **What went well**:
  - Testing through a real process made the contract tests prove what the player sees.
  - Mutations made "the test covers it" a checked claim.
  - The S5 reviewer's surrogate case was real and small to fix. It also closed the older thread
    death the ponytail review had noted.
- **What could improve**: the S3 doc sentence about player failure was written before S5 changed
  the behaviour, and only S7 caught the drift. When a review fix changes behaviour, grep the
  contract doc in the same commit.
- **Learned**: JSON can carry strings that Python cannot encode as UTF-8. Every value that goes
  from a request into an OS interface (environment, argv, file names) needs an explicit encoding
  step, not only a NUL strip.
