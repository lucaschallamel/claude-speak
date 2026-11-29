---
story_id: 'US-047'
story_type: 'user_story'
title: 'Speak MCP elicitation and agent-needs-input notifications'
epic: '4 Session control'
priority: 'Medium'
story_points: 1
status: 'Draft'
assignee: ''
author: 'Claude Code'
created: '2026-11-28'
last_modified: '2026-11-28'
github_issue: 47
---

> [!note]- Progress updates
>
> - **2026-11-28**: Story file created from GitHub issue #47, split from US-006 at its S1 kickoff; status Draft.

# US-047: Speak MCP elicitation and agent-needs-input notifications

> GitHub issue [#47](https://github.com/lucaschallamel/claude-speak/issues/47) is the tracker and discussion; this file is the spec. Keep both in step.

## Story Overview

The `Notification` hook also reports `elicitation_dialog` (an MCP server asks the user for input) and `agent_needs_input`. Speak them aloud so hands-free use doesn't stall there either.

US-006 speaks permission prompts through an observe-only `PermissionRequest` hook. It left these two types out because they could not be triggered and measured at its kickoff.

## Acceptance Criteria

- [ ] **AC1**: An `elicitation_dialog` or `agent_needs_input` notification is spoken at the urgent priority.
- [ ] **AC2**: `permission_prompt` notifications are never spoken (US-006 covers them).
- [ ] **AC3**: Nothing is spoken when the session is headless.

## Check first

Trigger each type on a real session and record its payload and delay. Measured in US-006 for `permission_prompt` (Claude Code 2.1.332): `Notification` arrives 6.0 s after the dialog, with a generic `message`, and is not fired if the prompt is answered sooner.

## Related

- [US-006](US-006-speak-permission-prompts-and-alert-the.md): permission prompts.
