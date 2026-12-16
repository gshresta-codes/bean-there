# Specs

There is one spec per milestone. A spec is merged before any of its slices are built. Each spec ends with a **Build tracker** table showing every slice and its PR. The rules are in [CLAUDE.md](../CLAUDE.md). Each spec lives in its own folder as `<id>/spec.md`, copied from [_template/spec.md](_template/spec.md).

| Milestone | Spec | Status | Spec PR | Slices merged |
|---|---|---|---|---|
| M1 Filterable café map | none (built before specs existed) | approved | none | n/a |
| M2 Crawls, invites and live voting | [m2-live-voting/spec.md](m2-live-voting/spec.md) | building | #2 | 0/7 |
| M3 Cohere Embed and Rerank | not written yet | not started | | |
| M4 Planner agent and walking routes | not written yet | not started | | |
| M5 Observability, CI and deploy | not written yet | not started | | |
| M6 Agent eval, polish and story | not written yet | not started | | |

The milestone statuses are `not started`, `building` and `approved`. A spec's own status (in its front matter) is `draft`, `read` (set by the owner), `in-progress` or `done`. A slice's status is `not started`, `in review` (its PR is open) or `merged`.
