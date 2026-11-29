# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Claude Code plugin that speaks a short summary of each Claude reply using Kokoro-82M, a local TTS model. This repo is the `lucaschallamel/claude-speak` fork of `kyleoliveiro/claude-speak`. The fork adds 20-word one-sentence summaries, spoken `AskUserQuestion` prompts, mid-turn interjections and `[mood gesture]` avatar cues. The "Fork additions" section at the end of `README.md` lists them. Keep fork changes small so upstream merges stay easy.

## Commands

No build step or linter config. Tests are stdlib `unittest` and need no model, audio or network. `server.py`'s numpy and kokoro_onnx are stubbed when not installed. CI (`.github/workflows/tests.yml`) runs them on Linux and macOS.

```bash
python3 -m unittest discover tests                                   # all tests
python3 -m unittest tests.test_client.SpeakableTest.test_links_and_urls   # one test
claude --plugin-dir .            # run Claude Code with this working copy as the plugin (see below)
claude plugin validate .         # check .claude-plugin/ manifests
CLAUDE_SPEAK_DATA=/tmp/claude-speak ./bin/claude-speak say "hello"   # test the voice directly
./bin/claude-speak status        # server, player and settings
./bin/claude-speak stop
tests/manual/handoff.sh          # server version handoff on real audio (manual, not in CI)
# simulate a hook event:
echo '{"hook_event_name":"Stop","session_id":"x","transcript_path":"/path/to.jsonl","cwd":"'"$PWD"'"}' \
  | CLAUDE_SPEAK_DATA=/tmp/claude-speak ./bin/claude-speak hook
```

Give dev runs their own `CLAUDE_SPEAK_DATA`: the server socket is keyed by the data dir, and a working copy with a higher `version` than the installed plugin would otherwise retire the installed server, so every other session would speak through the dev code. Under `claude --plugin-dir .`, Claude Code sets `CLAUDE_PLUGIN_DATA` to `~/.claude/plugins/data/claude-speak-inline/`, which wins over `CLAUDE_SPEAK_DATA`. So a dev session already has its own data dir and server, and its first run downloads the model there. The installed plugin's hooks still run in that session too. To turn them off, pass `--settings` with `"enabledPlugins": {"claude-speak@claude-speak": false}`. User settings may set `CLAUDE_SPEAK_PLAYER` (an avatar player); override it in the same `--settings` `env` for a silent run.

Errors from detached runs go to `claude-speak.log` in the data dir; the server writes `server.log`. Installed data dir: `~/.claude/plugins/data/claude-speak-claude-speak/`.

## Project memory and backlog (COPPER)

- Read the six files in `memory-bank/` at session start. Update `activeContext.md` and `progress.md` when work lands.
- Roadmap: `docs/ROADMAP.md`. Story specs: `docs/roadmap/backlog/`, one file per GitHub issue, numbered by the issue (`US-004` = #4). Board: `docs/roadmap/KANBAN.md`. Keep issue, story file and card in step.
- Session notes: `docs/dev-journal/YYYY/MM/`.
- COPPER rules: `.claude/rules/cu/`, managed by `cu-rules`. Only `00-the-user.rules.md` is edited by hand.
- PRs and issues: always pass `--repo lucaschallamel/claude-speak`, because `gh` defaults to upstream in this fork.

## Architecture

Two processes:

- **Client** `scripts/claude_speak.py`: **stdlib only**. Hooks must start fast, so never add a dependency here. `bin/claude-speak` runs it with `python3`, or with `uv` as a fallback. It holds every subcommand: `hook`, `speak`, `rephrase`, `auto`, `config`, `say`, `stop`, `again`, `status`, `setup` and internal `_worker`.
- **Server** `scripts/server.py`: a PEP 723 inline-deps script (`kokoro-onnx`, `numpy`) run with `uv run --script`. It keeps the model loaded and serves HTTP on a Unix socket in the data dir (`/health`, `/speak`, `/warm`, `/synth`, `/stop`, `/replay`, `/quit`). It downloads the model on first start, then plays chunk by chunk through `pw-play`/`paplay`/`aplay`/`afplay`. Speech is queued per session: a newer `/speak` from the same session replaces the older one. `/speak` takes `priority` (`urgent` for questions and permission prompts, `normal` for replies, `low` for status lines; set per hook event by the client) and `at`, the hook time. Lanes play in that order, after any replay. Another session's higher lane cuts a status line at once and a reply at its next chunk; the reply stops synthesising ahead, the waiting job's first chunk is made meanwhile (`_prefetch`), and the reply resumes from its first unplayed chunk. A status line not started 5 s after `at` is dropped (`STALE_LOW`, in both client and server). `split_chunks` cuts all speech into chunks of about `CHUNK_CHARS` (80): sentences, long ones split at commas and semicolons. Urgent speech keeps its first sentence in a chunk of its own (`Job.first_alone`, carried by a resume, a replay and a stored clip), so a question or permission prompt starts sooner; every split of a job goes through `Job.chunks()`, so its chunks always line up. Keep chunks small: Kokoro synthesis can't be interrupted, so preempting speech waits for the chunk in flight, and over a reply for the chunk playing. The server exits after `CLAUDE_SPEAK_IDLE_TIMEOUT` idle seconds (`watch_idle`). `ensure_server()` in the client starts it on demand. Both processes read `version` from `.claude-plugin/plugin.json`; `/health` reports the server's. When the server is older than the client (`_stale`; never for the same or a newer version, so two sessions on two versions don't fight), `ensure_server()` posts `/quit` under `server.lock` and waits up to `RETIRE_WAIT` (120 s) for it to go (two failed health checks in a row; an overrun leaves `retire-overran` in the data dir so queued workers don't each wait again). A server already quitting is waited for the same way, whatever its version. `say` and `setup` print a waiting line to a terminal meanwhile. `/quit` calls `Speaker.close()`: the server finishes its queue and any `/synth` reply in flight, answers new `/speak`, `/replay`, `/warm` and `/synth` with 503 (`Closed`), then exits; past `DRAIN_CAP` (100 s, below `RETIRE_WAIT`) it stops its speech and exits anyway, so a hung player can't keep it alive. On exit the server removes the socket only if it is still its own (same inode). On an idle exit `watch_idle` sets `Speaker.closed` under `state_lock`, so speech racing the exit is refused, never accepted and lost; `/health` reports `quitting` in both cases. `send_to_server` and `say --out` retry a 503 once, through `ensure_server()`, which waits for the quitting server and starts a new one. A server that refuses `/quit` (before 0.5.0), or a stale one when `uv` is missing, is used as it is.

Hook flow (`hooks/hooks.json`, all routed to `claude-speak hook`, dispatched on `hook_event_name` in `cmd_hook`):

- `SessionStart` only records the session's transcript path, so skills can find it later.
- `Stop` takes the reply from `last_assistant_message`, or from the transcript tail. It hands the text to `spawn_worker()`, a detached `_worker` process, so the hook returns in about 50 ms. A bare acknowledgement (`is_trivial`: at most `TRIVIAL_MAX_CHARS`, words in `TRIVIAL_REPLIES`) is dropped before that when the turn called no tool (`turn_used_tool`, the transcript tail back to the last real prompt; a prompt typed while Claude worked follows a tool step, past entries that are neither user nor assistant, and does not start the turn; no prompt in the tail, a prompt at the top of a cut tail, or an unreadable or malformed transcript counts as a tool turn).
- `PreToolUse` (`AskUserQuestion`) speaks the question, because `Stop` does not fire until the user answers.
- `PermissionRequest` (`*`) speaks a permission prompt (`permission_text`: the tool, and Bash's `description`, never the command) with the `[fear handup]` cue, urgent and with no summary call. It fires about 10 ms before the dialog; `Notification` (`permission_prompt`) comes 6 s later with no tool name, so it is not used. `AskUserQuestion` also raises `PermissionRequest` and is skipped there. It leaves a `perm-<session>` marker holding a hash of the call; when `PostToolUse` arrives for that same call (the prompt was approved), the hook hushes the session (`hush_session`), so a late "...Approve?" is not heard. A new prompt clears the marker too.
- `PostToolUse` (`*`) calls `maybe_interject`: it speaks the latest mid-turn status line, at most every `INTERJECT_GAP` seconds.
- The worker calls `prepare()`. Replies longer than `SUMMARY_THRESHOLD` are summarized by `_ask_claude()`, a nested `claude -p` with no tools, no MCP and no thinking. The summary is cached per session for 7 days. A leading `[mood gesture]` cue is stripped and sent in the `/speak` body with the rest; only a cue with no text is posted to `CLAUDE_SPEAK_AVATAR_URL/cue`.
- Each player run gets its own environment (`player_env` in `server.py`): the server's without its `CLAUDE_SPEAK_*` variables, plus `PLAYER_FIELDS` (kind, utterance id, chunk i/n, session, mood and gesture on chunk 1 only, persona, the chunk text, lead-in in ms). A resume keeps the utterance id; a replay gets a new one. Contract: `docs/avatar-interface.md`; `PlayerContractTest` runs a real fake player.

Invariants that are easy to break:

- **Observe-only hooks:** Claude Code reads a hook's stdout, and a `PermissionRequest` hook that prints a decision approves or denies the tool. Exit 2 is documented as a denial too, though 2.1.332 did not deny in a live test. Claude Code shows the dialog at once and runs the hook alongside it; a decision printed within the hook's timeout (2 s) still settles the request, one after it is ignored. `cmd_hook` never prints, `main()` sends a hook's error to stderr, and `bin/claude-speak` exits 0 for `hook` whatever the interpreter returns (no `exec` there). `PermissionPromptTest` checks all three in separate processes. After a Claude Code upgrade, recheck by hand that `PermissionRequest` still fires before the dialog and that a prompt is still spoken (the `claude --plugin-dir .` run above); the hook stays harmless whatever the semantics, but the voice could go quiet.
- **Recursion guard:** `_ask_claude` sets `CLAUDE_SPEAK_NESTED=1`, and `cmd_hook` returns at once when it sees it. Headless runs (`CLAUDE_CODE_ENTRYPOINT=sdk*`) are skipped unless `CLAUDE_SPEAK_HEADLESS=1`.
- **No double speech:** `/speak` writes a `skip-<session>` marker, so the next `Stop` does not speak the skill's reply again. `is_own_reply()` filters replies that start with `🔊`, `claude-speak:` or `No change.`. Skill replies must keep those prefixes.
- **Settings precedence** (`load_settings`): `DEFAULTS`, then `options.json`, then `CLAUDE_PLUGIN_OPTION_*` env, then `overrides.json`, then explicit flags. Skills do not receive `CLAUDE_PLUGIN_OPTION_*`, so hooks copy them into `options.json` (`save_options`). Only keys in `OVERRIDABLE` go into `overrides.json`. A new setting must be added to `DEFAULTS`, `userConfig` in `.claude-plugin/plugin.json` and, if user-toggleable, `OVERRIDABLE` and the `speak-settings` skill. `SettingsDriftTest` (`tests/test_client.py`) fails when a key is in only one of `DEFAULTS` and `userConfig`, when a default differs between them, when an `OVERRIDABLE` key has no flag in the `config` parser or on a `claude-speak config` line of the skill, or when the skill passes a flag the parser lacks (`parse_known_args` would drop it silently). It cannot tell that a new key should be in `OVERRIDABLE`, and it does not check how `cmd_config` handles a flag, nor the per-call flags of `with_voice()`.

Skills (`skills/*/SKILL.md`) are thin. Most run the CLI through a `` !`…` `` preprocessor line and only echo its status line. They use `disable-model-invocation: true` and an `allowed-tools` limited to `Bash(${CLAUDE_PLUGIN_ROOT}/bin/claude-speak *)`.

Summary wording is set by `SUMMARY_PROMPT` and `REPHRASE_PROMPT` near the top of `claude_speak.py`. The allowed avatar cue values are `AVATAR_MOODS` and `AVATAR_GESTURES`.

Release: bump `version` in `.claude-plugin/plugin.json`.

`assets/` holds generators for the README header, banner and promo video (`make_*.py`). They are not part of the runtime.
