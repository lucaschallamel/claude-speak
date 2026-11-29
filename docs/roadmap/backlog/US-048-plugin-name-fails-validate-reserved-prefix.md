---
story_id: 'US-048'
story_type: 'user_story'
title: 'Plugin name "claude-speak" fails claude plugin validate (reserved prefix)'
epic: 'Parked'
priority: 'Low'
story_points: 2
status: 'Cancelled'
assignee: ''
author: 'Claude Code'
created: '2026-11-29'
last_modified: '2026-11-29'
github_issue: 48
---

> [!note]- Progress updates
>
> - **2026-11-29**: Cancelled (Lucas): the name `claude-speak` stays by the decision of 2026-11-20; issue #48 closed as not planned.
> - **2026-11-29**: Story file created from GitHub issue #48, found at the S6 quality gate of US-006; status Draft.

# US-048: Plugin name "claude-speak" fails claude plugin validate (reserved prefix)

> GitHub issue [#48](https://github.com/lucaschallamel/claude-speak/issues/48) is the tracker and discussion; this file is the spec. Keep both in step.

## Story Overview

`claude plugin validate .` fails on `main` with Claude Code 2.1.332: third-party plugin names may not start with `claude-`, and the check reports it for `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. Local installs and `claude --plugin-dir .` still work. The check blocks a submission to the plugin directory and fails the validate command listed in CLAUDE.md.

The name comes from upstream (kyleoliveiro/claude-speak), so a rename touches upstream too.

Prior decision: on 2026-11-20 (grilling after US-030) the name `claude-speak` was kept for good, and the validator failure stays out of scope (`memory-bank/progress.md`, decision log; `memory-bank/techContext.md`, known constraints). This story only exists if that decision is reopened; otherwise close #48 with a pointer to it.

## Acceptance Criteria

- [ ] **AC1**: A decision is recorded: rename in the fork, raise it upstream, or leave it until the plugin is submitted anywhere.
- [ ] **AC2**: If renamed, `claude plugin validate .` passes, and the data dir (model, `options.json`, `overrides.json`, caches), `enabledPlugins` and `pluginConfigs` move to the new name without a fresh model download.

## What a rename affects

- The data dir is keyed by the plugin name (`~/.claude/plugins/data/claude-speak-claude-speak/`).
- `enabledPlugins` and `pluginConfigs` entries in user settings.
- The `/claude-speak:*` skill names, the README and the promo assets.

## Related

- [US-006](US-006-speak-permission-prompts-and-alert-the.md): found at its S6 quality gate.
