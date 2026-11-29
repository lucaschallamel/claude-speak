---
story_id: 'US-007'
story_type: 'user_story'
title: 'Pronounce code identifiers and paths as words'
epic: '4 Session control'
priority: 'High'
story_points: 2
status: 'Ready'
assignee: ''
author: 'Claude Code'
created: '2026-11-07'
last_modified: '2026-11-29'
github_issue: 7
---

> [!note]- Progress updates
>
> - **2026-11-29**: Groomed: code-shaped tokens anywhere, paths as file and folder, a manual listening check at S6; ACs and requirements rewritten; 2 points kept; status Ready.
> - **2026-11-16**: Backlog review: Kept, trimmed. Priority High.
> - **2026-11-14**: Story file created from GitHub issue #7 (filed 2026-11-07); status Draft.

# US-007: Pronounce code identifiers and paths as words

> GitHub issue [#7](https://github.com/lucaschallamel/claude-speak/issues/7) is the tracker and discussion; this file is the spec. Keep both in step: status changes here, decisions also as issue comments.

## Story Overview

As Lucas, I want code identifiers and paths read as words, so that a spoken line like "updated claude_speak.py" doesn't come out garbled.

Short replies, status lines, questions and permission prompts skip the summarizer, so raw identifiers reach Kokoro as they are.

## Acceptance Criteria

- [ ] **AC1**: Snake and screaming case are read as words: `claude_speak` becomes "claude speak", `CLAUDE_SPEAK_PLAYER` becomes "claude speak player".
- [ ] **AC2**: camelCase and PascalCase are split at a lower-to-upper change: `fooBar` becomes "foo bar", `maybeInterject` becomes "maybe interject". "GitHub" becoming "Git Hub" is accepted.
- [ ] **AC3**: A file name says its dot: `claude_speak.py` becomes "claude speak dot py".
- [ ] **AC4**: A path keeps its last two segments: `scripts/claude_speak.py` becomes "claude speak dot py in scripts", and `src/a/b.ts` becomes "b dot ts in a".
- [ ] **AC5**: Prose is unchanged: plain words, "e.g." and "i.e.", version numbers such as 0.5.0 and v0.5.0, numbers with decimals, sentence ends, and "a link" (URLs are already replaced earlier in `speakable()`).
- [ ] **AC6**: Unit tests cover every rule above and the prose that must not change.
- [ ] **AC7**: A manual listening check at S6: a short list of sample lines (a status line, a short reply and a permission prompt, each with identifiers and paths) is spoken through `claude-speak say` with a dev data dir. The result is recorded in the pipeline evidence.

## Technical Requirements

- A pure `pronounce(text)` step, called in `speakable()` after the backticks are removed and the URLs replaced, so every spoken path gets it: summaries, full replies, rephrasings, `say`, questions and permission prompts.
- Code-shaped tokens only: a token with an underscore, a slash path, a `name.ext` file name (a letter-led extension, so 0.5.0 never matches), or an internal lower-to-upper case change. Other tokens pass through untouched.
- The existing `mcp__<server>__<tool>` handling for permission prompts keeps working; a test checks it.
- No user lexicon (cut at the backlog review). "English only" is met as it stands: all speech is English and there is no language switch (French replies are parked in US-010).

## Out of scope

- A user `lexicon.json`.
- Spelling out acronyms or reading symbols inside code blocks (code blocks stay "(code block)").

Effort: S. Could go upstream: yes. Profile: standard (runtime code).

## Grooming decisions (2026-11-29)

- Rewrite code-shaped tokens anywhere in the spoken text, not only former backtick spans.
- A path is spoken as its file and folder (last two segments).
- Real speech is checked by listening at S6; unit tests cover the rules.

## Backlog review (2026-11-16)

- English only: `pronounce()` acts only on English speech.
- No user `lexicon.json`: nobody will maintain it.
- The "leave URLs alone" rule is already met: `speakable()` replaces URLs with "a link".
- Add an AC for real speech, including short replies under `SUMMARY_THRESHOLD` and status lines, which skip the summarizer.
