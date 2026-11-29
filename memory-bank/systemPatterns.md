# System patterns

**Last Updated**: 2026-11-29

**Purpose**: architecture and the patterns that must hold. The full map is in
[CLAUDE.md](../CLAUDE.md) (Architecture); this file records only what CLAUDE.md does not.

## Architecture in one line

Hooks call a stdlib client (`scripts/claude_speak.py`), which detaches a worker, summarises with a
nested `claude -p`, and sends text to a Kokoro server (`scripts/server.py`) on a Unix socket. The
server queues speech by lane (replay, urgent, normal, low) and per session, and plays it chunk by
chunk through a player command, which agent-avatar replaces.

## Patterns

- **Detach early**: hooks return in about 50 ms; real work runs in `_worker`.
- **One queue, per-session replacement**: newer speech from a session replaces its older speech.
- **Additive fork changes**: new behaviour behind settings or env vars; upstream code paths kept.
- **Integration through env**: agent-avatar is reached only through `CLAUDE_SPEAK_PLAYER` and
  `CLAUDE_SPEAK_AVATAR_URL`. Since US-034 each player run is told what it plays in its own
  environment (`player_env`, `PLAYER_FIELDS`; contract in `docs/avatar-interface.md`): every field
  always set, empty when unknown; the cue on chunk 1 only; resume keeps the utterance id, replay
  gets a new one. The server knows no avatar vocabulary; the client validates cues. The client's
  `/cue` post never goes through a proxy (US-049: `build_opener(ProxyHandler({}))`, built per
  call); the server's model download keeps proxy support.
- **Newer server wins** (US-030): the client replaces only an older server (`_stale`), via `/quit`
  under `server.lock`. A quitting server drains, refuses new work with 503 (`Closed`), and exits.
  Every wait is bounded and nested: the server's `DRAIN_CAP` (100 s) sits under the client's
  `RETIRE_WAIT` (120 s), so the waiting client sees the exit rather than timing out. A refused
  request is retried once through `ensure_server()`.
- **Observe-only hooks** (US-006): a hook whose stdout or exit code Claude Code reads as a
  decision (`PermissionRequest`) prints nothing and exits 0 on every path: `cmd_hook` never
  prints, `main()` sends a hook's error to stderr, `bin/claude-speak` runs the interpreter without
  `exec` for `hook` and exits 0. Marker files hold a hash of the call, never the command.
- **One split per job** (US-006): urgent speech keeps its first sentence in its own chunk
  (`Job.first_alone`); every split goes through `Job.chunks()`, and the flag travels with a resume,
  a replay and a stored `Clip`, so chunk indexes always line up.

- **Turn from the transcript** (US-009): the current turn runs back from the tail to the last real
  prompt (`_is_user_prompt`), skipping sidechain and meta entries. A prompt whose previous user or
  assistant entry is a tool step was typed mid-turn and does not start it. Anything unknown (no
  prompt in the tail, a prompt at the top of a cut tail, an unreadable or malformed transcript)
  counts as a tool turn, so the reply is spoken. The tail read is shared (`_tail_lines`).

## Fork divergences from upstream code

Places where the fork rewrote upstream code instead of adding to it. Expect merge conflicts here
when pulling upstream; keep the fork's behaviour and re-apply upstream's change on top.

- `Speaker._run` in `scripts/server.py` (US-004): the consumer polls the clip queue every 50 ms,
  returns as soon as its job is cancelled, and a drain thread deletes the cancelled producer's
  leftover files. This lets a replay or newer reply start at once instead of waiting for the chunk
  being synthesised. Covered by `ReplayTest` in `tests/test_server.py`. US-005 added the
  preemption checks (`job.preempt`), the `played` count, the resume re-queue on the break path
  (also when the producer stopped early with nothing queued), and `_audio`'s stop-ahead on
  preempt and wait for a prefetch; covered by `LanesTest`.
- `Speaker.speak` and `Speaker._loop` in `scripts/server.py` (US-005): `speak` inserts by lane
  (`_enqueue`) instead of appending, drops a status line that would replace its session's question
  or reply, and preempts another session's lower-lane speech (`_preempt_for`, which also hands
  the next question's first chunk to a single `_prefetch` worker). `_loop` picks jobs
  through `_next`, which drops stale status lines.
- `split_chunks` and `CHUNK_CHARS` in `scripts/server.py` (US-005): chunks went from 250 to about
  80 characters, split at sentences and, inside long sentences, at commas and semicolons (no
  longer at colons); the packing loop moved into `_pack`. Covered by `SplitChunksTest`.
- `watch_idle` in `scripts/server.py` (US-030): replaces upstream's inline idle-watch thread in
  `main()`. It wakes on `/quit` and decides the exit under `state_lock`, setting
  `Speaker.closed`. It also waits for `/synth` replies in flight and enforces `DRAIN_CAP`. On
  exit, `main()` removes the socket only if it has the same inode (`remove_socket`). Covered by
  `WatchIdleTest` and `QuitTest`.
- `ensure_server` and `send_to_server` in `scripts/claude_speak.py` (US-030): health is checked
  twice (outside and inside `server.lock`), an older or quitting server is retired (`_retire`),
  the `server.log` handle is closed after `Popen`, and a 503 is retried once. Covered by
  `EnsureServerTest`.
- `Speaker._spawn`, `_run` and `_loop` in `scripts/server.py` (US-034): `_spawn` takes the
  player fields and passes `env=player_env(...)`, counting a run only after `Popen` succeeds;
  `_run`'s clip queue carries `(path, fields)`, and a player that fails to start drops the rest
  of the utterance; `_loop` logs any job error and goes on. Covered by `PlayerContractTest`.
- `split_chunks`, `Job`, `Clip`, `_resumed`, `replay` and `_remember` in `scripts/server.py`
  (US-006): `split_chunks(text, first_alone)`; `Job.chunks()` replaces the direct `split_chunks`
  calls in `_prefetch`, `_audio`, `_run` and `chunk_count`; `Job` and `Clip` carry `first_alone`.
  Covered by `SplitChunksTest`, `LanesTest` and `PlayerContractTest`.
- `bin/claude-speak` (US-006): picks the interpreter into an array; `hook` runs it without
  `exec` and exits 0, other commands still `exec`. Covered by `PermissionPromptTest`.
- `Server.__init__` in `scripts/server.py` (US-004): binds the socket under umask `0o177`, so only
  the user can connect even when it falls back to a shared `/tmp`.

## Anti-patterns

- A dependency in the client.
- Speaking our own skill replies (keep the `🔊`, `claude-speak:` and `No change.` prefixes).
- Settings outside the precedence chain (`load_settings`), or added to only some of its places:
  `SettingsDriftTest` (US-031) must pass. `config` parses with `parse_known_args`, so a skill flag
  the parser lacks is dropped silently; the test checks both directions.
- Large speech chunks: Kokoro synthesis can't be interrupted, so preempting speech waits for the
  chunk in flight and, over a reply, for the chunk playing (US-005: 250-char chunks meant a 15 s
  wait). Keep `CHUNK_CHARS` small.
- Unbounded or un-nested waits between the two processes: a quitting server with no drain cap
  could outlive every client wait (US-030 S5). Any new wait gets a cap that sits inside the wait
  of whoever is waiting on it.
- Request values going into an OS interface (environment, argv, file names) with only a NUL
  strip: JSON can carry a lone surrogate that `Popen` refuses with `UnicodeEncodeError`, and an
  exception in the playback thread silenced the server (US-034 S5). Encode to UTF-8 with
  `replace`, and never let one job's error leave `_loop`.
- A setting that changes how a job's text is split, computed again from something that can differ
  between copies of the job (its priority): a replay or resume then re-splits differently and
  plays a wrong or missing chunk (US-006 S7). Carry the flag on the job and on its stored clip.
- Writing a platform behaviour down as a reason before measuring it (US-006: "the dialog waits for
  the hook" was false). Probe Claude Code in tmux first.
- Writing transcript logic from fixtures alone (US-009 S4 and S7: two fixes missed real entry
  orders). Replay the change over the local transcripts in `~/.claude/projects/` first.
- Trusting latency numbers taken under load: check the load average first and record it with every
  measurement set (US-005: the same code measured 0.7-9.6 s at load 13-18).

## Decisions

Settled design decisions live as comments on the GitHub issues; read the thread before building.
