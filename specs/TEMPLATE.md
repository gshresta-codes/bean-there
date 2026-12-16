# M<N>: <milestone name>

- **Milestone:** M<N>, <name>
- **Status:** building, once this spec PR is merged
- **Spec PR:** #<number>
- **Slices:** <count>. See the Build tracker at the end.

Every spec uses these sections, in this order. The CLAUDE.md milestone section is the contract. This spec adds detail and must never contradict it. If the two disagree, CLAUDE.md wins.

## 1. Problem statement
What can't a user do today, and why does that matter for the app and the demo? Write it in plain words, in 3 to 6 sentences. Say who has the problem (the host, a guest, the group, an interviewer watching the demo) and what "solved" looks like.

## 2. What changes in the repo
A short summary of what the milestone adds or changes, so a reader knows the shape of the work before reading the detail.
- **New:** services, containers, tables, endpoints, pages and dependencies.
- **Changed:** existing files and behaviour.
- **Stays the same:** the interfaces from earlier milestones that must not change.
- **Out of scope:** copied from CLAUDE.md, plus what follows from it.

## 3. Context
Everything a builder needs to know before touching code.

### 3.1 Files changed
| File | New or changed | What changes | Slice |
|---|---|---|---|

### 3.2 Interfaces and design
The schema, endpoints (request, response and errors), events, tokens, UI states, and anything else other code will depend on. A design choice gives its reason in one line.

### 3.3 Constraints and assumptions
- The stack, guardrails and AI rules from CLAUDE.md that apply here.
- New env vars and dependencies (each needs an open question if it isn't in the fixed stack).
- How tests reach real services (PostGIS, Redis, and so on).
- What this milestone assumes about earlier milestones.

## 4. Slices
Slices are built in order, each as its own PR merged by the owner. The app must still start with `docker compose up --build` after every slice.

### Slice <k>: <title>
- **What it does:** what this slice adds, in 2 to 4 sentences.
- **Why:** why the slice exists, and why it comes at this point in the order (what it unblocks, what it depends on).
- **Files:** the files it touches (they must match 3.1).
- **Acceptance criteria:**
  - **S<k>-AC1:** <criterion, stated so it can be checked>
  - ...
- **How it's verified:** the tests (file and test name) and commands that prove each criterion.

## 5. Acceptance criteria
Every criterion in one place, so you can see which slice delivers what.

### 5.1 Milestone criteria (copied word for word from CLAUDE.md)
| ID | Criterion | What it means in practice | Proven by | Slice |
|---|---|---|---|---|
| M-AC1 | ... | ... | test or check | S<k> |

### 5.2 Slice criteria
| ID | Criterion | What it means in practice | Proven by |
|---|---|---|---|
| S1-AC1 | ... | ... | ... |

Every milestone criterion must be delivered by at least one slice. Mark a criterion that can only be checked by hand (a browser, a phone or a real Cohere key) as **manual**.

## 6. Open questions
Each question has a recommended default, which is used unless the owner says otherwise on the spec PR.
| ID | Question | Recommended default | Alternative | What it affects (slice, dependency or interface) | Needs the owner's decision? |
|---|---|---|---|---|---|

## Build tracker
Each slice PR updates its own row. Rows are set to `merged` in the next PR. A slice starts only after the previous row is `merged`.

| # | Slice | Status | PR |
|---|---|---|---|
| 1 | <title> | not started | |
