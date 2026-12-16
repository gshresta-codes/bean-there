---
id: my-spec-id            # kebab-case; must equal this directory's name, e.g. m2-live-voting
title: "M<N>: one line saying what this milestone delivers"
owner: gshresta-codes     # the requester, who approves the spec and each slice
status: draft             # draft | read (set by the owner, by hand) | in-progress | done
tickets: []               # optional GitHub issue refs, e.g. ["#130"]
---

## Problem

What is wrong or missing, for whom, and how we know. Quote the ticket only as the
requester's words; the spec states what we will do.

## Context

The existing services, libraries and infrastructure this touches, with links. See
the [README](../../README.md) for what exists.

- [services/api/app/main.py](../../services/api/app/main.py) — why it matters here

## Approach

How we will solve it using the app as it is. Name any new convention, dependency or
service explicitly; those need the owner's agreement here, not in a code PR.

## UI

Only for a spec with UI (otherwise delete this section). The existing web components it uses
(in `services/web/src/components/`), and each new component or page it adds, with the slice
that adds it.

- `MapView`, `CafeCard` — where they are used
- New: `<Component>` — slice n

## Telemetry

What someone will want to count, chart or audit once this ships, and how it's recorded.
From M5 on, requests, outgoing calls, queries and errors are traced by OpenTelemetry without
extra code; list only what that doesn't cover. Before M5, list the log lines.

- The question it answers ("how many crawls were planned this week") → a log line,
  event, counter or span; its name (`beanthere.<noun>.<past-verb>`); its attributes (IDs that
  point at content, never secrets); the slice that adds it.

Each event, counter or span listed here is also an AC of its slice. "Automatic records only"
(or "logs only", before M5) is a fine answer when it says why.

## Acceptance criteria

Each criterion has a stable id and belongs to exactly one slice. Write them so they can be
checked by running something.

- AC1 (slice 1): ...
- AC2 (slice 1): ...
- AC3 (slice 2): ...

## Slices

Ordered. Each is one reviewable PR, started from `main` only after the one before is merged,
and verifiable on its own.

### Slice 1: short name

- ACs: AC1, AC2
- Ticket: none
- Changes: ...

### Slice 2: short name

- ACs: AC3
- Ticket: none
- Changes: ...

## Test plan

Automated tests per slice (unit, integration, e2e), and what can only be checked by hand.
Commands are in the [README](../../README.md#tests).

## Out of scope / open questions

- Out of scope: ...
- Open question: ... (who can answer it)

## Build tracker

Each slice PR updates its own row; rows are set to `merged` in the next PR.

| Slice | Status | PR |
|---|---|---|
| 1: short name | not started | |
