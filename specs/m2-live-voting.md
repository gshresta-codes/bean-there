# M2: Crawls, invites and live voting

- **Milestone:** M2, crawls, invites and live voting
- **Status:** building, once this spec PR is merged
- **Spec PR:** #2
- **Slices:** 7. See "Build at a glance" below and the Build tracker at the end.

## Build at a glance

The build is split into 7 slices. Each slice is a small piece of work, done as its own pull request (PR). The owner merges each PR before the next slice starts. Slices 1 to 3 build the backend (the api and its database), slice 4 adds the live channel, and slices 5 to 7 build the web pages.

The "milestone criteria" column refers to the five big promises of this milestone, written out in full in section 5.1. In short they are:
- **M-AC1, live votes:** two browser windows on the same crawl see each other's votes within 1 second.
- **M-AC2, auto-reconnect:** restarting the realtime service makes the page reconnect on its own.
- **M-AC3, tampered token:** a tampered member token is rejected with a 401 response.
- **M-AC4, api tests:** automated api tests cover joining, voting and permissions.
- **M-AC5, realtime test:** an automated test shows an event reaching a connected client.

| # | Slice | In plain words, what it adds | What you can do or see afterwards | Milestone criteria it helps meet | Status |
|---|---|---|---|---|---|
| 1 | Schema, migration and tokens (api) | The four new database tables (crawls, members, candidate cafés, votes), created automatically when the api starts. Also the code that signs and checks the two kinds of token (member and invite), and safe handling of the secret key. | Nothing new in the browser. The four tables appear in the database, the app still starts exactly as in M1, and the token code is proven by tests. | M-AC3 (the token checks themselves) | not started |
| 2 | Redis, the publisher, and create / join / get (api) | Adds Redis, a small message service. The api can now create a crawl, let a guest join with an invite, and return a crawl's full details. Each create or join sends a message ("event") to Redis. | With curl you can create a crawl, join it with the invite, read it back with two members, and see the events arrive in Redis. | M-AC4 (join tests) | not started |
| 3 | Candidates, votes and permissions (api) | Members can add cafés to the crawl's shortlist and vote up or down on them. The api checks every member token and refuses anyone pretending to be someone else. Each write sends an event. | With curl you can add a café, vote and see the running count. A tampered token gets 401, and voting as another member gets 403. | M-AC3 (at the endpoints), M-AC4 (vote and permission tests) | not started |
| 4 | The realtime service and the nginx /ws proxy | A new small service that keeps live connections open to browsers and passes each Redis event on to every browser watching that crawl. The web server (nginx) learns to route those live connections to it. | No new page yet. A script proves, through the real stack, that a vote reaches another member's live connection in under 1 second, and that a connection recovers after the service restarts. | M-AC1 and M-AC2 (by script), M-AC5 | not started |
| 5 | Web test harness and pure logic | Adds the web test tool (Vitest) and the small, UI-free pieces the crawl page is built from: page routing, invite links, saved session, reconnect timing, applying events, and the live connection. Each has tests. | Crawl links (`/c/<id>`) open a placeholder page. The map at `/` works as before. `npm test` runs the new web tests. | M-AC1 and M-AC2 (the browser-side logic, tested without a browser) | not started |
| 6 | Start a crawl, the join flow, the invite link and the member list (web) | The "Start a crawl" button on the map, and a crawl page that shows the title, an invite link to copy, a join form for guests, and the member list. No live updates yet. | In a browser you can start a crawl, open the invite link in another window, join, and see both members after a refresh. | None on its own. It gets two people into one crawl, which M-AC1 needs. | not started |
| 7 | Candidates, voting and the live tally with reconnect (web) | The café search and "Add" buttons, the shortlist with up and down vote buttons, and the live tally that updates without a reload. A status pill shows "Live" or "Reconnecting…". | Two browser windows on the same crawl see each other's votes almost instantly. Restarting the realtime service makes the page recover on its own. | M-AC1 and M-AC2 (in a real browser) | not started |

## 1. Problem statement

Today Bean There is a map for one person. You can filter cafés and see nearby activities, but you can't plan with friends. A host who wants to take a group out has no way to share a plan, collect each friend's hobbies, or let the group choose a café together.

This milestone fixes that. One person makes a crawl and shares a link. Friends join as guests, add their hobbies, and vote on cafés. Everyone sees the votes change live.

"Solved" looks like this from the user's side. A host clicks "Start a crawl" and sends a link. Guests join with just a name, with no accounts. Everyone adds cafés and votes on them. Every open page shows the count change within a second, and recovers on its own if the live connection drops.

For the demo, this is the step that turns a café map into a group app. It also lays down the crawl data and the live channel that M3 (ranking cafés for the group) and M4 (the planner) build on.

## 2. What changes in the repo

This milestone adds two new running services (Redis and a "realtime" service), four database tables, five api endpoints and a new crawl page in the web app. The api saves each change in the database, then announces it through Redis. The realtime service passes those announcements on to every browser watching that crawl. Everything M1 built keeps working unchanged.

**New:**
- **Containers** (each container is one running service in Docker Compose):
  - `redis`, using the image `redis:7-alpine` (open question OQ-18, which image tag to use). Redis is a small, fast server. Here we only use its **pub/sub** feature: one program *publishes* a message on a named *channel*, and every program *subscribed* to that channel receives it straight away. Nothing is stored.
  - `realtime`, a new FastAPI app in `services/realtime`. It serves a **WebSocket** at `/ws/crawls/{crawl_id}`. A WebSocket is a connection the page keeps open, so the server can push updates to the page at any time instead of the page asking again and again.
- **Tables:** `crawls`, `crawl_members`, `crawl_candidates` and `votes`. They are created by a schema file that the api runs at startup. The file is **idempotent**, which means running it again changes nothing, so it is safe to run on every start.
- **Endpoints** (URLs the api answers):
  - `POST /api/crawls`: create a crawl.
  - `POST /api/crawls/{id}/join`: join a crawl as a guest.
  - `POST /api/crawls/{id}/candidates`: add a café to the crawl's shortlist.
  - `POST /api/crawls/{id}/votes`: vote a café up or down.
  - `GET /api/crawls/{id}`: read everything about a crawl.
  - On the realtime service: `GET /healthz` (a health check, explained below) and `WS /ws/crawls/{crawl_id}` (the live connection).
- **Tokens.** A token is a short string the browser keeps and sends back to prove something. There are two kinds, both signed with **HMAC**. HMAC is a standard way to "sign" a piece of text with a secret key, so that anyone who changes the text can't produce a matching signature without the key. The key is the env var `SECRET_KEY`. The tokens are **stateless**: nothing is stored in the database; the api just re-checks the signature.
  - A **member token** proves "I am member 12 of crawl X". Guests get one when they join, and send it with every vote.
  - An **invite token** proves "I was given the share link for crawl X". It is part of the share link.
- **A versioned event format.** Every Redis message carries `"v": 1`. From M2 on, M3 and M4 depend on this format, so it becomes fixed.
- **Web:** a "Start a crawl" button, a `/c/:crawlId` page, a small hand-written router (code that decides which page to show for a URL), and Vitest (a test tool for JavaScript and TypeScript) with unit tests for all new web logic.
- **A scripted live check,** `services/realtime/scripts/live_check.py`. It lets anyone checking the build measure live-update speed and reconnects without a browser.
- **Dependencies:**
  - `redis` (the redis-py library) in the api and realtime services (OQ-2, which Redis client library to use).
  - `websockets` as a realtime development-only dependency, for tests and the live check (OQ-4).
  - `vitest` as a web development-only dependency (OQ-5).
- **Env vars** (settings read from the environment): `SECRET_KEY` (the signing key) and `REDIS_URL` (where Redis is).

**Changed:**
- `docker-compose.yml`: the two new services, the new env vars, and new start-order rules (`depends_on`, which says "don't start this service until that one is ready").
- `services/web/nginx.conf`: nginx is the web server that serves the web app and forwards (**proxies**) some URLs to other services. It gains a `/ws/` rule that forwards live connections to `realtime`. The rule includes the "Upgrade" headers that turn a normal web request into a WebSocket, and it looks up the realtime service's address on each request, so a restarted service is found again.
- `services/api/app/main.py`: at startup (the "lifespan" code that runs when the api starts) the api now applies the schema, reads `SECRET_KEY` and `REDIS_URL`, sets up the publisher (the object that sends events to Redis), and adds the crawl endpoints.
- `services/api/tests/conftest.py` (shared test setup): resets more tables, sets a test `SECRET_KEY`, adds a fake publisher that records events, and adds helpers that create and join crawls.
- Web files `main.tsx`, `App.tsx`, `api.ts`, `styles.css`, `vite.config.ts` and `package.json`.

**Stays the same:**
- The M1 endpoints `GET /api/cafes`, `/api/cafes/{id}`, `/api/cafes/{id}/nearby`, `/api/filters` and `/api/healthz` keep exactly the same requests and responses. `GET /api/healthz` still returns exactly `{"status": "ok", "places": N}`, because the M1 test `test_healthz` checks that exact shape.
- The `places` and `ingest_runs` tables don't change, and neither does `db/init/001_schema.sql`.
- The env vars `POSTGRES_*`, `WEB_PORT` and `API_PORT` keep their meaning.
- The map at `/` behaves as before. The existing api response models and the M1 web functions for calling the api don't change.
- Why this matters: the map is the working demo today, and M3 builds on the same endpoints. Breaking them would break both.

**Out of scope** (deliberately not done here):
- Any Cohere call, ranking, the planner, user accounts and logins. Ranking is M3, the planner is M4, and accounts are not planned.
- Following from that, or put off for later:
  - the "Best for our group" sort and "vibe votes" (M3);
  - broadcasting a finished plan over the live channel (M4);
  - removing a candidate café, clearing a vote, deleting or editing a crawl (not planned yet);
  - tokens that expire or can be cancelled, and rate limiting (not planned yet);
  - a map on the crawl page, and an "Add to crawl" button on the M1 café card (OQ-17; members add cafés with a search box instead).

## 3. Context

Before reading the detail, a builder or reviewer needs to know four things. First, the database is the source of truth; Redis only carries announcements, and losing one is harmless because pages reload the crawl when they reconnect. Second, there are no accounts: who you are is proven by a signed member token kept in your browser. Third, the api and the realtime service never talk to each other directly; they only meet through Redis. Fourth, every check in this spec goes through nginx on `WEB_PORT`, because on the dev machine host port 8000 is taken and the api uses `API_PORT=8001`.

### 3.1 Files changed

All paths are from the repo root.

| File | New or changed | What changes, in plain words | Slice |
|---|---|---|---|
| `services/api/app/schema.sql` | new | The SQL that creates the four new tables and their indexes (the columns are listed in 3.2, "Schema"). Every statement uses `IF NOT EXISTS`, so running it twice is harmless. | 1 |
| `services/api/app/migrate.py` | new | `apply_schema(conn)`: runs `schema.sql` in one transaction (all or nothing). It first takes a database lock (`SELECT pg_advisory_xact_lock(hashtext('bean-there-schema'))`), so two api processes starting at once can't run it at the same time. | 1 |
| `services/api/app/tokens.py` | new | Token functions with no database access: `new_crawl_id()`, `sign_member`, `verify_member`, `invite_token`, `verify_invite`, and the error `InvalidToken`. | 1 |
| `services/api/app/main.py` | changed | Slice 1: at startup, read `SECRET_KEY` (refuse to start if empty; warn, without printing it, if it is the dev default) and call `apply_schema`. Slice 2: read `REDIS_URL`, set `app.state.publisher`, and add the crawl endpoints with `include_router(crawls.router)`. M1 endpoints don't change. | 1, 2 |
| `services/api/tests/conftest.py` | changed | Slice 1: the test reset now drops the new tables too (`DROP TABLE IF EXISTS votes, crawl_candidates, crawl_members, crawls, places, ingest_runs CASCADE`), then applies `001_schema.sql` as today; it sets `SECRET_KEY=test-secret`. Slice 2: adds a `publisher` fixture (a fake publisher, `RecordingPublisher`, that records events instead of sending them) and the helpers `make_crawl()` and `join()`. M1 fixtures and test places don't change. | 1, 2 |
| `services/api/tests/test_tokens.py` | new | Token tests, with no database. | 1 |
| `services/api/tests/test_schema.py` | new | Tests that the schema can run twice, upgrades an M1 database, and doesn't block deleting places. | 1 (the place-deletion test may land in 3) |
| `services/api/app/events.py` | new | Slice 2: the `Publisher` interface, `RedisPublisher(url)` (which connects to Redis the first time it is used, through `redis.asyncio.from_url`), one function per event type that builds the event, and `publish_safely()`, which logs instead of failing when Redis is down. Slice 3: builders for `candidate_added` and `vote_cast`. | 2, 3 |
| `services/api/app/crawls.py` | new | The crawl endpoints, under `/api/crawls`. Slice 2: create, join, get. Slice 3: candidates, votes, and `current_member`, the shared check that reads and verifies the member token from the request header. | 2, 3 |
| `services/api/app/crawl_queries.py` | new | The SQL queries for crawls. The column name `"when"` is always in quotes, because `when` is a reserved word in SQL. | 2, 3 |
| `services/api/app/models.py` | changed | New request and response shapes (Pydantic models, which describe and validate JSON). Existing models don't change. | 2, 3 |
| `services/api/pyproject.toml`, `services/api/uv.lock` | changed | Add the `redis` library. | 2 |
| `services/api/tests/test_crawls.py` | new | Tests for create, join and get. | 2 |
| `services/api/tests/test_events.py` | new | `test_writes_publish_to_real_redis`: the create and join part in slice 2, the vote part in slice 3. | 2, 3 |
| `services/api/tests/test_votes.py` | new | Tests for candidates, votes and permissions. | 3 |
| `services/realtime/pyproject.toml`, `services/realtime/uv.lock` | new | Dependencies `fastapi`, `uvicorn[standard]` and `redis`. Development-only: pytest, `websockets`, and the same HTTP test client the api uses. | 4 |
| `services/realtime/app/__init__.py`, `services/realtime/app/main.py` | new | At startup, connect to Redis from `REDIS_URL`. Serve the health check `GET /healthz` and the live connection `WS /ws/crawls/{crawl_id}` (both described in 3.2, "Realtime service"). | 4 |
| `services/realtime/Dockerfile` | new | Same pattern as the api image: python:3.13-slim, uv 0.9, a non-root `app` user, `EXPOSE 8000`, a `HEALTHCHECK` that calls `http://localhost:8000/healthz`, and `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers`. | 4 |
| `services/realtime/tests/conftest.py` | new | Skips the tests if `TEST_REDIS_URL` isn't set. Provides a fixture that runs the app with uvicorn in a background thread on a free port. | 4 |
| `services/realtime/tests/test_ws.py` | new | The realtime tests (listed in 3.2, "Tests"). | 4 |
| `services/realtime/scripts/live_check.py` | new | The scripted live check (3.2, "Verification tooling"). | 4 |
| `docker-compose.yml` | changed | Slice 1: api gets `SECRET_KEY`. Slice 2: the `redis` service, api gets `REDIS_URL` and waits for Redis. Slice 4: the `realtime` service, and `web` waits for `realtime`. | 1, 2, 4 |
| `.env.example` | changed | Slice 1: `SECRET_KEY`, with a comment that the value is for development only. Slice 2: `REDIS_URL`. Slice 4: a comment that realtime also uses `REDIS_URL`. | 1, 2, 4 |
| `services/web/nginx.conf` | changed | The new `/ws/` rule that forwards live connections to realtime (3.2, "Infrastructure"). The `/api/` rule doesn't change. | 4 |
| `services/web/package.json`, `services/web/package-lock.json` | changed | Add `vitest` (development only) and the script `"test": "vitest run"`. | 5 |
| `services/web/vite.config.ts` | changed | Tell Vitest to run in plain Node, with no fake browser: `test: { environment: 'node' }` (or a separate `vitest.config.ts`). Add a dev-server-only forward of live connections: `'/ws': { target: process.env.REALTIME_URL ?? 'http://localhost:8002', ws: true }`. | 5 |
| `services/web/src/router.ts` + `router.test.ts` | new | Page routing: `parseRoute`, `navigate`, `useRoute`. | 5 |
| `services/web/src/invite.ts` + `invite.test.ts` | new | Build and read invite links: `buildInviteUrl`, `readInvite`. | 5 |
| `services/web/src/session.ts` + `session.test.ts` | new | Save and load who you are in this crawl, in the browser's localStorage (3.2, "Web", the session). | 5 |
| `services/web/src/backoff.ts` + `backoff.test.ts` | new | `nextDelay(attempt)`: how long to wait before the next reconnect try. | 5 |
| `services/web/src/crawlState.ts` + `crawlState.test.ts` | new | The crawl data types, plus `applyEvent` (update the page's data from one event) and `fromDetail` (build it from the full crawl). May be touched again in slice 7 if needed. | 5 (7) |
| `services/web/src/liveSocket.ts` + `liveSocket.test.ts` | new | The live connection: `createLiveSocket({url, onEvent, onStatus, onResync, WebSocketImpl, timers, random})`. The WebSocket class, timers and random source are passed in, so tests can use fakes. | 5 |
| `services/web/src/main.tsx` | changed | Render `<Root/>`, which shows `App` (the M1 map) or `CrawlPage` depending on the URL. | 5 |
| `services/web/src/components/CrawlPage.tsx` | new | Slice 5: a placeholder. Slice 6: header, invite link, join form, member list. Slice 7: candidate cafés, voting, live tally. | 5, 6, 7 |
| `services/web/src/api.ts` + `api.test.ts` | changed / new test | Crawl types and the functions `createCrawl`, `joinCrawl`, `getCrawl`, `addCandidate`, `vote`, plus an `ApiError` that carries the HTTP status. M1 functions don't change. | 6 (7) |
| `services/web/src/App.tsx` | changed | The "Start a crawl" button and the `StartCrawl` form, in the map's sidebar only. | 6 |
| `services/web/src/components/StartCrawl.tsx` | new | The form to create a crawl (3.2, "Web"). | 6 |
| `services/web/src/components/JoinForm.tsx` | new | The form a guest uses to join (3.2, "Web"). | 6 |
| `services/web/src/components/CandidateList.tsx` | new | The shortlist of cafés, with up and down buttons, counts, and the "rule-based guess" note. | 7 |
| `services/web/src/components/CafePicker.tsx` | new | Café search (`GET /api/cafes?q=`) with "Add" buttons. | 7 |
| `services/web/src/styles.css` | changed | Styles for the new screens. | 6, 7 |

Not changed: `db/init/001_schema.sql`, `services/api/app/queries.py`, `services/api/Dockerfile` (it already copies the whole `app/` folder, so `schema.sql` ships with it), `services/api/tests/test_api.py`, everything in `services/ingest`, and `services/web/Dockerfile`.

### 3.2 How it works (interfaces and design)

**The main flow, step by step.** Here is what happens when a host starts a crawl and a friend votes.

1. The host clicks "Start a crawl" on the map, fills in a title and their name, and submits. The api creates the crawl, adds the host as its first member, and returns two tokens: the host's member token and the crawl's invite token. The browser saves them and opens the crawl page, `/c/{crawl_id}`.
2. The crawl page shows an invite link. The link contains the invite token after a `#`, in the part of the URL called the *fragment*. Browsers never send the fragment to the server, so the token stays out of server logs.
3. The host sends the link to a friend. The friend opens it, types a name and picks some hobbies. The api checks the invite token and returns the friend's own member token.
4. Each open crawl page opens a WebSocket to the realtime service. Realtime subscribes to the Redis channel for that crawl, then tells the page "subscribed". The page then reloads the full crawl from the api. This reload is called a **resync**: it catches anything the page missed while it wasn't connected.
5. A member searches for a café and adds it. They tap the up arrow. The browser sends the vote to the api, with the member token in the request header.
6. The api checks the token, saves the vote and works out the new count for that café (the **tally**), all in one database transaction. After the transaction is saved, it publishes a `vote_cast` event on the crawl's Redis channel.
7. Redis delivers the event to realtime, which passes it, unchanged, down every WebSocket watching that crawl.
8. Each page applies the event to what it shows. Everyone sees the new count, usually well under a second after the tap.
9. If the realtime service restarts, each page's WebSocket closes. The page shows "Reconnecting…" and tries again after a short wait that grows each time (this is called **backoff**). When it reconnects it gets "subscribed" again, resyncs, and shows "Live".

The api never talks to realtime directly. The technical version of the same flow:
1. A browser calls `POST /api/crawls/{id}/votes` through nginx to the api.
2. The api upserts the vote and computes the tally in one transaction, commits, then runs `PUBLISH crawl:{id}`. (An **upsert** inserts a row, or updates it if one already exists.)
3. Redis delivers the message to `realtime`, which holds one Redis subscription per WebSocket.
4. `realtime` forwards it through the nginx `/ws/` proxy to every browser on that crawl.
5. Each browser runs `applyEvent` and re-renders.

The detail below is what other code depends on. Requirements are labelled R1 to R28 so tests and reviews can point at them, but every label is explained where it is used. (R5, the env vars, is in 3.3.)

#### Infrastructure

In plain words: two new containers, both private to the Docker network, started in the right order, with nginx forwarding live connections to realtime.

A **healthcheck** is a small command Docker runs every few seconds to decide whether a service is working ("healthy"). Other services can wait until it passes.

- **R1, the Redis container.** `docker-compose.yml` gains a `redis` service (`redis:7-alpine`, OQ-18). Its healthcheck is `redis-cli ping`. It uses `restart: unless-stopped` (Docker restarts it if it crashes). It publishes no host port, so it can't be reached from outside Docker.
- **R2, the realtime container.** A new `realtime` service, built from `./services/realtime`, runs a FastAPI app on container port 8000. It publishes no host port. Its Docker `HEALTHCHECK` calls `GET /healthz`. It waits for Redis to be healthy (`depends_on: redis: service_healthy`) and uses `restart: unless-stopped`.
- **R3, start order.** `api` now also waits for Redis to be healthy, as well as waiting for `ingest` to finish (`ingest: service_completed_successfully`). `web` now also waits for `realtime` to be healthy, as well as `api`.
- **R4, the nginx `/ws/` rule.** nginx forwards `location /ws/` to `realtime:8000`. A WebSocket starts as a normal web request that asks to be "upgraded", so the rule uses `proxy_http_version 1.1`, `Upgrade $http_upgrade` and `Connection "upgrade"`. It sets `proxy_read_timeout 3600s` so quiet connections aren't cut after a minute. It looks up realtime's address at request time (`resolver 127.0.0.11 valid=10s ipv6=off;` plus a variable in `proxy_pass`; 127.0.0.11 is Docker's built-in DNS). Reason: when the realtime container is restarted or recreated it may get a new address, and nginx must find it again.

#### Schema

In plain words: four new tables hold crawls, members, the cafés on each crawl's shortlist (the **candidates**), and votes. The api creates them itself on startup, so existing databases upgrade without being wiped.

- **R6, the schema runs at api startup.** The api applies `services/api/app/schema.sql` at startup, in one transaction, guarded by a database lock (`pg_advisory_xact_lock`) so two starts can't clash. Every statement is idempotent (`CREATE ... IF NOT EXISTS`). It succeeds on a fresh database, on an M1 database, and when run twice in a row. Reason: existing M1 databases get the new tables without `docker compose down -v` (which deletes all data), and the table definitions live in one place (OQ-1).
- **R7, the table columns.** The milestone's scope names these columns: `crawls` (id, title, when, host_name, created_at); `crawl_members` (crawl_id, name, interests text[], vibe_text); `crawl_candidates` (crawl_id, place_id); `votes` (crawl_id, member_id, place_id, value -1 or 1). Every one keeps its name. The only extra columns are the ones marked **added** (OQ-24 asks the owner to approve them).
  - `crawls`:
    - `id text PK`: a 12-character random id using letters, digits, `_` and `-`, so it is safe in URLs and hard to guess. It is checked by `CHECK (id ~ '^[A-Za-z0-9_-]{12}$')`.
    - `title text NOT NULL`, 1 to 80 characters.
    - `"when" timestamptz NULL`: an optional date and time. Quoted, because `when` is a reserved word in SQL (OQ-14).
    - `host_name text NOT NULL`.
    - `created_at timestamptz NOT NULL DEFAULT now()`.
  - `crawl_members`:
    - **added** `id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY`: a number for each member, which votes need to refer to.
    - `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE` (if a crawl is deleted, its members go too).
    - `name text NOT NULL`.
    - `interests text[] NOT NULL DEFAULT '{}'`: the member's hobbies.
    - `vibe_text text NOT NULL DEFAULT ''`: a short free-text note, like "quiet corner".
    - **added** `is_host boolean NOT NULL DEFAULT false`.
    - **added** `joined_at timestamptz NOT NULL DEFAULT now()`.
    - A `UNIQUE (crawl_id, id)` constraint (so votes can refer to "this member of this crawl"), and a unique index on `(crawl_id, lower(name))` so two members of one crawl can't share a name, ignoring case.
  - `crawl_candidates`:
    - `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE`.
    - `place_id text NOT NULL`.
    - **added** `added_by bigint NULL REFERENCES crawl_members(id) ON DELETE SET NULL`: who added it.
    - **added** `added_at timestamptz NOT NULL DEFAULT now()`.
    - `PRIMARY KEY (crawl_id, place_id)`, so a café is on a crawl's list at most once.
    - There is **no foreign key to `places`** (a foreign key is a database rule that a referenced row must exist). Reason: ingest reloads café data with `DELETE FROM places`, and such a rule would make that fail.
  - `votes`:
    - `crawl_id text NOT NULL`, `member_id bigint NOT NULL`, `place_id text NOT NULL`.
    - `value smallint NOT NULL CHECK (value IN (-1, 1))`: -1 is a down vote, 1 is an up vote.
    - **added** `updated_at timestamptz NOT NULL DEFAULT now()`.
    - `PRIMARY KEY (crawl_id, member_id, place_id)`: one vote per member per café.
    - `FOREIGN KEY (crawl_id, member_id) REFERENCES crawl_members (crawl_id, id) ON DELETE CASCADE`: the voter must be a member of that crawl.
    - `FOREIGN KEY (crawl_id, place_id) REFERENCES crawl_candidates (crawl_id, place_id) ON DELETE CASCADE`: you can only vote on a café that is on that crawl's list.
- **R8, ingest still works.** Reloading café data with `docker compose run --rm ingest --force` still succeeds when crawls with candidates and votes exist.

#### Tokens

In plain words: a member token is "crawl X, member 12" plus a signature; an invite token is just a signature of the crawl id. Only someone with `SECRET_KEY` (the api) can make a valid one, so any change to a token makes it fail.

- **R9, the member token.** It is `b64u(payload) + "." + b64u(sig)`, where:
  - `payload = f"{crawl_id}.{member_id}"` (UTF-8 text);
  - `sig = HMAC-SHA256(key=SECRET_KEY, msg=b"member:" + payload)`;
  - `b64u` is URL-safe base64 (a way to write bytes as letters and digits) with no `=` padding.

  Checking uses `hmac.compare_digest`, which takes the same time whether the signature is nearly right or totally wrong, so attackers can't guess it bit by bit. A token is rejected if it isn't exactly 2 parts separated by a dot, has bad base64, has a bad signature, has a crawl id that isn't a valid 12-character id, or has a member id that isn't a positive whole number.
- **R10, the invite token.** It is `b64u(HMAC-SHA256(key=SECRET_KEY, msg=b"invite:" + crawl_id))`, 43 characters long. The same crawl always gives the same invite token, and nothing is stored (OQ-8). The `member:` and `invite:` prefixes inside the signature keep the two kinds apart, so neither can be used as the other.
- **R11, how tokens are sent.** Member tokens go in the request header `Authorization: Bearer <member_token>` (the standard header for "here is my proof of identity"). Invite tokens go in the body of the join request. The share link carries the invite in the URL fragment: `/c/{crawl_id}#invite={invite_token}`. Reason: browsers don't send the fragment to the server, so the token stays out of access logs.
- Tokens don't expire in M2 (OQ-9). A member token stays valid until `SECRET_KEY` changes.

Function signatures in `app/tokens.py`: `new_crawl_id()`, `sign_member(secret, crawl_id, member_id)`, `verify_member(secret, token) -> (crawl_id, member_id)` (raises `InvalidToken`), `invite_token(secret, crawl_id)`, `verify_invite(secret, crawl_id, token) -> bool`.

#### Endpoints: shared rules

In plain words: all endpoints share one error format, one order of checks, and a few JSON shapes. HTTP status codes used here: **200** OK, **201** created, **401** "we don't know who you are" (no token or a bad one), **403** "we know who you are, but you can't do that", **404** not found, **409** conflict (a limit is reached or the name is taken), **422** the request body is invalid.

- Every error uses FastAPI's default body, `{"detail": ...}`.
- A path `{id}` that isn't a valid 12-character crawl id (`^[A-Za-z0-9_-]{12}$`) returns 404.
- For write endpoints, checks run in this order: **401** (token missing, malformed, tampered, or its member no longer exists) → **403** (the token is valid but belongs to another crawl, or the body's `member_id` isn't the token's member) → **404** (crawl not found) → **409** (limit or conflict) → **422** (validation). Body validation by FastAPI can return 422 at any point, so tests aimed at the token rules send valid bodies.

Shared JSON shapes:
- `Member`: `{"id": 12, "name": "Ben", "interests": ["books"], "vibe_text": "quiet corner", "is_host": false, "joined_at": "2026-12-14T18:00:00Z"}`
- `Candidate` (a café on the shortlist, with its votes counted): `{"place_id": "...", "name": "...", "address": "...|null", "locality": "...|null", "style": "independent", "price_tier": 2, "vibes": ["cozy"], "attr_source": "rules", "lon": -79.39, "lat": 43.64, "added_by": 12, "added_at": "...", "up": 1, "down": 0, "score": 1}`
- `Tally`: `{"place_id": "...", "up": 1, "down": 0, "score": 1}`, where `score = up - down`.
- `Vote`: `{"member_id": 12, "place_id": "...", "value": 1}`
- `CrawlDetail` (everything about a crawl): `{"id", "title", "when": "ISO-8601|null", "host_name", "created_at", "members": [Member], "candidates": [Candidate], "votes": [Vote]}`. Members are ordered by `joined_at, id`. Candidates are ordered by `added_at, place_id`. Reason: a stable order, so rows don't jump around while people vote. A candidate whose café no longer exists in `places` (for example after a data reload) is left out, along with its votes.

Input checks shared by create and join:
- `name` and `host_name`: spaces trimmed, 1 to 40 characters.
- `title`: spaces trimmed, 1 to 80 characters.
- `vibe_text`: up to 280 characters, default `""`.
- `interests`: up to 10 items, each matching `^[a-z_]{1,32}$` (lowercase letters and underscores), duplicates removed, default `[]` (OQ-15).
- `when`: an ISO-8601 date and time with a time zone offset, or null.

Limits (OQ-16): 20 members and 50 candidate cafés per crawl.

#### Endpoints

- **R12, create a crawl: `POST /api/crawls`.** No token needed.
  - Request: `{"title": str, "when": str|null, "host_name": str, "interests": [str], "vibe_text": str}`.
  - **201**: `{"crawl": CrawlDetail, "member_id": int, "member_token": str, "invite_token": str, "invite_path": "/c/{id}#invite={invite_token}"}`.
  - The host is added as the first member with `is_host=true`, using `host_name`, `interests` and `vibe_text` (OQ-10).
  - Publishes `crawl_created`.
  - **422** on invalid input.
- **R13, join a crawl: `POST /api/crawls/{id}/join`.** No member token needed; the invite token is the proof.
  - Request: `{"invite_token": str, "name": str, "interests": [str], "vibe_text": str}`.
  - **201**: `{"member": Member, "member_token": str}`.
  - Publishes `member_joined`.
  - Errors: **401** if the invite token is wrong or belongs to another crawl; **404** if the crawl doesn't exist (checked after the invite, since an invite can only be valid for a well-formed id); **409** if the name is already taken in this crawl, ignoring case (OQ-13), or the crawl already has 20 members; **422** on invalid input.
- **R14, add a candidate café: `POST /api/crawls/{id}/candidates`.** Needs a member token. **Any member** may add cafés (OQ-11).
  - Request: `{"place_id": str}`.
  - **201** with the new `Candidate` (up, down and score all 0), and it publishes `candidate_added`.
  - **200** with the existing `Candidate` if the café is already on the list. No event is published, because nothing changed. This makes adding **idempotent**: doing it twice has the same effect as once.
  - Errors: 401, 403, 404; **409** if the crawl already has 50 candidates; **422** if `place_id` isn't an existing café (`kind='cafe'`).
- **R15, vote: `POST /api/crawls/{id}/votes`.** Needs a member token.
  - Request: `{"member_id": int, "place_id": str, "value": -1|1}`. `member_id` is required and must be the token's own member, or the answer is **403**.
  - Upserts on `(crawl_id, member_id, place_id)`, so each member has one vote per café. Voting again replaces the value.
  - **200**: `{"vote": Vote, "tally": Tally}`.
  - Always publishes `vote_cast`, even if the value didn't change.
  - Errors: 401, 403, 404; **422** if `value` isn't -1 or 1 (0, 2 and text are rejected), or if `place_id` isn't on this crawl's list.
  - There is no way to clear a vote in M2 (OQ-12).
- **R16, read a crawl: `GET /api/crawls/{id}`.** No token needed (OQ-7). **200** with `CrawlDetail`. **404** for an unknown or malformed id.

#### Events (a fixed interface from M2 on)

In plain words: after each successful write, the api sends one small JSON message on the crawl's Redis channel. The format is versioned and fixed, because later milestones rely on it.

- **R17, event format.** After the database change is saved (committed), each write runs `PUBLISH crawl:{crawl_id} <json>`. The JSON is compact UTF-8. Every event has `"v": 1` (the format version), `"type"`, `"crawl_id"` and `"ts"` (the time, ISO-8601 in UTC) (OQ-23). The types are:
  - `crawl_created`: `{"v":1,"type":"crawl_created","crawl_id","ts","crawl":{"id","title","when","host_name","created_at"},"member":Member}`
  - `member_joined`: `{"v":1,"type":"member_joined","crawl_id","ts","member":Member}`
  - `candidate_added`: `{"v":1,"type":"candidate_added","crawl_id","ts","candidate":Candidate}`
  - `vote_cast`: `{"v":1,"type":"vote_cast","crawl_id","ts","vote":Vote,"tally":Tally}`

  Later milestones may add new types, but must not change these.
- **R18, a failed publish doesn't fail the write.** If publishing fails (for example, Redis is down), the api logs a warning and still returns its success code (OQ-20). Reason: the database is the source of truth, and pages catch up through the resync described under "Web" below.
- **R19, one publisher.** All publishing goes through one `Publisher` object on `app.state.publisher`, with the method `async publish(crawl_id: str, event: dict) -> None`. In production it uses `redis.asyncio`. Tests swap in a fake that records events. Each event type has one builder function in `events.py`, so each shape is defined in one place.

#### Realtime service

In plain words: realtime is a relay. It accepts a browser's WebSocket for one crawl, listens on that crawl's Redis channel, and passes every message on unchanged.

WebSocket close codes used here: **1008** means "policy violation" (we refused the request), and **1011** means "server error" (something broke on our side, so try again).

- **R20, health check.** `GET /healthz` returns `200 {"status":"ok"}` when Redis answers a `PING`, and `503 {"status":"redis_unavailable"}` when it doesn't. So Docker only calls realtime healthy when it can actually deliver events.
- **R21, the live connection `WS /ws/crawls/{crawl_id}`.**
  - If `crawl_id` isn't a valid 12-character id, the connection is closed with **1008** before it is accepted.
  - Otherwise realtime accepts it and subscribes to `crawl:{crawl_id}`, with one Redis subscription per connection (OQ-21). **Only after Redis confirms the subscription** does it send `{"v":1,"type":"subscribed","crawl_id":"..."}`. This way, anything published after the page sees "subscribed" is sure to reach it.
  - It then forwards every Redis message on that channel to the browser as a text message, unchanged. It never reads the messages' contents; the only message it builds itself is `subscribed` (OQ-23).
  - Anything the browser sends is read and ignored.
  - When the browser disconnects, realtime unsubscribes. When the Redis connection drops, realtime closes the WebSocket with **1011**, so the browser knows to reconnect.
  - It doesn't check the database. A well-formed id for a crawl that doesn't exist just never receives events.

#### Web

In plain words: the browser keeps a live connection that reconnects by itself, a tiny router for the new page, two forms (start and join), the crawl page, and a saved session so a refresh doesn't lose who you are.

- **R22, the live connection in the browser (`liveSocket.ts`).**
  - The URL is `ws(s)://{location.host}/ws/crawls/{id}`, using `wss` (the encrypted form) when the page is on https.
  - Its status is one of `connecting`, `live`, `reconnecting` and `closed`.
  - Every time it receives `subscribed`, it reloads `GET /api/crawls/{id}` (the resync), so events missed while disconnected are recovered.
  - If the connection closes without the page asking, it reconnects after `nextDelay(attempt)`: the first wait is 500 ms, each later wait doubles, up to a cap of 10 s. Each wait is shifted up or down by up to 20% at random (**jitter**), so many pages don't all reconnect at the same instant. The random source is passed in, so tests can control it. The attempt count goes back to zero on `subscribed`. After the page calls `close()`, it doesn't reconnect.
  - The page shows the status as a small label (a "pill"): "Live" or "Reconnecting…".
- **R23, routing.** A small hand-written router (OQ-6). `/` is the M1 map, unchanged. `/c/:crawlId` is the crawl page. Any other URL, or a crawl URL with a bad id, shows the map. A trailing slash is fine. It changes pages with the browser's `history.pushState` and listens for back and forward with `popstate`. nginx's existing rule `try_files ... /index.html` already serves the app for any URL, so a shared `/c/...` link opens the app.
- **R24, the "Start a crawl" form.** The map's sidebar gets a "Start a crawl" button. It opens a form with a title, an optional date and time, your name, hobby chips (from the interests in `GET /api/filters`, labelled with `INTEREST_LABELS`), and an optional vibe text. On submit it calls `POST /api/crawls`, saves the session (R26, below), and goes to `/c/{id}`.
- **R25, the crawl page `/c/:crawlId`.** It shows:
  - the title, date and host;
  - the live-status pill;
  - an **invite link**: the full URL (the site's origin plus `invite_path`) with a Copy button. Any member who has the invite token sees it;
  - the **member list**: each name, a host badge, and hobby chips;
  - a **join form** (name, hobbies, vibe) when the visitor isn't a member yet and the URL or saved session has an invite token. With no invite token, the page says "Ask the host for an invite link" and is read-only;
  - the **candidate cafés**, each with up and down buttons (your current vote highlighted), the up, down and score counts, and a "rule-based guess" note when `attr_source === 'rules'` (the café's tags were guessed by rules, not confirmed);
  - for members, a **café search box** that calls `GET /api/cafes?q=` with a small limit and shows "Add" buttons (OQ-17);
  - a **live tally**: `candidate_added`, `member_joined` and `vote_cast` events update the page without a reload. Tapping the vote you already chose does nothing (OQ-12).
- **R26, the saved session.** The browser's localStorage (small storage that survives a page reload) holds, under the key `beanthere:crawl:{crawlId}`, the JSON `{"memberId": number, "memberToken": string, "inviteToken": string, "name": string}`. A guest who opens an invite link has `inviteToken` saved before joining. If any api call returns 401, the page deletes `memberId` and `memberToken` (keeping `inviteToken`) and shows the join form again.
- **R27, web tests.** Vitest is set up: `npm test` runs `vitest run`, in plain Node with no fake browser. These UI-free modules have unit tests: router, invite link, session storage, backoff, event handling, live socket, and the crawl api client. `npm run build` passes. Screen components are covered by `npm run build` and the manual browser checks; there is no fake browser (jsdom) or component testing library (OQ-5).

#### Verification tooling

In plain words: a script that acts like two people on a real running stack, so anyone can measure live speed and reconnects without opening a browser.

- **R28, `services/realtime/scripts/live_check.py`.** It uses Python's built-in `urllib` and the `websockets` library (development-only). It runs against a running stack.
  - **Default mode:** it finds 2 cafés with `GET /api/cafes?limit=2`, creates a crawl with host "Ana", joins "Ben" with the invite, and adds a candidate. It opens two WebSockets through nginx, A for Ana and B for Ben, and waits for `subscribed` on both. Then Ben votes +1, and it times how long A takes to receive the matching `vote_cast`. Then Ana votes -1, timed to B. It prints both times and exits with code 0 (success) only if both are under 1.0 s.
  - **`--restart` mode:** the same setup, then one WebSocket. It runs `docker compose restart realtime` (from the repo root) and reconnects using the same backoff timings as the web page. After the next `subscribed` it casts a vote and checks the event arrives. It prints how long reconnecting took, and exits 0 only if it reconnected and received the event within 30 s.
  - **Options:** `--base`, the site address (default `http://localhost:8080`, matching `WEB_PORT`). The script never prints tokens.

#### Tests (full list)

In plain words: these are every automated test this milestone adds, grouped by file. Each name says what it checks.

`services/api/tests/test_tokens.py` (no database):
- `test_member_token_round_trip`: a token signed for a member checks out as that member.
- `test_tampered_signature_rejected`
- `test_swapped_member_id_rejected`
- `test_malformed_tokens_rejected` (run for each of: `""`, `"abc"`, `"a.b.c"`, not base64, a member id that isn't a number, a bad crawl id)
- `test_other_secret_rejects`: a token signed with a different key fails.
- `test_invite_token_verifies_only_for_its_crawl`
- `test_invite_token_is_not_a_member_token`
- `test_member_token_is_not_an_invite`

`services/api/tests/test_schema.py`:
- `test_apply_schema_is_idempotent`
- `test_apply_schema_on_m1_database_adds_tables`
- `test_deleting_places_with_candidates_does_not_fail` (runs in a transaction that is undone at the end, so the M1 test data still has 7 places)

`services/api/tests/test_crawls.py`:
- `test_create_crawl_returns_tokens_and_host_member`
- `test_create_crawl_validation_422`
- `test_create_publishes_crawl_created`
- `test_get_crawl_snapshot`
- `test_get_unknown_or_malformed_crawl_404`
- `test_join_with_invite_returns_member_token`
- `test_join_publishes_member_joined`
- `test_join_with_bad_invite_401`
- `test_join_with_other_crawls_invite_401`
- `test_join_unknown_crawl_404`
- `test_join_duplicate_name_409`
- `test_join_member_cap_409`

`services/api/tests/test_votes.py`:
- `test_add_candidate_any_member_201`
- `test_add_candidate_publishes_candidate_added`
- `test_add_candidate_duplicate_200_no_event`
- `test_add_candidate_rejects_non_cafe_422`
- `test_candidate_cap_409`
- `test_vote_upsert_and_tally`
- `test_vote_publishes_vote_cast_with_tally`
- `test_vote_value_must_be_plus_or_minus_one`
- `test_vote_on_non_candidate_422`
- `test_missing_token_401`
- `test_tampered_member_token_is_401` (a changed signature character, a swapped member id with the old signature, and a cut-short token, each on both `/candidates` and `/votes`)
- `test_invite_token_as_bearer_401`
- `test_cannot_vote_as_another_member_403`
- `test_token_from_other_crawl_403`
- `test_vote_succeeds_when_publish_fails`

`services/api/tests/test_events.py`:
- `test_writes_publish_to_real_redis` (needs `TEST_REDIS_URL`; listens on Redis with redis-py, creates a crawl and votes, and checks the event JSON)

`services/realtime/tests/test_ws.py` (uses a real Redis through `TEST_REDIS_URL`; a fixture runs the app under uvicorn in a background thread on a free port; tests connect with `websockets` and use `asyncio.wait_for` time limits so a failure can't hang forever):
- `test_healthz_ok`
- `test_healthz_503_when_redis_down` (`REDIS_URL` pointed at a port nothing listens on)
- `test_subscribed_message_on_connect`
- `test_published_event_reaches_connected_client` (after `subscribed`, publishes with a separate Redis client and checks the exact JSON arrives within 1 s)
- `test_two_clients_same_crawl_both_receive`
- `test_events_are_isolated_per_crawl`
- `test_malformed_crawl_id_closed_1008`
- `test_client_disconnect_unsubscribes` (Redis's subscriber count for `crawl:{id}`, from `PUBSUB NUMSUB`, goes back to 0)
- `test_redis_loss_closes_socket_1011` (cuts realtime's Redis connection with `CLIENT KILL TYPE pubsub` on the test Redis)

`services/web/src/*.test.ts` (Vitest; these are the test group and test names):
- `router.test.ts`, `parseRoute`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok"
- `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"
- `session.test.ts` (uses an in-memory stand-in for localStorage): "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null"
- `backoff.test.ts`, `nextDelay`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%"
- `crawlState.test.ts`, `applyEvent`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types"
- `liveSocket.test.ts` (uses a fake WebSocket class and fake timers): "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https"
- `api.test.ts` (replaces `fetch` with a stub): "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status"

### 3.3 Constraints and assumptions

In plain words: use only the project's fixed tools, keep secrets out of logs, test against real Postgres and Redis (never fake ones), and don't break M1.

**Stack and rules**
- Only the project's fixed stack: Python 3.13 with uv, FastAPI and psycopg 3 for the api and realtime; React 19, TypeScript and Vite for the web app, served by nginx; Postgres 17 with PostGIS; and Redis 7, which is new in M2. Tests run on the host with `uv run --python 3.13`, matching the Python version in the Docker images.
- New dependencies, each with its own open question for the owner:
  - `redis` (redis-py, including its asyncio support) in the api and realtime, to publish and subscribe (OQ-2);
  - `websockets` as a realtime development-only dependency, for tests and the live-check script. It is already installed as part of `uvicorn[standard]`; this just declares it (OQ-4);
  - `vitest` as a web development-only dependency, to test web logic (OQ-5).

  Nothing else is new: no react-router, no fakeredis (a fake in-memory Redis), and no jsdom (a fake browser).
- Pick a Vitest version that supports the installed Vite version (`vite ^8`). Check with `npm view vitest peerDependencies`.
- No Cohere calls in M2. No outside services, and no outside URLs beyond the map tiles M1 already uses (OpenFreeMap).
- Every long-running service has a healthcheck. `docker compose up --build` works after every slice.
- Secrets come from env vars and are never logged. The api never prints `SECRET_KEY`, and `live_check.py` never prints tokens.
- The UI says when café data is a rule-based guess (`attr_source = 'rules'`).

**Env vars (R5)**
- `SECRET_KEY` (api): the key that signs every token. Compose uses `${SECRET_KEY:-dev-insecure-change-me}`, which means "use the env var if set, otherwise this dev default". `.env.example` has the same value with the comment "dev only; production must set a long random value, e.g. `openssl rand -hex 32`". The api refuses to start if it is empty, and logs a warning (without the value) if it equals the dev default. There is no `APP_ENV` setting in M2 (OQ-22). Changing the key makes every existing member and invite token invalid.
- `REDIS_URL` (api and realtime): where Redis is. Compose uses `${REDIS_URL:-redis://redis:6379/0}`. It is internal and normally not changed.
- Test-only, never in compose: `TEST_DATABASE_URL` (already exists) and `TEST_REDIS_URL` (new). They point the tests at throwaway Postgres and Redis containers.
- No host port is hard-coded. `API_PORT` and `WEB_PORT` work as before. The dev machine has `API_PORT=8001` in `.env` because host port 8000 is busy, so every check goes through `WEB_PORT` (nginx).
- `REALTIME_URL` is read only by the Vite development server's `/ws` forward (default `http://localhost:8002`). It is for development only. Realtime has no host port, so this is only useful when running realtime by hand outside Docker.

**How tests reach real services (OQ-3)**
- api tests use a real PostGIS database through `TEST_DATABASE_URL`, as in M1. Most api tests use the in-process recording publisher; `test_events.py` uses a real Redis through `TEST_REDIS_URL`.
- Realtime tests use a real `redis:7-alpine` container through `TEST_REDIS_URL`. No fakeredis.
- **Skipped tests are not passes.** The api and realtime tests skip themselves when `TEST_DATABASE_URL` or `TEST_REDIS_URL` isn't set. Whoever checks the build must run with both set, using `pytest -rs` (which lists skipped tests and why), and confirm **0 skipped**.
- Web tests run in plain Node with fakes: an in-memory localStorage, a fake WebSocket, fake timers and a stub `fetch`.

**Deployment notes**
- Environments: only local Docker Compose in M2. Deploying to a server is M5.
- `redis` (`redis:7-alpine`): no host port, no volume (no saved data on disk). In M2 it only relays messages, so losing its data is harmless. M3 decides whether to keep data, because its Cohere budget counter must survive restarts (OQ-19).
- `realtime` (built from `services/realtime`): container port 8000, no host port, reachable only through nginx at `/ws/`.
- Start order: `db` (healthy) → `ingest` (finished) and `redis` (healthy) → `api` (healthy; applies `schema.sql`) and `realtime` (healthy) → `web`.
- Healthchecks: `redis` uses `redis-cli ping` in compose. `realtime` uses a Dockerfile `HEALTHCHECK` that calls `/healthz`, which in turn pings Redis. The existing api and web checks don't change.
- Data safety: the database change only adds tables and is safe to run again. M2 never needs `docker compose down -v`.
- nginx: WebSockets need `proxy_read_timeout 3600s`. The `resolver 127.0.0.11` line uses Docker's built-in DNS. In M5, Caddy (the HTTPS server in front of nginx) must also pass WebSocket upgrades for `/ws/`.
- **The M5 deploy must set a real `SECRET_KEY`**, and the deploy step (deploy-worker) must check it isn't the dev default.

**Assumptions about M1**
- `places` has `kind` (`cafe` or `activity`) and the columns that `Candidate` reads. Ingest reloads with `DELETE FROM places` (`services/ingest/ingest/load.py`) and supports `--force`.
- `GET /api/cafes` accepts `q` and `limit`, which the café search and `live_check.py` use.
- `GET /api/filters` returns interest counts, and `labels.ts` has `INTEREST_LABELS`.
- nginx already has `try_files $uri /index.html`, so `/c/...` links open the app.
- The api image has a `HEALTHCHECK` on `/api/healthz`, which `web` already waits for.
- M1 has 10 api tests and 21 ingest tests, which must keep passing unchanged.

**Whole-milestone check.** After every slice is merged, a final check of the whole milestone runs on `main`. As well as every acceptance criterion, it re-runs:
- the `services/ingest` tests (21 tests);
- the `services/api` tests, with both test URLs set and 0 skipped;
- the `services/realtime` tests;
- `npm test` and `npm run build` in `services/web`;
- a fresh `git clone` into a temporary folder, then `docker compose up --build`, with every service healthy.

## 4. Slices

A slice is a small piece of the build, done as its own PR that the owner merges before the next one starts. After every slice, the app must still start with `docker compose up --build`.

The order goes from the inside out. First the data and the security core (slice 1), then the api endpoints (slices 2 and 3), then the live channel (slice 4), and only then the web pages (slices 5 to 7). This way each layer is built on one that is already tested, and the hardest promises (live updates and reconnects) are proven by script before any UI exists.

**Shared setup for the checks below.** These commands start a throwaway Postgres and Redis for the tests, and set a few shell variables:
```bash
docker run -d --name bt-test-pg    -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine
docker run -d --name bt-test-redis -p 6380:6379 redis:7-alpine      # any free host port
export TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres
export TEST_REDIS_URL=redis://localhost:6380/0
B=http://localhost:${WEB_PORT:-8080}    # always go through nginx; the local .env has API_PORT=8001
T=$(mktemp -d)                          # scratch dir for check output
```
"The api test command" below means `cd services/api && uv run --python 3.13 pytest -rs`, with both test URLs exported.

"Manual" below means the check needs a person with a browser. If no browser is available, the checker marks it UNVERIFIED (not passed) and hands it to the owner.

### Slice 1: Schema, migration and tokens (api)
- **In plain words:** this slice creates the four database tables for crawls, and the code that makes and checks the two kinds of signed token. It also makes the api handle its secret key safely.
- **Why this slice, and why now:** every later slice reads or writes these tables and signs or checks these tokens. It needs nothing beyond M1 and adds no new container, so the app stays exactly as healthy as M1 while the data model and the security core are proven on their own.
- **What you can do or see afterwards:** nothing new in the browser. The four new tables appear in the database. The api still starts, survives restarts, and answers `/api/healthz` as before.
- **What gets built:**
  - `schema.sql` with the four tables exactly as listed in 3.2, "Schema", and `apply_schema`, run at api startup under a database lock.
  - Token functions in `tokens.py`: member tokens and invite tokens as described in 3.2, "Tokens".
  - `SECRET_KEY` handling: refuse to start when it is empty, warn on the dev default, never log the value.
  - Test setup changes: reset the new tables between tests, and set a test key.
- **Files:** `services/api/app/schema.sql`, `services/api/app/migrate.py`, `services/api/app/tokens.py`, `services/api/app/main.py`, `services/api/tests/conftest.py`, `services/api/tests/test_tokens.py`, `services/api/tests/test_schema.py`, `docker-compose.yml` (api `SECRET_KEY`), `.env.example`.
- **Done when (acceptance criteria):**
  - **S1-AC1, tables are created safely:** the schema code creates the `crawls`, `crawl_members`, `crawl_candidates` and `votes` tables with all the columns and rules listed in 3.2, "Schema". It works on a new database, on an existing M1 database, and when run twice. *How we check it:* tests run the schema on an empty database twice, and on an M1 database: `test_schema.py::test_apply_schema_is_idempotent`, `::test_apply_schema_on_m1_database_adds_tables`.
  - **S1-AC2, café reloads aren't blocked:** deleting every row in `places` still works when crawl candidates and votes point at those cafés, because there is no database link from candidates to `places`. *How we check it:* a test adds a candidate and a vote, deletes all places, and then undoes it: `test_schema.py::test_deleting_places_with_candidates_does_not_fail`. (This test may land in slice 3 instead.)
  - **S1-AC3, member tokens can't be forged:** a member token checks out as the member it was made for. A token whose signature was changed, whose member id was swapped, that is badly formed, or that was signed with a different key, is rejected. *How we check it:* unit tests try each kind of bad token: `test_tokens.py::test_member_token_round_trip`, `::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`, `::test_malformed_tokens_rejected`, `::test_other_secret_rejects`.
  - **S1-AC4, invite and member tokens stay separate:** an invite token only works for its own crawl. An invite token is never accepted as a member token, and a member token is never accepted as an invite. *How we check it:* unit tests try each swap: `test_tokens.py::test_invite_token_verifies_only_for_its_crawl`, `::test_invite_token_is_not_a_member_token`, `::test_member_token_is_not_an_invite`.
  - **S1-AC5, the secret key is handled safely:** the api won't start with an empty `SECRET_KEY`, warns (without showing it) when it is the dev default, and never writes the key to its logs. *How we check it:* search the api logs for the key value and find nothing: `docker compose logs api | grep -c <SECRET_KEY value>` returns 0. Then start the api with `SECRET_KEY=` set to empty and see it exit instead of becoming healthy.
  - **S1-AC6, existing setups upgrade in place:** on an existing M1 database volume, `docker compose up -d --build` (without wiping data via `down -v`) creates the four tables. The api stays healthy across two restarts, and `GET /api/healthz` keeps its M1 shape. *How we check it:* rebuild, then list the tables: `docker compose exec db psql -U ${POSTGRES_USER:-coffee} -d ${POSTGRES_DB:-coffee} -c '\dt'` shows `crawls, crawl_members, crawl_candidates, votes`. Run `docker compose restart api` twice: the api is healthy and `docker compose logs api` shows no errors. `curl -s $B/api/healthz` returns `{"status":"ok","places":<n>}`.
  - **S1-AC7, nothing broke:** all 10 M1 api tests and the new tests pass, and none were skipped. *How we check it:* the api test command reports all passed, 0 skipped.

### Slice 2: Redis, the publisher, and create / join / get (api)
- **In plain words:** this slice adds Redis, and lets the api create a crawl, let a guest join with the invite, and return a crawl's full details. Creating and joining each announce an event on Redis.
- **Why this slice, and why now:** a crawl and its members must exist before anyone can add cafés or vote, and the event pipeline must exist before realtime has anything to pass on. It uses the tables and tokens from slice 1. It comes before slice 3 so the publisher and the endpoint structure are ready for the voting endpoints, which matter most.
- **What you can do or see afterwards:** with curl you can create a crawl, join it with the invite token, and read it back with two members. If you listen on Redis while doing this, you see the `crawl_created` and `member_joined` events arrive.
- **What gets built:**
  - The `redis` service in compose (3.2, "Infrastructure", R1), and the api waiting for it.
  - `RedisPublisher` behind the `Publisher` interface, the event builders, and the "log and carry on" behaviour when publishing fails (3.2, "Events").
  - `POST /api/crawls` (the host is added automatically as a member), `POST /api/crawls/{id}/join` and `GET /api/crawls/{id}`, with the inputs, limits and errors in 3.2, "Endpoints".
  - Test helpers: the recording publisher, `make_crawl()` and `join()`.
- **Files:** `docker-compose.yml` (redis service, api `REDIS_URL` and `depends_on`), `.env.example`, `services/api/pyproject.toml`, `services/api/uv.lock`, `services/api/app/events.py`, `services/api/app/crawls.py`, `services/api/app/crawl_queries.py`, `services/api/app/models.py`, `services/api/app/main.py`, `services/api/tests/conftest.py`, `services/api/tests/test_crawls.py`, `services/api/tests/test_events.py` (create and join part).
- **Done when (acceptance criteria):**
  - **S2-AC1, Redis runs privately:** the `redis` service is healthy, has no port open on the host, and the api waits for it before starting (`depends_on: redis: service_healthy`). *How we check it:* start the stack with `docker compose up -d --build` and look at `docker compose ps`: `redis` is healthy and shows no published port.
  - **S2-AC2, creating a crawl works:** creating a crawl returns 201 with the crawl, the host's member id, the host's member token, the invite token and the invite path. The host is listed as a member marked as host. A bad request body gets 422. *How we check it:* tests create a crawl and check the response, then send bad bodies: `test_crawls.py::test_create_crawl_returns_tokens_and_host_member`, `::test_create_crawl_validation_422`.
  - **S2-AC3, only people with the link can join:** joining with a valid invite returns 201 with the new member and their member token. A wrong or altered invite, or another crawl's invite, gets 401. An unknown crawl gets 404. A name already used in the crawl (ignoring case), or a 21st member, gets 409. *How we check it:* tests cover each case: `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`, `::test_join_unknown_crawl_404`, `::test_join_duplicate_name_409`, `::test_join_member_cap_409`. Then by hand with curl: joining with the invite from the create call returns 201, joining with the invite altered returns 401, and `GET` then lists 2 members.
  - **S2-AC4, one call loads a crawl:** `GET /api/crawls/{id}` returns the full crawl (members, candidates and votes) in the stable order described in 3.2. An unknown or badly formed id gets 404. *How we check it:* tests read back a crawl and check its contents and order, then try bad ids: `test_crawls.py::test_get_crawl_snapshot`, `::test_get_unknown_or_malformed_crawl_404`.
  - **S2-AC5, writes announce themselves:** creating and joining each publish exactly one event, in the format in 3.2, "Events", on the channel `crawl:{id}`, through a real Redis. *How we check it:* tests with the recording publisher, plus one with a real Redis: `test_crawls.py::test_create_publishes_crawl_created`, `::test_join_publishes_member_joined`, `test_events.py::test_writes_publish_to_real_redis` (create part). Then by hand: start a listener with `(timeout 5 docker compose exec -T redis redis-cli PSUBSCRIBE 'crawl:*' > $T/ev.txt &)`, then create a crawl with `curl -s -XPOST $B/api/crawls -H 'content-type: application/json' -d '{"title":"Check","host_name":"Ana"}'`. It returns 201 with `member_token` and `invite_token`, and `$T/ev.txt` contains `"type":"crawl_created"`.
  - **S2-AC6, all api tests ran and passed:** *How we check it:* the api test command reports 0 failed and 0 skipped.

### Slice 3: Candidates, votes and permissions (api)
- **In plain words:** this slice lets members add cafés to the shortlist and vote on them. The api checks every member token, refuses anyone pretending to be someone else, and announces each change. It is the heart of the milestone's security and voting rules.
- **Why this slice, and why now:** it delivers the "tampered token gets 401" promise (M-AC3) and the "api tests cover join, vote and permissions" promise (M-AC4). It needs members, from slice 2. It finishes the api before realtime and the web pages are built, so they are written against a complete, tested backend.
- **What you can do or see afterwards:** with curl you can add a café to a crawl, vote on it, and see the new count in the response. Changing one character of the token gets 401. Using Ben's token to vote as Ana gets 403.
- **What gets built:**
  - `POST /api/crawls/{id}/candidates` and `POST /api/crawls/{id}/votes` (3.2, "Endpoints").
  - `current_member`, the shared check that reads the `Authorization: Bearer` header and verifies the member token, with the 401 and 403 rules from 3.2, "Endpoints: shared rules".
  - Vote counting (tallies), and the `candidate_added` and `vote_cast` events.
  - A write still succeeds when publishing fails.
- **Files:** `services/api/app/crawls.py`, `services/api/app/crawl_queries.py`, `services/api/app/models.py`, `services/api/app/events.py`, `services/api/tests/test_votes.py`, `services/api/tests/test_events.py`, `services/api/tests/test_schema.py` (the place-deletion test, if not done in slice 1).
- **Done when (acceptance criteria):**
  - **S3-AC1, members build the shortlist:** any member can add a café (201, and a `candidate_added` event is published). Adding the same café again returns 200 with the existing entry and publishes nothing. A place that isn't a café gets 422. A 51st café gets 409. *How we check it:* tests cover each case: `test_votes.py::test_add_candidate_any_member_201`, `::test_add_candidate_publishes_candidate_added`, `::test_add_candidate_duplicate_200_no_event`, `::test_add_candidate_rejects_non_cafe_422`, `::test_candidate_cap_409`. By hand, adding a café with curl and the host's token returns 201.
  - **S3-AC2, one vote per member per café:** a vote is saved, or replaces the member's earlier vote on that café. The response is 200 with the vote and the new count. A `vote_cast` event with the count is always published. A value other than -1 or 1 gets 422, and so does voting on a café that isn't on the list. *How we check it:* tests vote, vote again, and send bad values: `test_votes.py::test_vote_upsert_and_tally`, `::test_vote_publishes_vote_cast_with_tally`, `::test_vote_value_must_be_plus_or_minus_one`, `::test_vote_on_non_candidate_422`. By hand, a +1 vote with curl returns 200 with `up=1` in the tally.
  - **S3-AC3, tampered tokens are refused:** a member token that has been changed in any way (one signature character changed, the member id swapped but the old signature kept, or the token cut short) gets 401 on both adding cafés and voting. *How we check it:* a test tries all three changes on both endpoints: `test_votes.py::test_tampered_member_token_is_401`. By hand, repeat the curl vote with the token's last character changed: **401**.
  - **S3-AC4, writes need a real member token:** a request with no token, or with the invite token sent as if it were a member token, gets 401. *How we check it:* `test_votes.py::test_missing_token_401`, `::test_invite_token_as_bearer_401`.
  - **S3-AC5, no voting as someone else:** a valid token can't be used to vote as a different member (403), and a token from another crawl gets 403. *How we check it:* tests send a valid token with someone else's member id, and a token from a second crawl: `test_votes.py::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`. By hand, Ben's token with Ana's `member_id`: **403**.
  - **S3-AC6, Redis being down never loses a vote:** a write still returns its success code when publishing the event fails. *How we check it:* a test uses a publisher that always fails and checks the vote is still saved and returned: `test_votes.py::test_vote_succeeds_when_publish_fails`.
  - **S3-AC7, reloading café data doesn't break crawls:** `docker compose run --rm ingest --force` (a full reload of the café data) succeeds while candidates and votes exist, and `GET /api/crawls/{id}` still returns 200 afterwards. *How we check it:* run the reload; it exits 0; then `GET` the crawl and get 200. Also `test_schema.py::test_deleting_places_with_candidates_does_not_fail`.
  - **S3-AC8, the whole api is tested against real services:** *How we check it:* the api test command reports 0 failed and 0 skipped, including the real-Redis vote event in `test_events.py::test_writes_publish_to_real_redis`.

### Slice 4: The realtime service and the nginx /ws proxy
- **In plain words:** this slice adds the realtime service, which keeps live connections open to browsers and passes each crawl's events on to everyone watching it. It also teaches nginx to send live connections there, and adds a script that proves the whole live path works.
- **Why this slice, and why now:** this is the live channel the crawl page needs, and it delivers the "a published event reaches a connected client" promise (M-AC5). It needs the api events from slices 2 and 3. It comes before the web pages so live speed and reconnects can be proven by script first, and so the web slices are written against a working `/ws/`.
- **What you can do or see afterwards:** no new page yet. `docker compose ps` shows `realtime` healthy. Running `live_check.py` shows a vote reaching another member's connection in well under a second, and a connection recovering after `docker compose restart realtime`.
- **What gets built:**
  - `services/realtime`: the health check, the WebSocket that forwards events from `crawl:{id}`, the `subscribed` message, and the 1008 and 1011 closes (3.2, "Realtime service").
  - The compose service and its healthcheck, the nginx `/ws/` rule that looks up realtime's address on each request, and `web` waiting for `realtime` (3.2, "Infrastructure").
  - `live_check.py` (3.2, "Verification tooling").
- **Files:** `services/realtime/pyproject.toml`, `services/realtime/uv.lock`, `services/realtime/Dockerfile`, `services/realtime/app/__init__.py`, `services/realtime/app/main.py`, `services/realtime/tests/conftest.py`, `services/realtime/tests/test_ws.py`, `services/realtime/scripts/live_check.py`, `docker-compose.yml`, `services/web/nginx.conf`, `.env.example` (comment on `REDIS_URL` use).
- **Done when (acceptance criteria):**
  - **S4-AC1, health reflects Redis:** `/healthz` returns 200 `{"status":"ok"}` when Redis is up and 503 `{"status":"redis_unavailable"}` when it is down. *How we check it:* one test with Redis running, one with realtime pointed at a port where nothing runs: `test_ws.py::test_healthz_ok`, `::test_healthz_503_when_redis_down`.
  - **S4-AC2, events reach the right browsers:** a connection gets `subscribed` only once the Redis subscription is confirmed. An event published on `crawl:{id}` after that reaches it unchanged within 1 s. Two connections on the same crawl both get it, and a connection on a different crawl doesn't. *How we check it:* tests connect, publish from a separate Redis client, and compare what arrives: `test_ws.py::test_subscribed_message_on_connect`, `::test_published_event_reaches_connected_client`, `::test_two_clients_same_crawl_both_receive`, `::test_events_are_isolated_per_crawl`.
  - **S4-AC3, bad input is refused and nothing leaks:** a bad crawl id is closed with code 1008. When a browser disconnects, its Redis subscription is removed. If the Redis connection is lost, the WebSocket is closed with code 1011 so the browser reconnects. *How we check it:* tests connect with a bad id; disconnect and check Redis's subscriber count drops to 0; and cut realtime's Redis connection: `test_ws.py::test_malformed_crawl_id_closed_1008`, `::test_client_disconnect_unsubscribes`, `::test_redis_loss_closes_socket_1011`.
  - **S4-AC4, the new services are private:** after `docker compose up -d --build`, every service is healthy, and neither `realtime` nor `redis` has a port open on the host. *How we check it:* run `docker compose up -d --build`, then `docker compose ps` shows all services healthy, and `docker compose ps realtime` and `docker compose ps redis` show no host port.
  - **S4-AC5, live votes are fast through the real stack:** on the running stack, through nginx, a vote from one member reaches the other member's live connection in under 1.0 s, in both directions. *How we check it:* run the live-check script in its default mode: `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B`. It exits 0 and prints both times under 1.0 s.
  - **S4-AC6, connections recover after a restart:** after `docker compose restart realtime`, a connection reconnects by itself and receives the next event within 30 s. *How we check it:* run the script in restart mode: `uv run --python 3.13 python scripts/live_check.py --base $B --restart` exits 0.
  - **S4-AC7, nginx finds a recreated realtime:** after the realtime container is recreated (so it gets a new network address), nginx still reaches it. *How we check it:* run `docker compose up -d --force-recreate realtime`, then run the default `live_check.py` again; it still exits 0.
  - **S4-AC8, all realtime tests ran and passed:** *How we check it:* `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs` reports 0 failed and 0 skipped.

### Slice 5: Web test harness and pure logic
- **In plain words:** this slice sets up web testing with Vitest and builds the small, UI-free pieces the crawl page needs: routing, invite links, the saved session, reconnect timing, applying events, and the live connection. Each piece has tests. Crawl URLs now open a placeholder page.
- **Why this slice, and why now:** the project's rules require Vitest tests for web logic. The reconnect and event-handling logic behind the live-votes and auto-reconnect promises (M-AC1 and M-AC2) is easiest to prove with fakes, away from React. Doing it before any screens means slices 6 and 7 only connect tested pieces. It comes after slice 4 because the event formats and the `subscribed` message it relies on are then settled.
- **What you can do or see afterwards:** opening `/c/<id>` shows a placeholder page. The map at `/` works as before. `npm test` runs the new web tests.
- **What gets built:**
  - Vitest, set up to run in plain Node, and the `npm test` script.
  - `router.ts`, `invite.ts`, `session.ts`, `backoff.ts`, `crawlState.ts` and `liveSocket.ts`, behaving as in 3.2, "Web", each with a test file.
  - `main.tsx` shows the M1 `App` for `/` and a placeholder `CrawlPage` for `/c/:id`.
- **Files:** `services/web/package.json`, `services/web/package-lock.json`, `services/web/vite.config.ts`, `services/web/src/router.ts`, `services/web/src/invite.ts`, `services/web/src/session.ts`, `services/web/src/backoff.ts`, `services/web/src/crawlState.ts`, `services/web/src/liveSocket.ts`, their `*.test.ts` files, `services/web/src/main.tsx`, `services/web/src/components/CrawlPage.tsx` (placeholder).
- **Done when (acceptance criteria):**
  - **S5-AC1, web tests and build work:** `npm ci`, `npm test` and `npm run build` all pass in `services/web`. *How we check it:* `cd services/web && npm ci && npm test && npm run build`.
  - **S5-AC2, links open the right page:** the router sends `/` to the map and `/c/<12-character id>` to the crawl page, sends a bad id to the map, and accepts a trailing slash. *How we check it:* `router.test.ts`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok".
  - **S5-AC3, invite links and sessions work:** the invite URL is the site's origin plus the invite path. The invite token is read from `#invite=` in the URL, or is empty when there is none. The saved session loads back correctly for each crawl; clearing the member keeps the invite token; and broken saved data is treated as "no session" instead of crashing. *How we check it:* `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"; `session.test.ts`: "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null".
  - **S5-AC4, reconnect waits are sensible:** the first wait is 500 ms, each wait doubles, waits stop growing at 10 s, and the random shift stays within 20% either way. *How we check it:* `backoff.test.ts`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%".
  - **S5-AC5, events update the page correctly:** a new member or café is added once, even if its event arrives twice. A vote event updates the count and the member's vote, replacing their earlier vote. Events for other crawls, and event types the page doesn't know, are ignored. *How we check it:* `crawlState.test.ts`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types".
  - **S5-AC6, the live connection behaves:** its status goes from `connecting` to `live` when `subscribed` arrives. It hands each event to the page. It reloads the crawl on every `subscribed`. After an unexpected close it reconnects after the backoff wait. It resets the wait after `subscribed`. It doesn't reconnect after the page closes it on purpose. It uses `wss` on https pages. *How we check it:* `liveSocket.test.ts`, with a fake WebSocket and fake timers: "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https".
  - **S5-AC7, the new route doesn't break M1:** a crawl link `/c/<id>` is served (200) through nginx, and the map at `/` still loads. *How we check it:* `docker compose up -d --build web`, then `curl -s -o /dev/null -w '%{http_code}' $B/c/abcdefghijkl` returns 200. That the map at `/` still loads is a **manual** browser check.

### Slice 6: Start a crawl, the join flow, the invite link and the member list (web)
- **In plain words:** this slice adds the "Start a crawl" button on the map and the first real version of the crawl page: title, invite link with a Copy button, a join form for guests, and the member list. The page loads its data once; live updates come in slice 7.
- **Why this slice, and why now:** a guest can't vote until they can get into a crawl, so creating, sharing and joining come first in the UI. It uses the router and session from slice 5 and the api from slice 2. Leaving out live updates keeps it small and lets slice 7 focus on voting and reconnects.
- **What you can do or see afterwards:** in a browser, start a crawl from the map, copy the invite link, open it in a private window, join as a second person, and see both members after a refresh. Without an invite you see "Ask the host for an invite link".
- **What gets built:**
  - The crawl functions in `api.ts` (`createCrawl`, `joinCrawl`, `getCrawl`, `addCandidate`, `vote`) and `ApiError`, with tests.
  - The `StartCrawl` form in the map's sidebar (3.2, "Web", R24, the "Start a crawl" form).
  - The crawl page header, invite link and Copy button, the `JoinForm` (including the no-invite message), and the member list (3.2, "Web", R25, the crawl page).
- **Files:** `services/web/src/api.ts`, `services/web/src/api.test.ts`, `services/web/src/App.tsx`, `services/web/src/components/StartCrawl.tsx`, `services/web/src/components/CrawlPage.tsx`, `services/web/src/components/JoinForm.tsx`, `services/web/src/styles.css`.
- **Done when (acceptance criteria):**
  - **S6-AC1, the web app talks to the api correctly:** the crawl api functions send JSON, send the member token and `member_id` when voting, and raise an `ApiError` carrying the HTTP status when the api returns an error. `npm test` and `npm run build` pass. *How we check it:* `api.test.ts` with a stubbed `fetch`: "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status"; then `cd services/web && npm test && npm run build`.
  - **S6-AC2, shared links open the app:** after a crawl is created, `/c/<id>` returns the app's page (`index.html`, 200) through nginx. *How we check it:* `docker compose up -d --build web`; create a crawl with curl; `curl -s $B/c/<id>` returns index.html with 200.
  - **S6-AC3, the share-and-join flow works for real people:** a host can start a crawl from the map. A guest can open the invite link in another browser profile and join. Both members show after a refresh. Opening `/c/<id>` without an invite shows "Ask the host for an invite link" and no join form. *How we check it:* **manual**, in a browser: start a crawl from the map, open the invite link in a private window, join, and see 2 members after a refresh. Then open the bare crawl link and see the message. Marked UNVERIFIED if no browser is available.

### Slice 7: Candidates, voting and the live tally with reconnect (web)
- **In plain words:** this slice finishes the crawl page. Members can search for cafés and add them, vote up or down, and watch the counts change live. A status pill shows "Live" or "Reconnecting…", and the page recovers by itself if the connection drops.
- **Why this slice, and why now:** this is what users actually see for the two headline promises: votes changing live in two windows (M-AC1), and a page that recovers by itself after a realtime restart (M-AC2). It comes last because it joins every earlier piece: the vote api (slice 3), the live channel (slice 4), the tested socket and event handling (slice 5), and the joined member (slice 6).
- **What you can do or see afterwards:** open the same crawl in two browser windows as two members. A vote in one shows in the other almost instantly. Restart realtime and watch the pill go "Reconnecting…" then "Live", with no reload.
- **What gets built:**
  - `CafePicker`: café search with `GET /api/cafes?q=` and "Add" buttons.
  - `CandidateList`: each café with up and down buttons (your vote highlighted), counts, and the "rule-based guess" note.
  - Wiring `liveSocket` into the page: the status pill, a reload on every `subscribed`, and events applied with `applyEvent`.
  - On a 401 from the api, the member part of the saved session is cleared and the join form shown again.
- **Files:** `services/web/src/components/CrawlPage.tsx`, `services/web/src/components/CandidateList.tsx`, `services/web/src/components/CafePicker.tsx`, `services/web/src/api.ts`, `services/web/src/crawlState.ts` (if needed), `services/web/src/styles.css`, plus tests for any new UI-free logic.
- **Done when (acceptance criteria):**
  - **S7-AC1, the finished UI builds and is tested:** `npm test` and `npm run build` pass, including tests for any new UI-free logic. *How we check it:* `cd services/web && npm test && npm run build`.
  - **S7-AC2, the whole stack still meets the live promises by script:** on the full stack every service is healthy, and `live_check.py` passes in both its default and `--restart` modes through nginx. *How we check it:* `docker compose up -d --build`; `docker compose ps` shows every service healthy; `live_check.py --base $B` and `live_check.py --base $B --restart` both exit 0.
  - **S7-AC3, live votes in two windows:** two browser windows on the same crawl, as two different members, see each other's votes in under 1 second without reloading. *How we check it:* **manual** browser check. Marked UNVERIFIED and handed to the owner if no browser is available.
  - **S7-AC4, the page recovers by itself:** with the crawl page open, `docker compose restart realtime` makes the pill show "Reconnecting…" and then "Live" with no reload, and a vote from another window still shows up afterwards. *How we check it:* **manual** browser check. Marked UNVERIFIED and handed to the owner if no browser is available.
  - **S7-AC5, the voting screen is complete:** each café shows up and down buttons with your current vote highlighted, the up, down and score counts, and the "rule-based guess" note when its tags are guessed (`attr_source === 'rules'`). Members can search for cafés and add them. If the api says your token is invalid (401), the page forgets your membership and shows the join form again. *How we check it:* **manual** browser check. Marked UNVERIFIED and handed to the owner if no browser is available.

## 5. Acceptance criteria

Acceptance criteria are the checks that decide whether the work is done. The milestone criteria are the five big promises of this milestone. The slice criteria are the smaller checks, one set per slice, that add up to them. "Manual" means a person must check it in a browser; if nobody can, it is marked UNVERIFIED, which never counts as a pass.

### 5.1 Milestone criteria

| ID | Criterion | What it means, in plain words | How we check it | Delivered by slices |
|---|---|---|---|---|
| M-AC1 | Two browser windows on the same crawl see each other's votes within 1 second. | A vote cast on one member's page appears on another member's page in under a second, with no reload. It travels the real path: browser → nginx → api → Redis → realtime → nginx → other browser. | A script measures it on the running stack: `services/realtime/scripts/live_check.py` exits 0 with both times under 1.0 s, through nginx. A realtime test shows two connections on one crawl both get the event: `services/realtime/tests/test_ws.py::test_two_clients_same_crawl_both_receive`. Web tests show the page applies the event: `services/web/src/crawlState.test.ts` "applyEvent vote_cast updates tally and votes", and `services/web/src/liveSocket.test.ts` "delivers parsed events to onEvent". The check in a real browser is **manual** (S7-AC3), done by the owner or whoever has a browser. | 4 (by script), 5 (browser-side logic), 7 (in the browser) |
| M-AC2 | Restarting the `realtime` container makes the page reconnect on its own. | After `docker compose restart realtime`, an open crawl page shows "Reconnecting…", then "Live", without a reload. It reloads the crawl to catch up, and keeps receiving votes. | A script restarts realtime and checks the reconnect: `live_check.py --restart` exits 0. Web tests check the reconnect logic: `liveSocket.test.ts` "reconnects after an unexpected close using nextDelay", "resyncs on every subscribed", "resets attempts after subscribed", "does not reconnect after close()"; and all of `backoff.test.ts`. A realtime test checks it closes connections properly when Redis is lost: `test_ws.py::test_redis_loss_closes_socket_1011`. The check in a real browser is **manual** (S7-AC4). | 4 (by script), 5 (browser-side logic), 7 (in the browser) |
| M-AC3 | A tampered member token gets a 401 response. | Any change to a member token (its signature, its member id, or cutting it short) is rejected with 401 on every endpoint that takes one. | A test tries a changed signature character, a swapped member id with the old signature, and a cut-short token, each on both `/candidates` and `/votes`: `services/api/tests/test_votes.py::test_tampered_member_token_is_401`. Token unit tests: `services/api/tests/test_tokens.py::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`. Plus the curl check in slice 3 (S3-AC3). | 1 (token checks), 3 (401 at the endpoints) |
| M-AC4 | API tests cover join, vote and permissions, including that a token can't vote as another member. | Automated tests against a real PostGIS database cover joining with good and bad invites, voting, and the 401 and 403 rules. One sends a valid token with another member's `member_id` and expects 403. | `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`; `test_votes.py::test_vote_upsert_and_tally`, `::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`, `::test_missing_token_401`, `::test_invite_token_as_bearer_401`. Run with `pytest -rs`, and 0 skipped. | 2 (join), 3 (vote and permissions) |
| M-AC5 | A realtime test shows that a published event reaches a connected client. | An automated test opens a WebSocket, publishes a message to Redis from outside the realtime service, and sees the exact message arrive. | `services/realtime/tests/test_ws.py::test_published_event_reaches_connected_client`: uses a real Redis through `TEST_REDIS_URL`, publishes with a separate Redis client after `subscribed`, and checks the exact JSON arrives within 1 s. Run with `pytest -rs`, and 0 skipped. | 4 |

### 5.2 Slice criteria

| ID | Slice | Criterion | What it means, in plain words | How we check it |
|---|---|---|---|---|
| S1-AC1 | 1 | The schema code creates the four tables with all the listed columns and rules, and succeeds on a fresh database, an M1 database, and when run twice. | Upgrading never needs a data wipe, and restarting the api is always safe. | Tests run the schema twice and on an M1 database: `test_schema.py::test_apply_schema_is_idempotent`, `::test_apply_schema_on_m1_database_adds_tables` |
| S1-AC2 | 1 | Deleting all `places` rows succeeds while candidates and votes exist. | Reloading café data can't be blocked by crawl data. | A test deletes places with crawl data present, then undoes it: `test_schema.py::test_deleting_places_with_candidates_does_not_fail` |
| S1-AC3 | 1 | Member tokens check out for their member; changed, swapped, malformed or other-key tokens are rejected. | Only the api can make a valid member token. | Unit tests try each kind of bad token: `test_tokens.py::test_member_token_round_trip`, `::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`, `::test_malformed_tokens_rejected`, `::test_other_secret_rejects` |
| S1-AC4 | 1 | Invite tokens work only for their crawl; invite and member tokens can't stand in for each other. | A share link can't be used to act as a member, and a member token can't be used to join another crawl. | Unit tests try each swap: `test_tokens.py::test_invite_token_verifies_only_for_its_crawl`, `::test_invite_token_is_not_a_member_token`, `::test_member_token_is_not_an_invite` |
| S1-AC5 | 1 | The api refuses an empty `SECRET_KEY`, warns on the dev default, and never logs the key. | A badly set-up server fails loudly, and the secret never ends up in logs. | Search the logs for the key and find nothing: `docker compose logs api \| grep -c <SECRET_KEY value>` returns 0. Start the api with an empty `SECRET_KEY` and see it exit instead of becoming healthy. |
| S1-AC6 | 1 | On the existing M1 volume, `up -d --build` creates the tables; the api survives two restarts; `/api/healthz` keeps its shape. | A developer's current setup upgrades in place, and M1 keeps working. | List the tables with `psql ... -c '\dt'` and see all four; `docker compose restart api` twice with no errors in the logs; `curl -s $B/api/healthz` returns the M1 shape |
| S1-AC7 | 1 | All 10 M1 api tests and the new tests pass, 0 skipped. | Nothing in M1 broke, and the new tests really ran. | `cd services/api && uv run --python 3.13 pytest -rs` |
| S2-AC1 | 2 | `redis` is healthy with no host port, and the api waits for it. | Redis is private to Docker and running before the api tries to publish. | `docker compose ps` shows redis healthy with no published port |
| S2-AC2 | 2 | Create returns 201 with the crawl, the host's member id, both tokens and the invite path; the host is a member marked as host; bad bodies get 422. | The host can start a crawl and act in it straight away. | Tests create crawls with good and bad bodies: `test_crawls.py::test_create_crawl_returns_tokens_and_host_member`, `::test_create_crawl_validation_422` |
| S2-AC3 | 2 | Join gives 201 with a valid invite; 401 for a bad invite or another crawl's invite; 404 for an unknown crawl; 409 for a taken name or a 21st member. | Only people with the link can join, names are unique, and the member limit holds. | Tests cover each case: `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`, `::test_join_unknown_crawl_404`, `::test_join_duplicate_name_409`, `::test_join_member_cap_409`. By hand with curl: join (201), join with an altered invite (401), then `GET` lists 2 members. |
| S2-AC4 | 2 | `GET` returns the full crawl in a stable order; an unknown or badly formed id gets 404. | The page can load everything in one call, and rows don't jump around. | Tests read back a crawl and try bad ids: `test_crawls.py::test_get_crawl_snapshot`, `::test_get_unknown_or_malformed_crawl_404` |
| S2-AC5 | 2 | Create and join each publish exactly one event in the documented format, through a real Redis. | Realtime gets something to pass on, in the fixed format. | Tests with the recording publisher and a real Redis: `test_crawls.py::test_create_publishes_crawl_created`, `::test_join_publishes_member_joined`, `test_events.py::test_writes_publish_to_real_redis`. By hand: listen with `redis-cli PSUBSCRIBE`, create a crawl with curl, and find `"type":"crawl_created"`. |
| S2-AC6 | 2 | The api tests give 0 failed, 0 skipped. | Every test ran against real services, and all passed. | `cd services/api && uv run --python 3.13 pytest -rs` |
| S3-AC1 | 3 | Any member can add a café (201 plus an event); adding it again gives 200 and no event; a non-café gets 422; a 51st café gets 409. | Members build the shortlist, and adding twice does no harm. | Tests cover each case: `test_votes.py::test_add_candidate_any_member_201`, `::test_add_candidate_publishes_candidate_added`, `::test_add_candidate_duplicate_200_no_event`, `::test_add_candidate_rejects_non_cafe_422`, `::test_candidate_cap_409`. By hand, a curl add returns 201. |
| S3-AC2 | 3 | A vote is saved or replaces the earlier one, returns the vote and the new count, and always publishes `vote_cast`; a bad value or a café not on the list gets 422. | Each member has one vote per café, and every vote reaches other pages with the new count. | Tests vote, re-vote and send bad values: `test_votes.py::test_vote_upsert_and_tally`, `::test_vote_publishes_vote_cast_with_tally`, `::test_vote_value_must_be_plus_or_minus_one`, `::test_vote_on_non_candidate_422`. By hand, a curl +1 vote returns 200 with `up=1`. |
| S3-AC3 | 3 | A tampered member token gets 401 on adding cafés and on voting. | The tampered-token promise (M-AC3) holds at the endpoints people actually call. | A test tries three kinds of change on both endpoints: `test_votes.py::test_tampered_member_token_is_401`. By hand, curl with the token's last character changed returns 401. |
| S3-AC4 | 3 | A missing token, or an invite token sent as a member token, gets 401. | Every write needs a real member token. | `test_votes.py::test_missing_token_401`, `::test_invite_token_as_bearer_401` |
| S3-AC5 | 3 | A token can't vote as another member (403), and a token from another crawl gets 403. | Nobody can vote on someone else's behalf, which is the permission rule in M-AC4. | Tests send someone else's member id, and a second crawl's token: `test_votes.py::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`. By hand, curl with Ben's token and Ana's id returns 403. |
| S3-AC6 | 3 | Writes still return success when publishing fails. | Redis being down never loses a vote. | A test uses a publisher that always fails: `test_votes.py::test_vote_succeeds_when_publish_fails` |
| S3-AC7 | 3 | `ingest --force` succeeds with candidates and votes present, and `GET` still returns 200. | Reloading the café data doesn't break crawls in progress. | `docker compose run --rm ingest --force` exits 0, then `GET` the crawl returns 200; plus `test_schema.py::test_deleting_places_with_candidates_does_not_fail` |
| S3-AC8 | 3 | The api tests give 0 failed, 0 skipped, including the real-Redis vote event. | The whole api is proven against real Postgres and Redis. | `cd services/api && uv run --python 3.13 pytest -rs`, including `test_events.py::test_writes_publish_to_real_redis` |
| S4-AC1 | 4 | `/healthz` gives 200 with Redis up and 503 with it down. | Docker only calls realtime healthy when it can actually deliver events. | Tests with Redis running and with realtime pointed at nothing: `test_ws.py::test_healthz_ok`, `::test_healthz_503_when_redis_down` |
| S4-AC2 | 4 | `subscribed` is sent only after the subscription is confirmed; published events reach the connection unchanged within 1 s; two connections both get them; other crawls don't. | This is the realtime-test promise (M-AC5). No event is lost between connecting and subscribing, and crawls don't see each other's events. | Tests connect and publish from a separate Redis client: `test_ws.py::test_subscribed_message_on_connect`, `::test_published_event_reaches_connected_client`, `::test_two_clients_same_crawl_both_receive`, `::test_events_are_isolated_per_crawl` |
| S4-AC3 | 4 | A bad id is closed with 1008; a disconnect removes the subscription; losing Redis closes with 1011. | Bad input is refused, nothing is left running after a browser leaves, and browsers know to reconnect when something breaks. | `test_ws.py::test_malformed_crawl_id_closed_1008`, `::test_client_disconnect_unsubscribes`, `::test_redis_loss_closes_socket_1011` |
| S4-AC4 | 4 | Every service is healthy, and `realtime` and `redis` have no host port. | The new services are private and reachable only through nginx. | `docker compose up -d --build`, then `docker compose ps` |
| S4-AC5 | 4 | A vote reaches the other member's connection in under 1.0 s, both ways, through nginx. | The live-votes promise (M-AC1), proven by script. | `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B` exits 0 |
| S4-AC6 | 4 | After `docker compose restart realtime`, a connection reconnects and gets the next event within 30 s. | The auto-reconnect promise (M-AC2), proven by script. | `uv run --python 3.13 python scripts/live_check.py --base $B --restart` exits 0 |
| S4-AC7 | 4 | After `realtime` is recreated, nginx still reaches it. | nginx looks up realtime's address each time, so a new container address is picked up. | `docker compose up -d --force-recreate realtime`, then the default `live_check.py` exits 0 |
| S4-AC8 | 4 | The realtime tests give 0 failed, 0 skipped. | The realtime tests really ran against Redis, and all passed. | `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs` |
| S5-AC1 | 5 | `npm ci`, `npm test` and `npm run build` pass. | Web testing is set up, and the build still works. | `cd services/web && npm ci && npm test && npm run build` |
| S5-AC2 | 5 | The router handles `/`, `/c/<id>`, bad ids and trailing slashes. | Shared links open the right page, and junk URLs fall back to the map. | `router.test.ts` (4 cases) |
| S5-AC3 | 5 | Invite links and `#invite=` reading work; the saved session loads back, clearing the member keeps the invite, and broken saved data is ignored. | A guest's link and identity survive a reload, and bad saved data can't crash the page. | `invite.test.ts` (3 cases), `session.test.ts` (3 cases) |
| S5-AC4 | 5 | Reconnect waits start at 500 ms, double, stop at 10 s, and shift by at most 20%. | Reconnects are quick at first and never flood the server. | `backoff.test.ts` (4 cases) |
| S5-AC5 | 5 | Applying events adds members and cafés only once, updates and replaces votes, and ignores other crawls and unknown event types. | The page stays correct even if an event repeats, or a later milestone adds new event types. | `crawlState.test.ts` (5 cases) |
| S5-AC6 | 5 | The live connection's statuses, event delivery, reload on `subscribed`, backoff reconnect, wait reset, deliberate close and `wss` use all behave as described in 3.2, "Web". | The browser half of the live-votes and auto-reconnect promises (M-AC1, M-AC2), proven without a browser. | `liveSocket.test.ts` (7 cases) |
| S5-AC7 | 5 | `/c/<id>` is served (200) through nginx, and the map at `/` still loads. | The new route doesn't break the M1 map. | `curl -s -o /dev/null -w '%{http_code}' $B/c/abcdefghijkl` returns 200; the map at `/` is a **manual** browser check |
| S6-AC1 | 6 | The crawl api functions send JSON, send the token and `member_id` on votes, and raise `ApiError` with the status on errors; tests and build pass. | The web app talks to the api correctly and can react when a token is rejected. | `api.test.ts` (3 cases); `npm test && npm run build` |
| S6-AC2 | 6 | `/c/<id>` for a created crawl returns the app's page (200). | Shared links open the app. | Create a crawl with curl, then `curl -s $B/c/<id>` |
| S6-AC3 | 6 | The host starts a crawl from the map; a guest joins from the invite link; both members show after a refresh; no invite shows "Ask the host for an invite link". | Sharing and joining work for real people in a browser. | **manual** browser check |
| S7-AC1 | 7 | `npm test` and `npm run build` pass, with tests for any new UI-free logic. | The finished UI still builds, and its logic is tested. | `cd services/web && npm test && npm run build` |
| S7-AC2 | 7 | Every service is healthy, and `live_check.py` passes in default and `--restart` modes. | After the UI lands, the whole stack still keeps the live-votes and auto-reconnect promises by script. | `docker compose up -d --build`; `docker compose ps`; both `live_check.py` runs exit 0 |
| S7-AC3 | 7 | Two browser windows see each other's votes in under 1 s without a reload. | The live-votes promise (M-AC1) in a real browser. | **manual** browser check |
| S7-AC4 | 7 | Restarting `realtime` shows "Reconnecting…" then "Live", and later votes still arrive. | The auto-reconnect promise (M-AC2) in a real browser. | **manual** browser check |
| S7-AC5 | 7 | Cafés show vote buttons, your vote highlighted, counts and the rule-based note; members can search and add cafés; a 401 clears the session and shows the join form. | The voting screen has everything described in 3.2, "Web" (the crawl page and the saved session). | **manual** browser check |

Every milestone criterion is delivered by at least one slice (see the last column of 5.1).

## 6. Open questions

These are the decisions still open; the recommended default is used unless the owner says otherwise on the spec PR.

| ID | Question, in plain words | Recommended default | Alternative | What it affects | Owner must decide? |
|---|---|---|---|---|---|
| OQ-1 | How do existing M1 databases get the new tables? Files in `db/init/` only run when the database is first created, so an existing database would never see a new one there. | The api runs `services/api/app/schema.sql` at every startup. It is safe to repeat and runs under a lock. No `db/init/002` file, so the table definitions live in one place. | Add `db/init/002_crawls.sql` for new databases, and also run the same SQL at startup for old ones. That keeps two copies in step. | Slice 1; `schema.sql`, `migrate.py` | no |
| OQ-2 | Which library do the api and realtime use to talk to Redis? | `redis` (redis-py, which includes an async version). We treat it as part of "Redis 7" in the fixed stack, but it is still a new Python dependency, so the owner should approve it. | None proposed. | Slices 2 and 4; a new dependency in the api and realtime | yes |
| OQ-3 | Do the tests use a real Redis or a fake one? A fake is easier to set up but may behave differently from the real thing. | A real `redis:7-alpine` container, reached through `TEST_REDIS_URL`, the same way tests already reach a real Postgres. Most api tests use a recording fake publisher, plus one test with real Redis. | fakeredis, an in-memory imitation, which is a dependency outside the fixed stack. | Slices 2, 3 and 4; test setup | no |
| OQ-4 | Do we formally list `websockets` as a development-only dependency of realtime, for its tests and the live-check script? | Yes. It is already installed as part of `uvicorn[standard]`; this only makes the dependency explicit so it can't silently disappear. | Use the copy `uvicorn[standard]` brings in, without listing it. | Slice 4; realtime dev dependency | yes |
| OQ-5 | Do we add Vitest, and how much? Adding a fake browser would allow testing screens, at the cost of more dependencies. | Add `vitest` as a web development-only dependency, running in plain Node. No jsdom or Testing Library. Screens are covered by `npm run build` and the manual browser checks. | Also add jsdom and Testing Library, to test screens automatically. | Slice 5; web dev dependency | yes |
| OQ-6 | How does the web app choose which page to show for a URL? | A hand-written router of about 40 lines (`parseRoute`, `pushState`, `popstate`). There are only two pages, so a library isn't needed. | react-router, a well-known library, but a new dependency. | Slice 5; `router.ts`, `main.tsx` | yes |
| OQ-7 | Who can see a crawl? Today's default lets anyone with the link watch, but not change anything. | Reading a crawl (`GET /api/crawls/{id}`) and its live connection are open to anyone who has the crawl id, which is 12 random characters and hard to guess. Every change needs a member token. | Require a member or invite token to read a crawl and to open its live connection (sent as `?token=`). Realtime would then also need `SECRET_KEY`. | Slices 2 and 4; the `GET` endpoint, the live connection, realtime's settings | yes |
| OQ-8 | How do invite tokens work? Storing them would allow cancelling a link, but adds a table column and more code. | A signature of the crawl id, made with `SECRET_KEY`. Nothing is stored; it never expires and can't be cancelled. It travels in the link after `#invite=`, so it isn't sent to servers or written to logs. | None proposed. | Slices 1, 2 and 6; the token format | no |
| OQ-9 | Do tokens expire? Expiry is safer, but guests would need to rejoin. | Not in M2. A member token stays valid until `SECRET_KEY` changes. | None proposed. | Slice 1; the token format | no |
| OQ-10 | Is the host also a member? If yes, the host can vote and add cafés like everyone else. | Yes. The host is added as a member, marked as host, when the crawl is created, and gets a member token in the response. | None proposed. | Slice 2; the create-crawl response | no |
| OQ-11 | Who may add cafés to the shortlist? | Any member. Cafés can't be removed in M2. | None proposed. | Slice 3; the add-candidate endpoint | no |
| OQ-12 | Can someone take back a vote? | No. A vote is up (+1) or down (-1); voting again replaces it, and tapping the vote you already chose does nothing. Clearing a vote would need a sixth endpoint, which the milestone doesn't list. | None proposed. | Slices 3 and 7; the vote endpoint and the voting buttons | no |
| OQ-13 | What if two people in one crawl pick the same name? | The second gets 409 ("name taken"), ignoring upper and lower case. Someone whose browser forgot them rejoins under a new name. | None proposed. | Slice 1 (the unique name rule), slice 2 (join) | no |
| OQ-14 | Is the crawl's "when" a real date and time, or free text? | A real date and time with time zone (`timestamptz`), and optional. That lets M4 check whether places are open at that time. | Free text, like "Saturday afternoon". Friendlier, but M4 couldn't use it. | Slice 1 (schema), slice 2 (create checks), slice 6 (the form) | no |
| OQ-15 | Which hobby values are accepted? Checking against the café data is stricter but couples crawls to the data. | The api only checks the format (lowercase letters and underscores, up to 32 characters, at most 10). The web form only offers the known hobby chips from `/api/filters`. | The api checks each hobby against the interests found in `places`. | Slice 2 (input checks), slice 6 (the form) | no |
| OQ-16 | How big can a crawl get? | Up to 20 members and 50 candidate cafés; one more gets 409. The 50 matches M3, which ranks the top 50 candidates. | None proposed. | Slice 2 (join), slice 3 (candidates) | no |
| OQ-17 | How do members add cafés to the shortlist? | A café search box on the crawl page (`GET /api/cafes?q=`). An "Add to crawl" button on the map's café card is left for later. | Add the button on the map's café card too. | Slice 7; `CafePicker.tsx` | no |
| OQ-18 | Which Redis image do we use? The alpine version is smaller; the plain tag matches the wording "redis:7" exactly. | `redis:7-alpine`. It is still Redis 7, and matches the project's use of the alpine PostGIS image for tests. | The plain `redis:7` image. | Slices 2 and 4; compose and test setup | yes |
| OQ-19 | Does Redis keep its data on disk? | No storage in M2; Redis only relays messages here. M3 decides, because its Cohere budget counter must survive restarts. | Add a storage volume now. | Slice 2; compose | no |
| OQ-20 | What happens if the api can't publish an event (for example, Redis is down)? | Log a warning and still save the change and return success. Pages catch up when they next reconnect and reload the crawl. | None proposed. | Slices 2 and 3; `events.py` | no |
| OQ-21 | How does realtime handle many browsers? | One Redis subscription for each open WebSocket. It is the simplest design, and fine for demo-sized groups. | One shared subscription per realtime process, which hands messages out to the browsers itself. More efficient, more code. | Slice 4; `realtime/app/main.py` | no |
| OQ-22 | How do we make sure production uses a real secret key? | The api refuses to start only if `SECRET_KEY` is empty, and warns if it is the dev default. The M5 deploy step must check it was changed. There is no "production mode" setting in M2. | None proposed. | Slice 1; api startup and the M5 deploy | no |
| OQ-23 | How do we keep events compatible as later milestones add more? | Every event carries a version, `"v": 1`. Realtime passes messages on unchanged and never reads them, except the `subscribed` message it sends itself. | None proposed. | Slices 2, 3 and 4; the event format | no |
| OQ-24 | May the spec add database columns beyond the ones the milestone's scope names? Votes need a member number to point at, and the page needs a host flag and join times. | Add `crawl_members.id`, `is_host` and `joined_at`; `crawl_candidates.added_by` and `added_at`; and `votes.updated_at`. No named column is renamed or removed. | Only the columns the scope names. | Slice 1; the schema | yes |

## Build tracker

Each slice PR updates its own row here and in "Build at a glance". Rows are set to `merged` in the next PR. A slice starts only after the row above it is `merged`.

| # | Slice | Status | PR |
|---|---|---|---|
| 1 | Schema, migration and tokens (api) | not started | |
| 2 | Redis, the publisher, and create / join / get (api) | not started | |
| 3 | Candidates, votes and permissions (api) | not started | |
| 4 | The realtime service and the nginx /ws proxy | not started | |
| 5 | Web test harness and pure logic | not started | |
| 6 | Start a crawl, the join flow, the invite link and the member list (web) | not started | |
| 7 | Candidates, voting and the live tally with reconnect (web) | not started | |
