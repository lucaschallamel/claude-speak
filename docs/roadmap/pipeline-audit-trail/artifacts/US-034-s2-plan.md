# US-034 S2 Plan: Avatar integration contract

**Date**: 2026-11-28 | **Profile**: standard | **Story**:
[US-034](../../backlog/US-034-avatar-integration-contract.md) (issue #34) | **Input**:
[S1 kickoff](US-034-s1-kickoff.md)

**Purpose**: how S3 builds US-034, the options rejected and what could go wrong.
**Audience**: Lucas, the S3 author and the S4 to S7 reviewers.

## Approach

### Server (`scripts/server.py`)

1. **`player_env(base, fields)`**, a module-level pure function: copy `base` without any key
   starting `CLAUDE_SPEAK_`, then add each documented field as `CLAUDE_SPEAK_<NAME>`. Every value
   is coerced to `str`, NUL bytes are removed, and the value is capped (`TEXT` at 2000
   characters, the others at 64). Every documented name is always set, empty when unknown. One
   constant, `PLAYER_FIELDS`, lists the names; the doc and the tests use the same list.
2. **`Job`** gains `utterance` (a `uuid4().hex`, made per job), `mood`, `gesture`, `persona`
   (empty by default). **`Clip`** gains `text`, `mood`, `gesture`, `persona` with empty defaults,
   so the existing `Clip(...)` calls (`_prefetch`, `_resumed`) stay valid.
3. **`speak()`** takes `mood`, `gesture`, `persona` and puts them on the `Job`. **`do_POST`
   `/speak`** reads them from the body with `str(body.get(...) or "")`.
4. **`_spawn(path, fields=None)`**: `Popen(..., env=player_env(os.environ, fields or WARM))`,
   where `WARM` is `{"kind": "warm", "lead_in_ms": 0}`. `warm()` keeps calling `_spawn(silence)`.
5. **`_run` / `produce()`**: the queue carries `(path, fields)` instead of `path`. `produce`
   knows, per yielded chunk, its 1-based index (`job.played` at start plus the position plus 1),
   its text (`split_chunks(job.text)[index - 1]`), and the lead-in it prepended (ms, 0 after the
   first chunk of this run). Mood and gesture are set only when the index is 1. `drain()` unlinks
   `item[0]`. The main loop passes `fields` to `_spawn`.
6. **`_resumed`** copies `utterance`, `mood`, `gesture`, `persona`. The resumed job starts after
   chunk 1, so it never carries the cue (decision 3).
7. **`replay`**: a new `Job` (new utterance id). From the current job it copies text, mood,
   gesture and persona. From a stored clip it takes `clip.text` and the cue fields; `_remember`
   stores them. A stored clip is always whole, so `_audio` synthesises nothing for it (the
   split of `clip.text` has exactly `len(clip.chunks)` pieces).

### Client (`scripts/claude_speak.py`, stdlib only)

8. **`cmd_worker`**: on a leading cue, strip it. If text remains, pass `mood` and `gesture` to
   `send_to_server`, only when both are in `AVATAR_MOODS` / `AVATAR_GESTURES`. If no text remains,
   call `send_cue` (a cue without audio, `/cue` unchanged).
9. **`send_to_server`** gains `mood=""`, `gesture=""` and puts them in the body. No `persona` from
   the client yet (US-016).

### Documentation

10. **`docs/avatar-interface.md`** (new): purpose, the two channels (player run, `/cue`), a table
    of every field with when it is set and what a player should do, warm runs, resume and replay,
    and what claude-speak does not do. Linked from `README.md` (fork additions and the
    `CLAUDE_SPEAK_PLAYER` row) and from the `CLAUDE.md` architecture paragraph.

### Tests (`unittest`, no model, audio or network)

11. **AC1, AC2**: a real fake player, a small Python script run by the real `_spawn`
    (`sp.player = [sys.executable, fake]`), that writes its `CLAUDE_SPEAK_*` env to a JSON file
    per run. A three-chunk job: fields on each run, cue on chunk 1 only, lead-in only on run 1.
    A preempted job resumed: same utterance id, indexes continue, no cue. A warm run: `KIND=warm`,
    empty fields. A server-env `CLAUDE_SPEAK_DATA` does not reach the player (AC5).
12. **`player_env` unit tests**: NUL removed, caps applied, every name present, other variables
    kept.
13. **AC4**: replay from the current job and from a stored clip: new utterance id, same text and
    cue, no synthesis.
14. **AC5 client**: `cmd_worker` with a cued reply posts mood and gesture in the `/speak` body and
    makes no `/cue` request; a cue-only reply still posts `/cue`; an invalid cue is dropped.
15. Existing fakes that replace `_spawn` accept the new `fields` argument.

## Alternatives considered

| #   | Alternative                                                            | Why rejected                                                                                                                                       |
| --- | ---------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Pass the fields as command-line arguments to the player               | Breaks `pw-play`, `paplay`, `aplay`, which take the WAV as their last argument and reject unknown flags. Environment variables are ignored safely. |
| 2   | A sidecar JSON file next to each WAV                                   | Every player must learn to look for it, and the server must clean it up. The environment needs neither.                                            |
| 3   | The server posts the cue to the avatar URL when chunk 1 starts         | Avatar-specific code in the server, against the story's "generic" requirement and unfriendly to upstream.                                          |
| 4   | Fields set on `self` before `_spawn(path)`, so its signature stays     | Hidden state shared by the warm and speech paths under a lock; a signature change is clearer and the test fakes are few.                           |
| 5   | Test only with a fake `_spawn` that records its arguments              | Would not prove what `Popen` passes. A real subprocess fake checks the actual environment; the existing fakes stay for the other tests.            |
| 6   | Mood and gesture on every run, player dedupes by utterance id          | Lucas chose chunk 1 only (S1): a simple player then behaves right.                                                                                 |

## What could go wrong

| #   | Risk                                                                                                                                       | Guard                                                                                                     |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| 1   | A NUL byte in a field makes `Popen` raise `ValueError` inside `_run`. That escapes `_loop` and kills the playback thread for good.         | `player_env` removes NUL from every value; a test sends a NUL through `/speak` fields and text.           |
| 2   | The chunk index is off by one after a resume (`job.played` read at the wrong time).                                                        | Index computed from `played` captured when `produce` starts; the resume test checks exact indexes.         |
| 3   | A replay from a stored clip now has text, so `_audio` could synthesise again if the clip were partial.                                     | `_remember` stores only whole clips; the replay test fails if `synth` is called.                          |
| 4   | Existing tests break on the new `_spawn` and queue-item shapes.                                                                            | Update the fakes in the same commit; the full suite runs before S3 completes.                             |
| 5   | A very long chunk (no sentence or comma break) makes a huge env value.                                                                     | `TEXT` cap of 2000 characters, far below the Linux per-string limit (128 KiB).                            |
| 6   | An old server (before this change) ignores `mood` and `gesture` in the body, so a reply loses its cue until the server restarts.           | Dev only until the 0.5.0 release bump, which retires the old server (US-030). Noted in the doc.           |
| 7   | The avatar shows no mood for spoken replies until agent-avatar #16 lands.                                                                  | Accepted by Lucas at S1.                                                                                  |
| 8   | Upstream merge friction from new `Job` and `Clip` fields.                                                                                  | Defaults on every new field; the environment contract (generic part) is the upstream candidate.            |

## Deviations from S1

None. Two details settled here: the per-run queue item becomes `(path, fields)`, and the fake
player for AC1 and AC2 is a real subprocess.

## Effort

3 points, unchanged: about 60 lines of server code, 15 of client code, one doc, about 10 tests.
