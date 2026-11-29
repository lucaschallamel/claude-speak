---
story_id: 'US-049'
story_type: 'user_story'
title: 'send_cue never uses a proxy; release 0.5.0'
epic: '3 Smarter speech'
priority: 'Medium'
story_points: 1
status: 'Done'
assignee: ''
author: 'Claude Code'
created: '2026-11-29'
last_modified: '2026-11-29'
---

> [!note]- Progress updates
>
> - **2026-11-29**: [S10_MERGE] Merged as PR #55 (ed0529d), CI 4/4 green; status Done, card DONE, ROADMAP ticked in the close PR. Release 0.5.0 is on main.
> - **2026-11-29**: [S9_CLOSE] AC1-AC5 met, each with its evidence; close docs committed; status stays In Progress until the merge (story Done, card DONE and the ROADMAP line flip in the close PR).
> - **2026-11-29**: [S8_CAPTURE] Dev journal written; memory bank updated (activeContext, progress, systemPatterns; US-006 block archived); ROADMAP shows 0.5.0 now and the rest of milestone 3 as 0.6.0; roadmap README notes local-only stories.
> - **2026-11-29**: [S3_EXECUTE] `send_cue` uses a no-proxy opener; cue tests patch `build_opener`; new real-server test failed before the fix and passes after; docs and 0.5.0 bump. 188 tests OK.
> - **2026-11-29**: [S1_KICKOFF] Scope and ACs reviewed (lightweight, 5 challenge entries, none open). Lucas: 0.5.0 ships now, rest of milestone 3 as 0.6.0; not security-sensitive. AC2 and AC5 refined.
> - **2026-11-29**: [S0_SELECT] Orca worktree and branch `lucaschallamel/US-049-send-cue-no-proxy` from main ed8d65b; pipeline initiated (lightweight); status In Progress.
> - **2026-11-29**: Card created, Ready (decided with Lucas in the agent-avatar session). Local card only: GitHub #52 was opened by mistake and closed with a pointer here.

# US-049: send_cue never uses a proxy; release 0.5.0

## Story Overview

`send_cue` posts `{"mood", "gesture"}` to `CLAUDE_SPEAK_AVATAR_URL/cue` through urllib's default opener, which honours `http_proxy`/`HTTP_PROXY`. The avatar runs on the same machine (`http://127.0.0.1:8765`). With a proxy set and no matching `no_proxy`, the cue goes to the proxy and is lost silently: the call is best effort with a 1 s timeout.

The same PR bumps the plugin to 0.5.0, so one release carries everything merged since 0.4.0: US-030, US-031, US-034, US-006, US-009 and this fix. Lucas updates the installed plugin only after agent-avatar US-003 is merged and deployed (agent-avatar decision, 2026-11-29).

## User Story

**As** a user behind an HTTP proxy, **I want** the avatar cue to go straight to the local avatar, **so that** cues with nothing to say still reach the face.

## Acceptance Criteria

- [x] **AC1**: `send_cue` never uses a proxy (`urllib.request.build_opener(urllib.request.ProxyHandler({}))`, as agent-avatar's `avatar-play` does). The opener is built when `send_cue` runs, not at import, so hooks still start fast. *Met*: `scripts/claude_speak.py:696` after merging main (`:635` at commit 257ccf4).
- [x] **AC2**: A test with `http_proxy` and `HTTP_PROXY` set to a dead address and `no_proxy` cleared shows the cue still reaches a real local test server on `127.0.0.1`, with nothing mocked. The existing cue tests patch what `send_cue` now calls, so their "nothing sent" checks stay meaningful. *Met*: `CueTest.test_cue_bypasses_a_proxy` (`tests/test_client.py:119`) fails on the old code and on a simulated revert; the mocked tests patch `OpenerDirector.open` (`:89`, `:96`, `:550`), which every opener goes through.
- [x] **AC3**: The model download keeps its proxy support (unchanged code path; existing tests stay green). *Met*: `scripts/server.py:159` untouched (`git diff main -- scripts/server.py` empty); 188 tests OK.
- [x] **AC4**: `.claude-plugin/plugin.json` goes from 0.4.0 to 0.5.0. *Met*: `.claude-plugin/plugin.json:3`.
- [x] **AC5**: README and `docs/avatar-interface.md` say that the `/cue` post ignores proxy settings. *Met*: `README.md:212-214`, `docs/avatar-interface.md:23-25`.

Out of scope: proxy handling anywhere else.

## Notes

- **Release numbering (Lucas, 2026-11-29, S1)**: 0.5.0 ships now with US-030, US-031, US-034, US-006 and US-049. The rest of milestone 3 (Smarter speech) ships as 0.6.0; ROADMAP and the memory bank are updated at S8. US-009 merged to main before this story (PR #53), so it ships in 0.5.0 too; main was merged into the branch at S9.
- **Security (Lucas, 2026-11-29, S1)**: not security-sensitive. S5 records "trust boundary touched, not security-sensitive".
- A remote avatar reachable only through a proxy is out of scope: the avatar is local by design.

- US-009 runs in parallel in its own Orca worktree; whichever PR merges second rebases. Tell the US-009 session through Orca mail when the bump lands.
- The existing `send_cue` tests patch `urllib.request.urlopen`; they move to the opener.

## Related

- [US-034](US-034-avatar-integration-contract.md): the avatar contract (`/cue` is for cues with nothing to say).
- agent-avatar US-003: cues on the player run.
