# M<N>: <milestone name>

- **Milestone:** M<N>, <name>
- **Status:** not started, building or approved
- **Spec PR:** #<number>
- **Slices:** <count>. See "Build at a glance" below and the Build tracker at the end.

> **How to write a spec.** A spec is written for people: the owner, a reviewer, or anyone reading the repo. They should be able to read it, change it, fix it or adapt it without opening CLAUDE.md or the code. So:
> - Start every section with a short plain-language explanation, so someone who skips the detail still understands it.
> - Explain every term the first time it's used (for example "a WebSocket is a connection the page keeps open so the server can push updates").
> - Never answer with "see CLAUDE.md" or "see R7". Write the content here. Technical detail (test names, schemas, commands) comes after the plain explanation, never instead of it.
> - Use short sentences and plain words.
> Delete this box when you write a real spec.

## Build at a glance
One table that shows the whole build. A reader should understand the plan from this table alone.

| # | Slice | In plain words, what it adds | What you can do or see afterwards | Milestone criteria it helps meet | Status |
|---|---|---|---|---|---|

## 1. Problem statement
In plain words, 3 to 6 sentences:
- what a user can't do today;
- who has the problem (the host, a guest, the group, someone watching the demo);
- why it matters;
- what "solved" looks like, from the user's side.

## 2. What changes in the repo
Start with 2 or 3 sentences describing the change as a whole, in plain words. Then list:
- **New:** services, containers, tables, endpoints, pages and dependencies. Give each a one-line plain explanation of what it's for.
- **Changed:** existing files and behaviour, and what changes in each.
- **Stays the same:** what earlier milestones built that must keep working unchanged, and why that matters.
- **Out of scope:** what this milestone deliberately doesn't do, and where that work happens instead.

## 3. Context
Start with a short paragraph: what a builder or reviewer needs to know before reading the detail.

### 3.1 Files changed
| File | New or changed | What changes, in plain words | Slice |
|---|---|---|---|

### 3.2 How it works (interfaces and design)
First, explain how the pieces fit together in plain words: what happens, step by step, when a user does the main thing this milestone adds. Then give the detail other code depends on: schema, endpoints (request, response, errors), events, tokens and UI states. Give each design choice a one-line reason.

### 3.3 Constraints and assumptions
In plain words:
- the rules this milestone must follow (stack, security, testing);
- new settings (env vars) and dependencies, and why each is needed;
- how the tests reach real services;
- what this milestone assumes about earlier milestones.

## 4. Slices
Start with a short paragraph explaining what a slice is (a small piece of the build, done as its own PR that the owner merges before the next starts) and why the slices are in this order.

### Slice <k>: <title>
- **In plain words:** 2 or 3 sentences anyone can follow, about what this slice adds.
- **Why this slice, and why now:** why it's needed, and what it unblocks or depends on.
- **What you can do or see afterwards:** the visible result, for example "you can create a crawl with curl and see it in the database", or "nothing visible yet; the api can now sign tokens".
- **What gets built:** the technical detail of the work.
- **Files:** the files it touches. They must match 3.1.
- **Done when (acceptance criteria):**
  - **S<k>-AC1, <short name>:** <the criterion in plain words>. *How we check it:* <a plain description, then the test name or command>.
  - ...

## 5. Acceptance criteria
Start with a short explanation. Acceptance criteria are the checks that decide whether the work is done. The milestone criteria are the big promises. The slice criteria are the smaller checks that add up to them.

### 5.1 Milestone criteria
| ID | Criterion | What it means, in plain words | How we check it | Delivered by slices |
|---|---|---|---|---|

Write each criterion in full here. Mark any that can only be checked by hand (in a browser, on a phone, or with a real Cohere key) as **manual**, and say who checks it.

### 5.2 Slice criteria
| ID | Slice | Criterion | What it means, in plain words | How we check it |
|---|---|---|---|---|

Every milestone criterion must be delivered by at least one slice.

## 6. Open questions
Start with one sentence: these are the decisions still open, and the recommended default is used unless the owner says otherwise on the spec PR.

| ID | Question, in plain words | Recommended default | Alternative | What it affects | Owner must decide? |
|---|---|---|---|---|---|

## Build tracker
Each slice PR updates its own row. Rows are set to `merged` in the next PR. A slice starts only after the row above it is `merged`.

| # | Slice | Status | PR |
|---|---|---|---|
| 1 | <title> | not started | |
