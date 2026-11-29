# Roadmap

**Last Updated**: 2026-11-29

The plan and the delivery record for claude-speak (fork): story specs, the board and the COPPER
pipeline trail. **Audience**: Lucas and the agents working on the fork.

## Contents

GitHub issues and milestones are the tracker and the place for discussion. Each issue has a story
file here with the same number (`US-004` = issue #4, `SP-015` = #15), which holds the spec:
acceptance criteria, technical requirements and settled decisions. A story can also live only
here, with a local card and no issue (US-049 is the first). Its number is one no issue uses:
#49 on GitHub is a pull request, not this story. The milestone overview is [../ROADMAP.md](../ROADMAP.md).

## Structure

```
roadmap/
├── KANBAN.md                 # board: TODO, DOING, DONE, CARPARK (one card per story file)
├── backlog/                  # one story file per GitHub issue (US-, SP-)
└── pipeline-audit-trail/     # /cu:pipe records, one per story run
    ├── <ID>.yaml             # stage-by-stage state and evidence (S0-S10): US-004, US-005, ...
    ├── trust-boundary-paths.json  # entry points S5 checks (read from main)
    └── artifacts/            # stage deliverables: <ID>-s1-kickoff.md, <ID>-s2-plan.md, ...
```

Keep issue, story file and card in step: a status change in the story file moves its card.

## Related

- [../dev-journal/](../dev-journal/README.md) - session notes
- [../../memory-bank/](../../memory-bank/progress.md) - current state and history
