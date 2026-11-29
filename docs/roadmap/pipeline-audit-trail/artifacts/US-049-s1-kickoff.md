# US-049 S1 Kickoff: send_cue never uses a proxy; release 0.5.0

**Date**: 2026-11-29 | **Profile**: lightweight | **Story**:
[US-049](../../backlog/US-049-send-cue-never-uses-a-proxy.md) (local card only)

**Purpose**: S1 review of US-049 (scope, ACs, feasibility, risks) and the input to the S2 plan.
**Audience**: Lucas and the agent running the pipeline.
**Related**: [US-034 S1 kickoff](US-034-s1-kickoff.md) (the `/cue` contract),
`docs/avatar-interface.md`.

## Findings from the code

- **One proxy-honouring call in the client.** `send_cue` (`scripts/claude_speak.py:623`) is the
  only `urlopen` in the client. `send_to_server` talks HTTP over the Unix socket through
  `http.client` and never sees a proxy.
- **The bug is real on Linux.** `urllib.request.urlopen` uses the default opener, whose
  `ProxyHandler` reads `http_proxy`/`HTTP_PROXY`. `127.0.0.1` is bypassed only when `no_proxy`
  lists it; urllib does not skip loopback on its own. The cue then goes to the proxy, and the
  `OSError` is swallowed (best effort, 1 s timeout).
- **The server's model download** (`scripts/server.py:159`) uses `urlopen` too and must keep
  proxy support (AC3). It is a separate process and file, so changing `send_cue` cannot reach it.
- **Tests that patch `urlopen`.** `CueTest` (`tests/test_client.py:84`, `:90`) and the worker cue
  tests (`tests/test_client.py:385`-`410`) patch `cs.urllib.request.urlopen`. After the change,
  the "nothing sent" tests would still pass for the wrong reason (the patched function is no
  longer called). They must patch what `send_cue` calls now.
- **Version.** Only `.claude-plugin/plugin.json` carries the version (`0.4.0`); `marketplace.json`
  has none. README already says the server handoff arrives with 0.5.0 (`README.md:244`).

## Decisions

1. **Release numbering (Lucas, 2026-11-29, via AskUserQuestion).** 0.5.0 ships now and carries
   US-030, US-031, US-034, US-006 and US-049. The rest of milestone 3 (Smarter speech) ships as
   0.6.0. ROADMAP and the memory bank are updated at S8.
2. **Security sensitivity (Lucas, 2026-11-29).** Not security-sensitive. S5 records
   `trust boundary touched, not security-sensitive`: the change stops a best-effort POST of two
   validated words from going through a proxy; nothing new is sent or read.
3. **Opener built per call (agent, open to challenge at S2).** `send_cue` builds the no-proxy
   opener when it runs, not at import. Hooks must start fast, and cues with no speech are rare.

## Challenge Log

**Story**: US-049 | **Profile**: lightweight | **Entries**: 5

| #   | Aspect               | Challenge                                                                                                     | Disposition                                                                                                                         | Status   |
| --- | -------------------- | ------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- | -------- |
| 1   | Scope stress-test    | A user could point `CLAUDE_SPEAK_AVATAR_URL` at a remote avatar that is only reachable through a proxy.        | The avatar is local by design (`127.0.0.1:8765`). Out of scope; README and `docs/avatar-interface.md` say `/cue` ignores proxies.   | resolved |
| 2   | AC testability       | The existing "nothing sent" tests patch `urlopen`; after the change they pass even if a cue is sent.           | Tests patch the opener `send_cue` uses. AC2's test uses a real `127.0.0.1` server and a dead `http_proxy`, with no mock.             | resolved |
| 3   | Risk surfacing       | The roadmap says 0.5.0 ships at the end of milestone 3, with seven stories still open.                         | Lucas: 0.5.0 now, the rest of milestone 3 as 0.6.0. ROADMAP and memory bank updated at S8.                                         | resolved |
| 4   | Dependency freshness | US-009 runs in parallel and may also touch `plugin.json` or the same tests.                                    | Whichever PR merges second rebases (story Notes). Tell the US-009 session through Orca mail when the bump lands.                    | resolved |
| 5   | Risk surfacing       | The bump to 0.5.0 retires running 0.4.0 servers; those cannot `/quit`.                                        | Known and documented (`README.md:244`); the 0.5.0 update block keeps `pkill` once (US-030 decision). No code change in this story. | resolved |

No entry is open.

## Implementation outline (refined at S2)

- [x] `send_cue`: replace `urllib.request.urlopen(req, timeout=1)` with
      `urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=1)`.
- [x] Tests: move the four cue tests from patching `urlopen` to patching the opener; add the
      AC2 test (real local server, `http_proxy`/`HTTP_PROXY` set to a dead address, `no_proxy`
      cleared).
- [x] Docs: one line each in README and `docs/avatar-interface.md` that `/cue` ignores proxies.
- [x] `plugin.json` 0.4.0 to 0.5.0.
- [x] Full suite green (`python3 -m unittest discover tests`).

**Effort**: under an hour; 1 point holds.

**Last updated**: 2026-11-29, Claude Code.
