# Bean There

A Toronto web app where a group picks a café that fits their vibe, budget and coffee style, votes on it live, and gets a short crawl of nearby activities that match everyone's hobbies. Docker Compose, one service per folder in `services/`.

This file is the build contract. The milestones below are copied from the build plan (https://claude.ai/artifact/Kro6jKG4M12s2EFTXbynW9). If this file and a request disagree, stop and ask. Don't guess.

## Start here: how a session works

Each milestone gets its own chat session. The user opens it with **"Milestone N"** (or "M N", "start M3", and so on).

When you see that:
1. Find `## M<N>` under **Milestones** below. That section defines the work: its goal, scope, fixed interfaces, acceptance criteria and what is out of scope.
   - If the **Milestone status** table links a merged spec for it, read that spec too. **Once merged, the spec is the source of truth for that milestone's build.** The milestone section below is only the brief the spec was written from. The owner may change, fix or adapt the spec through PRs, and the merged version wins over the brief. If the spec ever conflicts with the Guardrails, stop and ask.
2. Run the gates below in order. **Never skip a gate, and never start the next gate until the gate before it is closed.**
3. Work on one milestone only. If the user asks for something that belongs to another milestone, or to none, say so and ask before doing it.

If the session opens with anything else (a bug, a question, a small fix), do it on its own branch with a PR for the owner to merge, following the Guardrails. Don't run the milestone gates.

### Merging: only the owner merges
Every change reaches `main` through a pull request that **the repo owner (gshresta-codes) merges**. Claude never merges, in any way.
- **Claude may:** create its own `m<N>-…` branches, commit to them, push them, open PRs from them, and push fixes to its own open PRs.
- **Claude never:** merges a PR (`gh pr merge`, including `--auto`), runs `git merge` into `main`, pushes to `main`, force-pushes, approves a PR, or changes branch protection or repo settings.
- **"Merged" means the PR's state is `MERGED`.** Check it with `gh pr view <number> --json state,mergedAt`. The user saying "approved" or "looks good" in chat is **not** a merge. If they say it but the PR is still open, remind them to merge it on GitHub, and wait.
- After each merge, update local `main` with `git switch main && git pull --ff-only`, and start the next branch from there.
- `.claude/settings.json` denies the merge and push-to-main commands, so they are blocked even by mistake. Never edit or work around those rules.

### Specs live in `specs/`, and they are written for people
CLAUDE.md is Claude's context. **Specs are for people:** the owner and anyone else who reads, reviews, changes, fixes or adapts the build. Every milestone has one spec, and it's the one place to understand what is being built and to track how far it has got.
- **One folder per spec:** `specs/<id>/spec.md`, for example `specs/m2-live-voting/spec.md`. The `id` in the front matter must equal the folder name.
- **Every spec copies `specs/_template/spec.md`.** It has front matter (`id`, `title`, `owner`, `status`, `tickets`), then these sections in order: Problem, Context, Approach, UI (only when there is UI), Telemetry, Acceptance criteria, Slices, Test plan, Out of scope / open questions, and the Build tracker. Follow the instruction text under each heading in the template.
- **Acceptance criteria are written out in full.** Each has a stable ID (`AC1`, `AC2`, …), belongs to exactly one slice (`AC3 (slice 2): …`), and can be checked by running something. Mark the ones that can only be checked by hand as **(manual)**. Every promise in the milestone's brief below appears word for word as an AC of the slice that proves it, marked **(milestone promise)**.
- **It stands on its own, in plain language.** Everything someone needs to know about the build is in it. It never sends the reader to CLAUDE.md, never uses a label in place of words, and explains each technical term the first time it appears. Each slice's "Changes" starts with a few plain sentences on what it adds, why it comes now, and what you can see afterwards.
- **Status** lives in the front matter:
  - `draft`: Claude writes the spec.
  - `read`: set by the owner, by hand, once they've read and accepted it. Claude never sets `read`.
  - `in-progress`: set by the first slice PR.
  - `done`: set by the docs PR.
- `specs/README.md` is the index. It has one row per milestone with the spec link, its status, the spec PR and the slice progress, for example `3/7 merged`.
- Specs go in `specs/`, never `docs/specs/`. That holds even when spec-worker defaults to `docs/specs/`, so tell it the path.
- A spec and its Build tracker change only through PRs. Each slice PR updates its own tracker row. Rows are set to `merged` in the next PR, because the merge happens after a PR is opened.
- If a slice has to differ from its merged spec, for example because the design doesn't work, stop. Update the spec in that slice's PR and say why in the PR description, so that the spec always matches what was built.

### Gate 0: Preflight (no code yet)
- Check **Milestone status**. Every earlier milestone must be `approved`. If one isn't, stop and tell the user.
- There must be no open PR left over from an earlier milestone (`gh pr list`). If there is, stop and ask.
- `git status` must be clean and on `main`, up to date with `origin/main`. If it isn't, stop and ask.
- `docker compose up --build` from the current main must come up healthy. That is the baseline. If it fails, report it before changing anything.

### Gate 1: Spec PR (closes only when the owner merges it)
- Create the branch `m<N>-spec` from `main`.
- Use **spec-worker** to write `specs/m<N>-<short-name>/spec.md` from the milestone section below, copying `specs/_template/spec.md`, with `status: draft`. Give it both paths.
  - Include all of the brief's scope, fixed interfaces and acceptance criteria, written out in full and explained in plain words. The spec may add detail or extra criteria. If it drops, weakens or changes anything from the brief, that must be an open question marked for the owner's decision.
  - Split the work into numbered slices, ordered so the app still runs after each one. A slice should fit in about half a day of work.
  - Each AC belongs to exactly one slice, and the Test plan names the tests that prove it.
  - List open questions, each with a recommended default.
  - Fill in the Build tracker, with every slice set to `not started`.
- In the same branch:
  - set this milestone's status to `building` in the CLAUDE.md status table, and link its spec there;
  - add or update the milestone's row in `specs/README.md`.
- Show the user the slice list and the open questions in chat. Change the spec if they ask.
- Commit, push and open the PR **"M<N> spec: <name>"**. Its body lists **every AC written out in full, grouped by slice**, then the open questions that need the owner's decision. Never summarise ACs as "copied from CLAUDE.md". Then **stop**.
- **Write no application code and create no slice branch until this PR is `MERGED` and the spec on `main` has `status: read`.** The owner sets `read` by hand before merging. If it's merged but still `draft`, ask the owner. If the owner asks for changes, make them on `m<N>-spec` and push again.

### Gate 2: Slice PRs (one at a time, each merged by the owner)
For each slice, in order:
1. Check that the previous PR (the spec, or slice k-1) is `MERGED`. Then run `git switch main && git pull --ff-only`, and check that the merged spec on `main` is the one you are building from.
2. Create the branch `m<N>-s<k>-<short-name>` from `main`. Never branch from an unmerged slice.
3. Use **slice-worker** to build that one slice, with its tests.
4. Use **verify-worker** to check it against the slice's acceptance criteria. If the verdict is FAIL, give its issues to slice-worker and verify again. After 2 failed attempts at the same slice, stop and ask the user. A slice is pushed only after a PASS.
5. Docs for the slice go in the same PR: in the first slice PR set the spec's `status` to `in-progress`, set its Build tracker row to `in review` with the PR link, set the previous slice's row to `merged`, update the progress in `specs/README.md`, update `.env.example` for any new variable, add a line to `docs/decisions.md` for any real choice, and add to the README anything the slice changes about running the app.
6. Commit as `M<N> slice <k>: <title>`, push, and open the PR **"M<N> slice <k>: <title>"**. Its body has the slice's acceptance criteria table (PASS, FAIL or UNVERIFIED, with the command and result for each), the tests added, and anything noticed but left alone.
7. **Stop and wait for the owner to merge it.** If they ask for changes, fix them on the same branch, verify again, and push. The next slice starts only after this PR is `MERGED`.

### Gate 3: Verify the whole milestone (on `main`, after every slice is merged)
- Use **verify-worker** on `main`, against every acceptance criterion in the spec. It must also check:
  - `docker compose up --build` from a fresh clone (`git clone` into a temp folder), with every service healthy;
  - the tests for every service, not only the ones you changed;
  - the app with `COHERE_ENABLED=false` still works (from M3 on);
  - nothing from an earlier milestone broke.
- Any acceptance criterion it can't check (because it needs a real Cohere key, a phone or a browser) is marked **UNVERIFIED** and given to the user to check by hand. It never counts as a pass.
- If anything fails, fix it as an extra slice (`m<N>-s<k>-fix-…`) going through Gate 2, then run Gate 3 again.

### Gate 4: Milestone docs PR (required before approval)
- Create the branch `m<N>-docs` from `main`, with:
  - `README.md`: what the milestone added, how to run it, new services, ports and env vars;
  - `docs/milestones/m<N>.md`: what was built, the Gate 3 result for each acceptance criterion (commands and results), the slice PRs, demo steps, known limits, and anything moved to a later milestone;
  - the milestone status set to `approved` in CLAUDE.md and `specs/README.md`, the spec's `status` set to `done`, and the last slice's tracker row set to `merged`. It only becomes true when the owner merges this PR.
- Open the PR **"M<N> docs and approval"**. Its body has the full acceptance criteria table and any UNVERIFIED items for the user to check by hand.
- Remind the user to record the 30-second demo clip for the README.

### Gate 5: Approval = the owner merges the docs PR
- **Stop and wait.** The milestone is approved only when the "M<N> docs and approval" PR is `MERGED`. Claude never merges it.
- Once it's merged, pull `main`, confirm the status table says `approved`, and tell the user the milestone is closed. Then delete your merged local branches.
- Use **deploy-worker** only in M5, from a merged `main`, after the owner approves. It asks again before touching any remote environment.

## Milestone status

| Milestone | Status | Spec |
|---|---|---|
| M1 Filterable café map | approved | none (built before this file existed) |
| M2 Crawls, invites and live voting | building | [specs/m2-live-voting/spec.md](specs/m2-live-voting/spec.md) |
| M3 Cohere Embed and Rerank | not started | |
| M4 Planner agent and walking routes | not started | |
| M5 Observability, CI and deploy | not started | |
| M6 Agent eval, polish and story | not started | |

The statuses are `not started`, `building` and `approved`. They change only through PRs: the spec PR sets `building`, and the docs PR sets `approved`. While a PR is open, its state on GitHub is what counts.

## Milestones

The demo target is late January 2027. M1 to M4 are the core of the demo. M5 and M6 may slip into February.

### M1: Filterable café map (done)
The bundle already contains it, so it isn't rebuilt. It is listed here so the existing interfaces stay stable.
- **Services:** `db` (postgis/postgis:17) → `ingest` (one-shot, must finish successfully) → `api` (healthy) → `web`.
- **Data:** `data/toronto.jsonl.gz` holds 2,809 cafés and 7,386 activities from Overture Maps (Nov 2026, CDLA-Permissive-2.0). The `places` table has columns id, kind (cafe|activity), name, category, address, style, price_tier 1-3, vibes text[], interests text[], attr_source and geom geography(Point).
- **API:** `GET /api/cafes` (bbox, style, vibe, price_max, hide_chains, q), `GET /api/cafes/{id}`, `GET /api/cafes/{id}/nearby` (interests, radius_m), `GET /api/filters` and `GET /api/healthz`.
- **Acceptance criteria:**
  - [ ] `docker compose up --build` from a fresh clone shows the map at localhost:8080.
  - [ ] Picking Cozy and Books, then clicking a café, lists bookstores and libraries with walk times.
  - [ ] `uv run pytest` passes in `services/ingest` (21 tests) and `services/api` (10 tests, against a real PostGIS).

### M2: Crawls, invites and live voting
**Goal:** one person makes a crawl and shares a link. Friends join as guests, add their hobbies, and vote on cafés. Everyone sees the votes change live.

**Scope:**
- Add `redis:7` and a new `services/realtime` FastAPI app with a WebSocket at `/ws/crawls/{crawl_id}`. It subscribes to the Redis channel `crawl:{id}` and forwards events to clients. It needs a healthcheck.
- In the api, add these tables:
  - `crawls` (id, title, when, host_name, created_at)
  - `crawl_members` (crawl_id, name, interests text[], vibe_text)
  - `crawl_candidates` (crawl_id, place_id)
  - `votes` (crawl_id, member_id, place_id, value -1|1)
- Add these api endpoints:
  - `POST /api/crawls`
  - `POST /api/crawls/{id}/join`, which returns a member token: an HMAC signed with `SECRET_KEY`
  - `POST /api/crawls/{id}/candidates`
  - `POST /api/crawls/{id}/votes`
  - `GET /api/crawls/{id}`

  Every write publishes an event to Redis.
- Guests join with a name and a signed invite token. There are no accounts.
- In the web app, add a "Start a crawl" button and a `/c/:crawlId` route with a join form, an invite link, a member list, candidate cafés with up and down votes, and a live tally over the WebSocket that reconnects when the connection drops.

**Acceptance criteria:**
- [ ] Two browser windows on the same crawl see each other's votes within 1 second.
- [ ] Restarting the `realtime` container makes the page reconnect on its own.
- [ ] A tampered member token gets a 401 response.
- [ ] API tests cover join, vote and permissions, including that a token can't vote as another member.
- [ ] A realtime test shows that a published event reaches a connected client.

**Out of scope:** any Cohere call, ranking, the planner, user accounts and logins.

### M3: Cohere Embed and Rerank
**Goal:** free-text vibe search ("quiet spot with matcha to read") and café lists ranked for the whole group.

**Scope:**
- Use the official `cohere` Python SDK (`ClientV2`). Create `services/api/app/cohere_client.py` with `embed(texts, input_type)` and `rerank(query, documents, top_n)`. Both:
  - read `COHERE_API_KEY`;
  - cache results: embeddings in Postgres, rerank results in Redis for 24 hours, keyed by a hash of the inputs;
  - count calls against `COHERE_MONTHLY_BUDGET` in Redis, and raise `BudgetExhausted` when it runs out.
- When `COHERE_ENABLED=false` or the budget is gone, callers fall back to the current rule-based logic.
- Enable pgvector. Add `places.embedding vector(1024)` and `places.embed_text_sha`.
- In ingest, build a one-line description for each place from its name, category, style, vibes and address. Embed the descriptions with `input_type='search_document'` in batches of 96, skipping rows whose text hash hasn't changed. Use `embed-v5.0-fast` with `output_dimension=1024`, falling back to `embed-v4.0`.
- Add `GET /api/cafes/search?text=&bbox=`. It embeds the text with `input_type='search_query'` and orders results by cosine distance, blended 70/30 with the existing filters.
- Add `GET /api/crawls/{id}/ranked`. It reranks the top 50 candidate cafés with `rerank-v5.0-fast`, against a query built from all members' vibe_text and interests, and returns relevance scores.
- In the web app, add a "Describe your vibe" text box, and a "Best for our group" sort on the crawl page that shows each café's score.
- Add a one-tap "vibe vote" on cafés, so the rule-based tags improve with use.

**Acceptance criteria:**
- [ ] Searching "quiet place to study with good tea" returns tea houses and indie cafés, not Tim Hortons.
- [ ] Running ingest twice makes no new embed calls the second time (check the call counter).
- [ ] With `COHERE_ENABLED=false`, the app still works on rules alone.
- [ ] Unit tests mock Cohere. One test marked `@pytest.mark.live` calls the real API, and only runs when `COHERE_API_KEY` is set.

**Before the spec is written:** check the model IDs on https://docs.cohere.com/docs/models. If any have changed, put the change in the spec's open questions.

**Out of scope:** Command (chat), the planner agent and OSRM.

### M4: Cohere planner agent and walking routes
**Goal:** pressing "Plan our crawl" gives 1 café and 2 or 3 activities in walking order. The plan streams in, with a reason for each stop.

**Scope:**
- Add an `osrm` service: a one-shot job downloads the Geofabrik Ontario extract, then runs osrm-extract with the foot profile, osrm-partition and osrm-customize into a volume, and `osrm-routed` serves the result. Add a healthcheck, and write the first-run time in the README.
- Create a new `services/agent` FastAPI app. `POST /agent/crawls/{id}/plan` streams Server-Sent Events.
  - It runs a Cohere Chat v2 tool-use loop with a maximum of 6 steps. The model comes from `COHERE_CHAT_MODEL`, which defaults to `command-a-03-2025`.
  - The tools are `search_cafes(filters, near)`, `find_activities(near, interests, radius_m)`, `walking_route(stops)`, `get_group_preferences(crawl_id)` and `check_open_now(place_ids)`. Each one is a thin wrapper over the api or OSRM.
  - Tools return documents, so the final answer has citations.
- The system prompt says: pick exactly 1 café and 2 or 3 activities within a 25-minute total walk, respect every member's budget, and explain each stop in one sentence.
- Guardrails:
  - a 6-step limit;
  - a 30-second timeout;
  - Pydantic validation of the final plan JSON, retrying once when the output is invalid;
  - the budget check from `cohere_client`;
  - a straight-line walk estimate when OSRM is unavailable.
- In the web app, add a "Plan our crawl" button. It streams progress ("Searching cafés…", "Checking walking times…"), then draws a numbered route on the map with each stop's reason and citation chips. Save the plan to the crawl and broadcast it over the WebSocket.

**Acceptance criteria:**
- [ ] A plan for 3 members with different hobbies includes an activity for each person.
- [ ] The total walk shown matches OSRM, and every plan is 25 minutes or less.
- [ ] Unplugging the network mid-plan shows a clear error, not a spinner that never stops.
- [ ] Tests run the loop with a fake Cohere client that scripts tool calls, including a retry after an invalid plan and a stop at the step limit.

**Before the spec is written:** show the user the tool schemas and get their approval, as well as the spec.

**Out of scope:** OpenTelemetry, CI and deploy.

### M5: Observability, CI and deploy
**Scope:**
- Add OpenTelemetry to the api, agent and realtime services (FastAPI, psycopg and httpx instrumentation). Send traces to an `otel-collector` container.
- Add Prometheus and Grafana containers in a compose profile called `observability`. Add a Grafana dashboard JSON showing request rate, p95 latency, Cohere calls by model, cache hit rate and budget left. Each agent tool call is its own span.
- Add GitHub Actions that run on every PR:
  - lint (ruff and oxlint);
  - the unit tests for each service;
  - a PostGIS service container for the API tests;
  - `docker compose build`;
  - a smoke job that runs compose up with `COHERE_ENABLED=false` and curls `/api/healthz`.

  On `main`, push the images to GHCR.
- Deploy to one small VM (2 vCPU and 4 GB RAM, from Hetzner or DigitalOcean) running docker compose, with Caddy for HTTPS. Write `deploy.md` with every command. Use a production Cohere key, and keep the budget guard on.

**Acceptance criteria:**
- [ ] A pull request shows green checks for every job.
- [ ] Grafana shows a trace of one plan request, with a span for each tool call.
- [ ] The public URL works on a phone.

**Gated:** buying a VM, DNS, pushing to GHCR and any remote deploy each need the user to say yes, at the moment they happen. deploy-worker asks every time.

### M6: Agent eval, polish and story
**Scope:**
- Add `evals/` with 30 crawl scenarios as YAML (members, hobbies, budgets and a start point).
- Add a runner that calls the planner and scores each plan with code-based checks: the walk is 25 minutes or less, the plan is within budget, every member's hobby is covered, every place is open, and the JSON is valid. It reports the pass rate, the average number of Cohere calls and the p95 latency per plan, and writes the results to `evals/report.md`.
- Run the evals in CI every week with the live key. On PRs, run them against the fake client.
- Compare `command-a-03-2025` with `command-r7b-12-2024` on the same 30 scenarios, and add the results table to the README.
- Rewrite the README with a GIF at the top, an architecture diagram, how Cohere is used and why, costs and limits, how to run it, and the test and eval results.

**Acceptance criteria:**
- [ ] `evals/report.md` has real numbers that can be quoted.
- [ ] The README GIF shows a crawl planned end to end in under 30 seconds.

**Backlog (only if the user asks):** a "report wrong place" button that hides a place after 2 reports.

## Stack (fixed)
- Python 3.13 + uv + FastAPI + psycopg 3 (api, ingest, realtime, agent). The Docker images pin 3.13, so run host tests with `uv run --python 3.13`.
- React 19 + TypeScript + Vite + MapLibre on OpenFreeMap tiles (web), served by nginx, which proxies `/api`.
- Postgres 17 + PostGIS (+ pgvector from M3), Redis 7 (from M2) and OSRM (from M4).

## AI in the product
- The running app calls **Cohere only**: Embed, Rerank and Command, through the v2 SDK. Claude Code builds the app, and the app itself never calls Claude, OpenAI or any other model.
- Every Cohere call goes through `services/api/app/cohere_client.py`, or through a shared client with the same caching, budget and fallback behaviour. Never call the Cohere SDK directly from anywhere else.
- A trial key allows 20 chat calls a minute, 10 rerank calls a minute and 1,000 calls a month. Design for that: cache everything, never re-embed text that hasn't changed, and keep the budget guard on.

## Guardrails

**Always**
- Keep `docker compose up --build` working from a fresh clone, and give every long-running service a healthcheck.
- Ship tests with every change: pytest for Python, and vitest for web logic plus a passing `npm run build`. Run the tests for the service you touched before saying you are done.
- Prove claims by running commands and showing their output. "It should work" isn't evidence.
- Make the app work with `COHERE_ENABLED=false`, which is how CI and anyone without a key will run it.
- Read secrets from env. When you add a variable, add it to `.env.example` too.
- Say in the UI when data is a rule-based guess (`attr_source = 'rules'`).
- Work inside WSL under `~/bean-there`, never on `/mnt/c`.

**Ask first**
- Adding a service or container that the current milestone doesn't name.
- Adding a dependency outside the fixed stack, or changing the major version of any dependency.
- Changing an interface an earlier milestone built: an endpoint, a table, an env var or an event shape.
- Schema changes the spec doesn't list, or anything that drops or rewrites data, including `docker compose down -v`.
- Refreshing `data/toronto.jsonl.gz` from Overture.
- Changing ports. If 8000 is taken on the host, set `API_PORT` in `.env` instead of editing the compose file.
- Anything that costs money or uses up Cohere budget beyond normal testing, such as a full re-embed or running the live evals.

**Never**
- Start a milestone's work without the user's say-so, or build features that belong to a later milestone.
- Skip a gate, or mark something done when verify-worker said FAIL or UNVERIFIED.
- Commit `.env`, keys or tokens, or print them in logs.
- Call the real Cohere API in unit tests. Only `@pytest.mark.live` tests may call it.
- Delete, skip or weaken tests just to get a pass.
- Merge any PR, push to `main`, force-push, rewrite pushed history, approve PRs, or change branch protection, repo settings or `.claude/settings.json`. Only the owner merges.
- Start a slice before the spec PR is merged, or start the next slice before the previous slice's PR is merged.
- Deploy, push images or touch any remote environment without the user saying yes at that moment.

## Layout
```
data/             Overture snapshot (toronto.jsonl.gz)
db/init/          SQL run on first db start
services/<svc>/   one folder per container: api, ingest, web (+ realtime, agent, osrm later)
specs/            README.md index, _template/spec.md, and one folder per spec: <id>/spec.md (merged before any slice starts)
docs/milestones/  one record per finished milestone: m<N>.md
docs/decisions.md decision log
```

## Commands
- `docker compose up --build`: the whole stack, at http://localhost:8080 (API docs at /api/docs)
- `cd services/ingest && uv run --python 3.13 pytest`
- API tests need a PostGIS: `docker run -d -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine`, then `cd services/api && TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres uv run --python 3.13 pytest`
- `cd services/web && npm ci && npm run build`
