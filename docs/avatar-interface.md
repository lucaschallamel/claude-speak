# Avatar interface: what claude-speak gives an avatar player

**Purpose**: the contract between claude-speak and an avatar (or any audio player that wants to
know what it is playing): what each player run carries, and what `/cue` is for.
**Audience**: authors of a `CLAUDE_SPEAK_PLAYER` command, such as a talking-head avatar, and
claude-speak maintainers.
**Scope**: the environment of each player run and the `/cue` request. Out of scope: how an
avatar renders anything, captions and persona routing on the avatar side.
**Related**: [README](../README.md) (`CLAUDE_SPEAK_PLAYER`, fork additions),
[US-034](roadmap/backlog/US-034-avatar-integration-contract.md),
[US-016 Personas](roadmap/backlog/US-016-personas.md).
**Last updated**: 2026-11-29 (US-049: `/cue` never goes through a proxy).

## Two channels

1. **The player run.** The voice server plays speech by running `CLAUDE_SPEAK_PLAYER` (or a
   found player such as `pw-play`) once per clip, with the WAV path as the last argument. The
   player must block until the clip has played and stop when it receives `SIGTERM`. Each run gets
   its own environment, described below. Spoken replies send their mood and gesture this way, so
   the cue arrives with the audio it belongs to.
2. **`POST <CLAUDE_SPEAK_AVATAR_URL>/cue`** with `{"mood": "...", "gesture": "..."}`, sent by
   the client for a cue with nothing to say. It is best effort, with a 1 s timeout, and only sent
   when `CLAUDE_SPEAK_AVATAR_URL` is set. It never goes through a proxy: `http_proxy`, the
   other proxy variables and macOS system proxy settings are ignored, so the avatar must be
   reachable directly.

## How speech is cut into runs

One reply, question, permission prompt or status line is one **utterance**. The server cuts it into chunks of about
80 characters (sentences, long ones split at commas and semicolons) and runs the player once per
chunk. Before speech is ready it may also run the player on a short silence to wake the output
device: a **warm** run.

## The environment of each run

The environment is the server's own environment without any `CLAUDE_SPEAK_*` variable, plus the
fields below. The server's `CLAUDE_SPEAK_*` variables are removed because they belong to whichever
session started the server, not to the speech being played. Every field is set on every run, as
an empty string when it does not apply. Values are plain strings with NUL bytes removed. `TEXT` is
capped at 2000 characters and the other fields at 64.

| Variable                  | Speech run                                                           | Warm run |
| ------------------------- | -------------------------------------------------------------------- | -------- |
| `CLAUDE_SPEAK_KIND`       | `speech`                                                             | `warm`   |
| `CLAUDE_SPEAK_UTTERANCE`  | An id shared by every chunk of the utterance, kept across a resume   | empty    |
| `CLAUDE_SPEAK_CHUNK`      | This chunk's number, from 1                                          | empty    |
| `CLAUDE_SPEAK_CHUNKS`     | How many chunks the utterance has; all of them play unless the speech is stopped, replaced or preempted (then it resumes) | empty    |
| `CLAUDE_SPEAK_SESSION`    | The Claude Code session id the speech came from (may be empty)      | empty    |
| `CLAUDE_SPEAK_MOOD`       | The utterance's mood, **on chunk 1 only**; empty when there is none | empty    |
| `CLAUDE_SPEAK_GESTURE`    | The utterance's gesture, **on chunk 1 only**; empty when none       | empty    |
| `CLAUDE_SPEAK_PERSONA`    | The persona speaking; empty until personas exist (US-016)           | empty    |
| `CLAUDE_SPEAK_TEXT`       | The words of this chunk as spoken, for captions (with another session active, chunk 1 starts with the project name) | empty    |
| `CLAUDE_SPEAK_LEAD_IN_MS` | Silence at the start of this clip, in milliseconds                   | `0`      |

Mood and gesture values come from the client's vocabulary (`AVATAR_MOODS` and `AVATAR_GESTURES`
in `scripts/claude_speak.py`); the server passes them on without checking them.

### What a player should do

- **Apply a cue when its clip starts playing**, after `LEAD_IN_MS` of silence, not when the run
  begins. A cue only comes with chunk 1, so applying whatever arrives fires it once per utterance.
- **Ignore warm runs** for anything visible. They are silence.
- **Use `UTTERANCE` and `CHUNK`** to group chunks, for example to build a caption from `TEXT`.
- A player that knows none of this can ignore every field; plain audio players do.

## Resume and replay

- **Resume.** Speech from another session can preempt a reply at a chunk boundary. The reply
  then resumes from its first unplayed chunk with the **same utterance id**, chunk numbers
  continuing where they stopped, and no mood or gesture (chunk 1 has already played). The first
  resumed clip has a lead-in again, so read `LEAD_IN_MS` on every run.
- **Replay** (`claude-speak again`). A replay is a new performance: a **new utterance id**,
  starting again at chunk 1 with the text, mood, gesture and persona of the speech it replays.

## What claude-speak does not do

- It has no avatar-specific code beyond passing these fields. It does not know where an avatar
  runs, and only the client posts `/cue`.
- It passes no configuration of its own to the player: every `CLAUDE_SPEAK_*` variable of the
  server's environment, `CLAUDE_SPEAK_AVATAR_URL` included, is removed. A player that needs
  settings (an avatar URL, say) reads them under a name that does not start with
  `CLAUDE_SPEAK_`, or has them built in.
- It does not wait for the avatar, and it does not read the player's exit status. A player that
  runs and exits with an error has had its clip; the server goes on with the next chunk. A
  player that cannot start at all (missing, or refused by the system) drops the rest of that
  utterance; the server logs it and goes on with the next utterance.
- A server from before this contract ignores `mood`, `gesture` and `persona`, so its replies
  carry no cue. It is replaced on the next plugin version bump.
