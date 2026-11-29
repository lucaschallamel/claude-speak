# US-049 S2 Plan: send_cue never uses a proxy; release 0.5.0

**Date**: 2026-11-29 | **Profile**: lightweight | **Story**:
[US-049](../../backlog/US-049-send-cue-never-uses-a-proxy.md)

**Purpose**: how S3 delivers AC1 to AC5, the options weighed, and what could go wrong.
**Audience**: Lucas, the agent running the pipeline, the S4 and S5 reviewers.
**Related**: [S1 kickoff](US-049-s1-kickoff.md).

## Approach

1. **Code (AC1).** In `send_cue` (`scripts/claude_speak.py`), replace
   `urllib.request.urlopen(req, timeout=1).close()` with
   `urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=1).close()`,
   plus a one-line comment on why (the avatar is local; a proxy would swallow the cue). The
   `except OSError: pass` stays: the call is still best effort.
2. **Existing tests (AC2, second sentence).** The five places that patch
   `cs.urllib.request.urlopen` for cues (`CueTest` two tests, `LanesTest.cued` and its three
   callers) patch `cs.urllib.request.build_opener` instead. "Nothing sent" becomes
   `build_opener.assert_not_called()`; the cue-only test reads the request from
   `build_opener.return_value.open.call_args.args[0]`.
3. **New test (AC2).** `CueTest.test_cue_bypasses_a_proxy`: a real `http.server.HTTPServer` on
   `127.0.0.1`, port 0, in a thread; its handler records the path and body and answers 204.
   Environment: `CLAUDE_SPEAK_AVATAR_URL` set to the server, `http_proxy` and `HTTP_PROXY` set to
   `http://127.0.0.1:1` (refused at once), `no_proxy` and `NO_PROXY` removed. Call
   `send_cue("happy", "thumbup")`; assert the server got `POST /cue` with
   `{"mood": "happy", "gesture": "thumbup"}`. Shut the server down and close it in `finally`/
   `addCleanup`.
4. **Red check.** Before the code change, run the new test and record that it fails (the cue goes
   to the dead proxy). Then apply step 1 and record that it passes. This proves the test catches
   the bug.
5. **Docs (AC5).** One sentence each in `README.md` (avatar section, near line 211) and
   `docs/avatar-interface.md` (the `/cue` item, line 21): the post goes straight to the URL and
   ignores `http_proxy`/`HTTPS_PROXY`.
6. **Version (AC4).** `.claude-plugin/plugin.json`: `0.4.0` to `0.5.0`.
7. **AC3.** No change to `scripts/server.py`. Full suite green proves the download path is
   untouched (`git diff main -- scripts/server.py` empty).
8. **Gate.** `python3 -m unittest discover tests` green; `claude plugin validate .` passes.

## Alternatives considered

| Option                                                                    | Verdict                                                                                                                       |
| ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| A. Build the no-proxy opener per call in `send_cue` (chosen)              | One line. Cost only on a cue with no speech, which is rare. Same idiom as agent-avatar's `avatar-play`.                        |
| B. Module-level `_DIRECT = build_opener(ProxyHandler({}))`                | Runs on every hook start, including the ones that never cue. Hooks must start fast. Rejected.                                 |
| C. `http.client.HTTPConnection` with the parsed URL                       | No proxy logic at all, but needs URL parsing, HTTP vs HTTPS and port handling. More code for the same result. Rejected.       |
| D. Add `127.0.0.1,localhost` to `no_proxy` in the client's environment    | Mutates the process environment and leaks into children (`claude -p`, the server). Misses a LAN avatar address. Rejected.     |

## What could go wrong

| Risk                                                                                        | Mitigation                                                                                                   |
| ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| The new test passes without the fix (for example a host with `no_proxy` already set).      | The test clears `no_proxy`/`NO_PROXY`; the red check (step 4) proves it fails without the fix.             |
| macOS CI reads system proxy settings, not only the environment.                             | urllib reads the environment first and uses it when set; `ProxyHandler({})` ignores both sources.           |
| The test hangs on a socket.                                                                 | Server thread is a daemon; `send_cue` has a 1 s timeout; port 1 refuses at once; shutdown in cleanup.        |
| Patching `build_opener` hides a revert to `urlopen` in the mocked tests.                    | The real-server test (step 3) fails on such a revert.                                                        |
| US-009 bumps or edits the same files in parallel.                                           | Whichever merges second rebases; tell the US-009 session through Orca mail when the bump lands.              |
| Users with a remote avatar behind a proxy lose cues.                                        | Out of scope (S1); AC5 documents the behaviour.                                                              |

## Deviation rule

If S3 needs anything beyond `scripts/claude_speak.py`, `tests/test_client.py`, `README.md`,
`docs/avatar-interface.md` and `.claude-plugin/plugin.json`, stop and record the deviation.

## As built (recorded at S7)

The plan above is kept as written. S3 to S5 changed it in three places, all inside the deviation
rule's file list:

1. **Patch target (step 2).** The mocked tests patch `urllib.request.OpenerDirector.open`, not
   `build_opener`. The S4 review found that patching `build_opener` misses a revert to `urlopen`
   in the "nothing sent" tests, because `urlopen` uses a different opener. Patching
   `OpenerDirector.open` catches every opener (commit 1e03d25).
2. **Docs wording (step 5).** The README and `docs/avatar-interface.md` say the post ignores
   `http_proxy`, the other proxy variables and macOS system proxy settings. `ProxyHandler({})`
   ignores all of them, so the docs name them all, not only `http_proxy`/`HTTPS_PROXY`.
3. **Gate (step 8).** `claude plugin validate .` exits 1 because the name `claude-speak` is
   reserved. It fails the same way on `main`, so it is not caused by this story, and renaming the
   plugin is a separate decision. The gate that ran instead: unit tests, pinned ruff and the
   manifest JSON check (S6).

A system-proxy test was added at S4 and removed after the ponytail review as redundant: urllib's
system-proxy lookup goes through the same `ProxyHandler` that `ProxyHandler({})` replaces
(commit f338548).

**Last updated**: 2026-11-29, Claude Code.
