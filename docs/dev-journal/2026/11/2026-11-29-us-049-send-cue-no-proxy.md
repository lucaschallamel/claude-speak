---
entry_date: 2026-11-29
author: 'Lucas Challamel'
focus_area: 'US-049: send_cue never uses a proxy; release 0.5.0'
status: completed
session_duration: 'one session, 2026-11-29'
tags: [us-049, avatar, cue, proxy, urllib, release, version-bump, cu-pipe, fresh-review, ponytail-review]
version: '1.0.0'
last_updated: '2026-11-29'
maintained_by: 'Lucas Challamel'
---

**Session summary**: US-049 sends the client's `/cue` post straight to the avatar, never through a
proxy, and bumps the plugin to 0.5.0, so the release carries US-030, US-031, US-034, US-006,
US-009 and this fix.

## Why (High-Level Context)

`send_cue` (`scripts/claude_speak.py`) posts `{"mood","gesture"}` to `CLAUDE_SPEAK_AVATAR_URL/cue`
for a cue with nothing to say. It used `urllib.request.urlopen`, whose default opener honours
`http_proxy`/`HTTP_PROXY` and, on macOS, the system proxy settings. urllib does not bypass loopback
on its own, so on a machine with a proxy set and no `no_proxy` entry the cue went to the proxy, and
the best-effort `except OSError` swallowed the failure. The avatar sat still and nothing said why.
Story: [US-049](../../../roadmap/backlog/US-049-send-cue-never-uses-a-proxy.md), local card only
(no GitHub issue).

**Session objectives**:

- The cue never goes through a proxy (AC1), proven by a test with a real local server and a dead
  proxy (AC2).
- The server's model download keeps proxy support (AC3).
- Bump `plugin.json` to 0.5.0 (AC4) and document the behaviour (AC5).

## How (The Journey)

### S1: release numbering

The roadmap had 0.5.0 at the end of milestone 3, with seven stories still open. Lucas chose to ship
0.5.0 now with everything merged since 0.4.0 and to release the rest of milestone 3 as 0.6.0. He
also ruled the story not security-sensitive: it stops a POST of two validated words from taking a
detour. A remote avatar reachable only through a proxy is out of scope; the docs say so.

### S3: one line and a real-server test

The fix is `urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=1)`,
built per call rather than at import, because hooks must start fast and a cue with no speech is
rare (S2 alternatives B to D rejected: module-level opener, raw `http.client`, editing `no_proxy`).
The new test `CueTest.test_cue_bypasses_a_proxy` starts an `HTTPServer` on `127.0.0.1:0`, sets
`http_proxy` and `HTTP_PROXY` to `http://127.0.0.1:1` (refused at once), removes `no_proxy`, and
checks the server received the cue. A red check showed it failing on the old code and passing on
the new.

### What the reviews changed

- **S4 (fresh reviewer)**: the "nothing sent" tests patched `build_opener`, so a revert to
  `urlopen` would still pass them. They now patch `urllib.request.OpenerDirector.open`, which every
  opener goes through (1e03d25). An in-memory revert check confirmed the suite now fails on a
  revert.
- **Ponytail review**: a system-proxy test added at S4 was redundant; macOS system settings reach
  urllib through the same `ProxyHandler` that `ProxyHandler({})` replaces. Removed (f338548).
- **S5**: a running 0.4.0 server cannot `/quit`, so cues and the new server features arrive only
  after it is gone. The README's `pkill` line already covers this; its pattern was checked against
  the live installed 0.4.0 server (two matching processes, no dev data dirs).
- **S7**: the story overview listed only three of the five stories in 0.5.0; fixed after checking
  `git log 85694da..main`. An as-built note on the S2 plan records where the result differs from
  the plan.

### Principle codes

- **[SF]** one line in `send_cue`, no new helper or setting.
- **[TST]** one real-socket test that fails on a revert, rather than more mocks.
- **[SCP]** `scripts/server.py` untouched; only the five planned files changed.

## Final State & Next Steps

- **Tests**: 188 pass on the branch, 210 after merging main (US-009, PR #53, merged first); ruff
  0.15.4 clean.
- **Diff**: one line plus a comment in `claude_speak.py`, one new test and an `avatar()` helper in
  `tests/test_client.py`, one sentence each in README and `docs/avatar-interface.md`, version 0.5.0.
- **Accepted gaps**: a remote avatar behind a proxy loses cues (documented); `claude plugin
  validate .` still fails on the reserved name (#48, same on `main`).
- **Next**: S10 PR, then the close PR. US-009 merged first, so the planned message to its session
  is moot. Lucas updates the installed plugin only after agent-avatar US-003 is deployed, and runs
  the `pkill` line once.

## Reflection

- **What went well**: the red check before the fix proved the test catches the bug; the fresh S4
  reviewer found that the mocked tests could not see a revert.
- **What could improve**: the S2 plan chose the patch target without asking whether a revert would
  pass the mocked tests. For a fix whose bug is "the wrong code path is taken", patch the shared
  layer every path goes through.
- **Learned**: urllib's `urlopen` and a custom opener share nothing but `OpenerDirector`; mock there
  when the test must notice which opener is used.
