---
id: m2-live-voting
title: "M2: crawls, invites and live voting"
owner: gshresta-codes
status: draft
tickets: []
---

## Problem

Today Bean There is a map for one person. You can filter cafés and see nearby activities, but you can't plan with friends. A host who wants to take a group out has no way to share a plan, collect each friend's hobbies, or let the group choose a café together.

This milestone fixes that. One person makes a crawl and shares a link. Friends join as guests, add their hobbies, and vote on cafés. Everyone sees the votes change live.

"Solved" looks like this from the user's side:
- A host clicks "Start a crawl" and sends a link.
- Guests join with just a name. There are no accounts.
- Everyone adds cafés and votes on them.
- Every open page shows the count change within a second.
- If the live connection drops, the page recovers on its own.

For the demo, this is the step that turns a café map into a group app. It also lays down the crawl data and the live channel that later milestones build on: M3 ranks cafés for the group, and M4 plans the crawl.

## Context

Four things to know before reading the detail:
1. **The database is the source of truth.** Redis (a new message service, explained under Approach) only carries announcements. Losing one is harmless, because pages reload the crawl when they reconnect.
2. **There are no accounts.** Who you are is proven by a signed "member token" kept in your browser.
3. **The api and the new realtime service never talk to each other directly.** They only meet through Redis.
4. **Every check in this spec goes through nginx on `WEB_PORT`.** On the dev machine, host port 8000 is taken, so the api uses `API_PORT=8001`. Going through nginx avoids depending on either.

See the [README](../../README.md) for what exists today.

### Existing files this touches

- [docker-compose.yml](../../docker-compose.yml) — gains the `redis` and `realtime` services, the env vars `SECRET_KEY` and `REDIS_URL`, and new start-order rules. Changed in slices 1, 2 and 4.
- [.env.example](../../.env.example) — must list every new env var: `SECRET_KEY` (slice 1), `REDIS_URL` (slice 2), and a note that realtime also uses `REDIS_URL` (slice 4).
- [services/api/app/main.py](../../services/api/app/main.py) — the api's startup code. It will apply the new schema, read `SECRET_KEY` and `REDIS_URL`, set up the event publisher, and add the crawl endpoints. The M1 endpoints in it must not change. Slices 1 and 2.
- [services/api/app/models.py](../../services/api/app/models.py) — the request and response shapes. New crawl shapes are added; the existing ones stay as they are. Slices 2 and 3.
- [services/api/app/queries.py](../../services/api/app/queries.py) — the M1 café queries. Not changed. The new crawl queries go in a separate file so M1 stays untouched.
- [services/api/pyproject.toml](../../services/api/pyproject.toml) — gains the `redis` library (slice 2), which needs the owner's agreement (OQ-2).
- [services/api/Dockerfile](../../services/api/Dockerfile) — not changed. It already copies the whole `app/` folder, so the new `schema.sql` ships with it. It is also the pattern the new realtime image copies.
- [services/api/tests/conftest.py](../../services/api/tests/conftest.py) — the shared test setup. It must reset the new tables, set a test `SECRET_KEY`, and gain a fake publisher and crawl helpers. M1 fixtures and test places don't change. Slices 1 and 2.
- [services/api/tests/test_api.py](../../services/api/tests/test_api.py) — the 10 M1 api tests. Not changed, and they must keep passing. `test_healthz` checks the exact shape of `GET /api/healthz`.
- [db/init/001_schema.sql](../../db/init/001_schema.sql) — the M1 schema. Not changed. Files in `db/init/` only run when the database is first created, which is why the new tables are created by the api instead (OQ-1).
- [services/ingest/ingest/load.py](../../services/ingest/ingest/load.py) — not changed. It reloads café data with `DELETE FROM places`, so nothing in the new tables may block that delete.
- [services/web/nginx.conf](../../services/web/nginx.conf) — gains a `/ws/` rule that forwards live connections to realtime (slice 4). The `/api/` rule doesn't change. Its existing `try_files $uri /index.html` rule is what lets a shared `/c/...` link open the app.
- [services/web/package.json](../../services/web/package.json) — gains `vitest` and the `npm test` script (slice 5), which needs the owner's agreement (OQ-5).
- [services/web/vite.config.ts](../../services/web/vite.config.ts) — gains the Vitest settings and a development-only `/ws` forward (slice 5).
- [services/web/src/main.tsx](../../services/web/src/main.tsx) — will choose between the M1 map and the new crawl page based on the URL (slice 5).
- [services/web/src/App.tsx](../../services/web/src/App.tsx) — the M1 map page. Gains the "Start a crawl" button in its sidebar (slice 6). The map itself must behave as before.
- [services/web/src/api.ts](../../services/web/src/api.ts) — the web app's api functions. Gains the crawl functions (slices 6 and 7). The M1 functions don't change.
- [services/web/src/labels.ts](../../services/web/src/labels.ts) — holds `INTEREST_LABELS`, used to label the hobby chips on the new forms. Not changed.
- [services/web/src/styles.css](../../services/web/src/styles.css) — gains styles for the new screens (slices 6 and 7).
- [services/web/src/components/MapView.tsx](../../services/web/src/components/MapView.tsx), [CafeCard.tsx](../../services/web/src/components/CafeCard.tsx), [Filters.tsx](../../services/web/src/components/Filters.tsx) — the M1 map components. Not changed. They must keep working at `/`.

Also not changed: `services/web/Dockerfile` and everything else in `services/ingest`.

### New files

| File | What it is | Slice |
|---|---|---|
| `services/api/app/schema.sql` | The SQL that creates the four new tables and their indexes. Every statement uses `IF NOT EXISTS`, so running it twice is harmless. | 1 |
| `services/api/app/migrate.py` | `apply_schema(conn)`: runs `schema.sql` in one transaction (all or nothing), after taking a database lock: `SELECT pg_advisory_xact_lock(hashtext('bean-there-schema'))`. Two api processes starting at once can't run it at the same time. | 1 |
| `services/api/app/tokens.py` | Token functions with no database access: `new_crawl_id()`, `sign_member`, `verify_member`, `invite_token`, `verify_invite`, and the error `InvalidToken`. | 1 |
| `services/api/tests/test_tokens.py` | Token tests, with no database. | 1 |
| `services/api/tests/test_schema.py` | Tests that the schema can run twice, upgrades an M1 database, and doesn't block deleting places. | 1 |
| `services/api/app/events.py` | The `Publisher` interface, `RedisPublisher(url)`, one builder function per event type, and `publish_safely()`, which logs instead of failing when Redis is down. | 2, 3 |
| `services/api/app/crawls.py` | The crawl endpoints, under `/api/crawls`, and `current_member`, the shared check that reads and verifies the member token. | 2, 3 |
| `services/api/app/crawl_queries.py` | The SQL queries for crawls. The column name `"when"` is always in quotes, because `when` is a reserved word in SQL. | 2, 3 |
| `services/api/tests/test_crawls.py` | Tests for create, join and get. | 2 |
| `services/api/tests/test_events.py` | `test_writes_publish_to_real_redis`: the create and join part in slice 2, the vote part in slice 3. | 2, 3 |
| `services/api/tests/test_votes.py` | Tests for candidates, votes and permissions. | 3 |
| `services/realtime/pyproject.toml`, `uv.lock` | Dependencies `fastapi`, `uvicorn[standard]` and `redis`. Development-only: pytest, `websockets`, and the same HTTP test client the api uses. | 4 |
| `services/realtime/app/__init__.py`, `app/main.py` | The realtime app: connects to Redis at startup, serves `GET /healthz` and the live connection `WS /ws/crawls/{crawl_id}`. | 4 |
| `services/realtime/Dockerfile` | Same pattern as the api image: python:3.13-slim, uv 0.9, a non-root `app` user, `EXPOSE 8000`, a `HEALTHCHECK` that calls `http://localhost:8000/healthz`, and `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers`. | 4 |
| `services/realtime/tests/conftest.py` | Skips the tests if `TEST_REDIS_URL` isn't set. Provides a fixture that runs the app with uvicorn in a background thread on a free port. | 4 |
| `services/realtime/tests/test_ws.py` | The realtime tests. | 4 |
| `services/realtime/scripts/live_check.py` | The scripted live check (see Approach). | 4 |
| `services/web/src/router.ts` + `router.test.ts` | Page routing: `parseRoute`, `navigate`, `useRoute`. | 5 |
| `services/web/src/invite.ts` + `invite.test.ts` | Build and read invite links: `buildInviteUrl`, `readInvite`. | 5 |
| `services/web/src/session.ts` + `session.test.ts` | Save and load who you are in this crawl, in the browser's localStorage. | 5 |
| `services/web/src/backoff.ts` + `backoff.test.ts` | `nextDelay(attempt)`: how long to wait before the next reconnect try. | 5 |
| `services/web/src/crawlState.ts` + `crawlState.test.ts` | The crawl data types, `applyEvent` (update the page's data from one event) and `fromDetail` (build it from the full crawl). May be touched again in slice 7. | 5 (7) |
| `services/web/src/liveSocket.ts` + `liveSocket.test.ts` | The live connection: `createLiveSocket({url, onEvent, onStatus, onResync, WebSocketImpl, timers, random})`. The WebSocket class, timers and random source are passed in, so tests can use fakes. | 5 |
| `services/web/src/components/CrawlPage.tsx` | Slice 5: a placeholder. Slice 6: header, invite link, join form, member list. Slice 7: candidate cafés, voting, live tally. | 5, 6, 7 |
| `services/web/src/api.test.ts` | Tests for the crawl api functions. | 6 |
| `services/web/src/components/StartCrawl.tsx` | The form to create a crawl. | 6 |
| `services/web/src/components/JoinForm.tsx` | The form a guest uses to join. | 6 |
| `services/web/src/components/CandidateList.tsx` | The shortlist of cafés, with up and down buttons, counts, and the "rule-based guess" note. | 7 |
| `services/web/src/components/CafePicker.tsx` | Café search (`GET /api/cafes?q=`) with "Add" buttons. | 7 |

### What stays the same

- The M1 endpoints `GET /api/cafes`, `/api/cafes/{id}`, `/api/cafes/{id}/nearby`, `/api/filters` and `/api/healthz` keep exactly the same requests and responses. `GET /api/healthz` still returns exactly `{"status": "ok", "places": N}`.
- The `places` and `ingest_runs` tables don't change.
- The env vars `POSTGRES_*`, `WEB_PORT` and `API_PORT` keep their meaning.
- The map at `/` behaves as before. The existing api response models and M1 web api functions don't change.
- Why this matters: the map is the working demo today, and M3 builds on the same endpoints. Breaking them would break both.

### Assumptions about M1

- `places` has `kind` (`cafe` or `activity`) and the columns the new `Candidate` shape reads. Ingest reloads with `DELETE FROM places` and supports `--force`.
- `GET /api/cafes` accepts `q` and `limit`, which the café search and `live_check.py` use.
- `GET /api/filters` returns interest counts, and `labels.ts` has `INTEREST_LABELS`.
- nginx already has `try_files $uri /index.html`, so `/c/...` links open the app.
- The api image has a `HEALTHCHECK` on `/api/healthz`, which `web` already waits for.
- M1 has 10 api tests and 21 ingest tests. They must keep passing unchanged.

## Approach

### How it works, in plain words

This milestone adds two new running services (Redis and a "realtime" service), four database tables, five api endpoints and a new crawl page in the web app. The api saves each change in the database, then announces it through Redis. The realtime service passes those announcements on to every browser watching that crawl.

Some terms first:
- **Redis** is a small, fast server. Here we only use its **pub/sub** feature: one program *publishes* a message on a named *channel*, and every program *subscribed* to that channel receives it straight away. Nothing is stored.
- A **WebSocket** is a connection the page keeps open, so the server can push updates to the page at any time, instead of the page asking again and again.
- A **token** is a short string the browser keeps and sends back to prove something.
- An **event** is one small JSON message the api publishes after a change.

Here is what happens when a host starts a crawl and a friend votes:
1. The host clicks "Start a crawl" on the map, fills in a title and their name, and submits. The api creates the crawl, adds the host as its first member, and returns two tokens: the host's member token and the crawl's invite token. The browser saves them and opens the crawl page, `/c/{crawl_id}`.
2. The crawl page shows an invite link. The link carries the invite token after a `#`, in the part of the URL called the *fragment*. Browsers never send the fragment to the server, so the token stays out of server logs.
3. The host sends the link to a friend. The friend opens it, types a name and picks some hobbies. The api checks the invite token and returns the friend's own member token.
4. Each open crawl page opens a WebSocket to the realtime service. Realtime subscribes to the Redis channel for that crawl, then tells the page "subscribed". The page then reloads the full crawl from the api. This reload is called a **resync**: it catches anything the page missed while it wasn't connected.
5. A member searches for a café and adds it. They tap the up arrow. The browser sends the vote to the api, with the member token in the request header.
6. The api checks the token, saves the vote and works out the new count for that café (the **tally**), all in one database transaction. After the transaction is saved, it publishes a `vote_cast` event on the crawl's Redis channel.
7. Redis delivers the event to realtime, which passes it, unchanged, down every WebSocket watching that crawl.
8. Each page applies the event to what it shows. Everyone sees the new count, usually well under a second after the tap.
9. If the realtime service restarts, each page's WebSocket closes. The page shows "Reconnecting…" and tries again after a short wait that grows each time (this is called **backoff**). When it reconnects, it gets "subscribed" again, resyncs, and shows "Live".

The same flow, technically: a browser calls `POST /api/crawls/{id}/votes` through nginx to the api. The api upserts the vote and computes the tally in one transaction, commits, then runs `PUBLISH crawl:{id}`. (An **upsert** inserts a row, or updates it if one already exists.) Redis delivers the message to `realtime`, which holds one Redis subscription per WebSocket. `realtime` forwards it through the nginx `/ws/` proxy to every browser on that crawl. Each browser runs `applyEvent` and re-renders.

The order of the build goes from the inside out: first the data and the security core, then the api endpoints, then the live channel, and only then the web pages. Each layer is built on one already tested, and live updates and reconnects are proven by script before any UI exists.

### New dependencies and services (need the owner's agreement)

Each of these is new. The owner agrees to them by approving this spec.
- **New service: `redis`**, using the image `redis:7-alpine`. Redis 7 is part of the project's fixed stack from M2 on. The image tag is OQ-18 (owner decides).
- **New service: `realtime`**, a new FastAPI app in `services/realtime`, built from its own Dockerfile.
- **New Python dependency: `redis`** (the redis-py library, including its asyncio support), in the api and realtime, to publish and subscribe. OQ-2 (owner decides).
- **New development-only Python dependency: `websockets`**, in realtime, for its tests and the live-check script. It is already installed as part of `uvicorn[standard]`; this just declares it. OQ-4 (owner decides).
- **New development-only web dependency: `vitest`**, a test tool for JavaScript and TypeScript, to test web logic. Pick a version that supports the installed Vite (`vite ^8`); check with `npm view vitest peerDependencies`. OQ-5 (owner decides).
- **New convention: a hand-written router** instead of a routing library. OQ-6 (owner decides).
- **New convention: a versioned event format.** Every Redis message carries `"v": 1`. From M2 on, M3 and M4 depend on this format, so it becomes fixed.
- **New env vars:** `SECRET_KEY` and `REDIS_URL` (see "Settings" below).

Nothing else is new: no react-router, no fakeredis (a fake in-memory Redis), and no jsdom (a fake browser).

Other constraints:
- Only the project's fixed stack: Python 3.13 with uv, FastAPI and psycopg 3 for the api and realtime; React 19, TypeScript and Vite for the web app, served by nginx; Postgres 17 with PostGIS; and Redis 7. Tests run on the host with `uv run --python 3.13`, matching the Docker images.
- No Cohere calls in M2. No outside services, and no outside URLs beyond the map tiles M1 already uses (OpenFreeMap).
- Every long-running service has a healthcheck. `docker compose up --build` works after every slice.
- Secrets come from env vars and are never logged. The api never prints `SECRET_KEY`, and `live_check.py` never prints tokens.
- The UI says when café data is a rule-based guess (`attr_source = 'rules'`).

### Infrastructure

In plain words: two new containers, both private to the Docker network, started in the right order, with nginx forwarding live connections to realtime. A **healthcheck** is a small command Docker runs every few seconds to decide whether a service is working ("healthy"). Other services can wait until it passes.

- **The Redis container.** `docker-compose.yml` gains a `redis` service (`redis:7-alpine`). Its healthcheck is `redis-cli ping`. It uses `restart: unless-stopped`, so Docker restarts it if it crashes. It publishes no host port, so it can't be reached from outside Docker. No volume (no data saved on disk) (OQ-19).
- **The realtime container.** A new `realtime` service, built from `./services/realtime`, runs a FastAPI app on container port 8000. It publishes no host port. Its Docker `HEALTHCHECK` calls `GET /healthz`. It waits for Redis to be healthy (`depends_on: redis: service_healthy`) and uses `restart: unless-stopped`.
- **Start order.** `depends_on` says "don't start this service until that one is ready". `api` now also waits for Redis to be healthy, as well as waiting for `ingest` to finish (`service_completed_successfully`). `web` now also waits for `realtime` to be healthy, as well as `api`. In full: `db` (healthy) → `ingest` (finished) and `redis` (healthy) → `api` (healthy; applies `schema.sql`) and `realtime` (healthy) → `web`.
- **The nginx `/ws/` rule.** nginx is the web server that serves the web app and forwards (**proxies**) some URLs to other services. It forwards `location /ws/` to `realtime:8000`. A WebSocket starts as a normal web request that asks to be "upgraded", so the rule uses `proxy_http_version 1.1`, `Upgrade $http_upgrade` and `Connection "upgrade"`. It sets `proxy_read_timeout 3600s`, so quiet connections aren't cut after a minute. It looks up realtime's address at request time (`resolver 127.0.0.11 valid=10s ipv6=off;` plus a variable in `proxy_pass`; 127.0.0.11 is Docker's built-in DNS). Reason: a restarted or recreated realtime container may get a new address, and nginx must find it again.

### Schema

In plain words: four new tables hold crawls, members, the cafés on each crawl's shortlist (the **candidates**), and votes. The api creates them itself on startup, so existing databases upgrade without being wiped.

**The schema runs at api startup.** The api applies `services/api/app/schema.sql` at startup, in one transaction, guarded by a database lock (`pg_advisory_xact_lock`) so two starts can't clash. Every statement is **idempotent** (`CREATE ... IF NOT EXISTS`): running it again changes nothing. It succeeds on a fresh database, on an M1 database, and when run twice in a row. Reason: existing M1 databases get the new tables without `docker compose down -v` (which deletes all data), and the table definitions live in one place (OQ-1).

**The table columns.** The milestone's scope names these columns: `crawls` (id, title, when, host_name, created_at); `crawl_members` (crawl_id, name, interests text[], vibe_text); `crawl_candidates` (crawl_id, place_id); `votes` (crawl_id, member_id, place_id, value -1 or 1). Every one keeps its name. The only extra columns are the ones marked **added** (OQ-24 asks the owner to approve them).

- `crawls`:
  - `id text PK`: a 12-character random id using letters, digits, `_` and `-`, so it is safe in URLs and hard to guess. Checked by `CHECK (id ~ '^[A-Za-z0-9_-]{12}$')`.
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
  - A `UNIQUE (crawl_id, id)` constraint, so votes can refer to "this member of this crawl", and a unique index on `(crawl_id, lower(name))`, so two members of one crawl can't share a name, ignoring case.
- `crawl_candidates`:
  - `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE`.
  - `place_id text NOT NULL`.
  - **added** `added_by bigint NULL REFERENCES crawl_members(id) ON DELETE SET NULL`: who added it.
  - **added** `added_at timestamptz NOT NULL DEFAULT now()`.
  - `PRIMARY KEY (crawl_id, place_id)`, so a café is on a crawl's list at most once.
  - There is **no foreign key to `places`**. (A foreign key is a database rule that a referenced row must exist.) Reason: ingest reloads café data with `DELETE FROM places`, and such a rule would make that fail.
- `votes`:
  - `crawl_id text NOT NULL`, `member_id bigint NOT NULL`, `place_id text NOT NULL`.
  - `value smallint NOT NULL CHECK (value IN (-1, 1))`: -1 is a down vote, 1 is an up vote.
  - **added** `updated_at timestamptz NOT NULL DEFAULT now()`.
  - `PRIMARY KEY (crawl_id, member_id, place_id)`: one vote per member per café.
  - `FOREIGN KEY (crawl_id, member_id) REFERENCES crawl_members (crawl_id, id) ON DELETE CASCADE`: the voter must be a member of that crawl.
  - `FOREIGN KEY (crawl_id, place_id) REFERENCES crawl_candidates (crawl_id, place_id) ON DELETE CASCADE`: you can only vote on a café that is on that crawl's list.

**Ingest still works.** Reloading café data with `docker compose run --rm ingest --force` still succeeds when crawls with candidates and votes exist.

### Tokens

In plain words: a member token is "crawl X, member 12" plus a signature; an invite token is just a signature of the crawl id. Both are signed with **HMAC**, a standard way to "sign" a piece of text with a secret key, so that anyone who changes the text can't produce a matching signature without the key. The key is the env var `SECRET_KEY`. Only the api has it, so any change to a token makes it fail. The tokens are **stateless**: nothing is stored in the database; the api just re-checks the signature.

- **The member token** proves "I am member 12 of crawl X". Guests get one when they join, and send it with every write. Its format is `b64u(payload) + "." + b64u(sig)`, where:
  - `payload = f"{crawl_id}.{member_id}"` (UTF-8 text);
  - `sig = HMAC-SHA256(key=SECRET_KEY, msg=b"member:" + payload)`;
  - `b64u` is URL-safe base64 (a way to write bytes as letters and digits) with no `=` padding.

  Checking uses `hmac.compare_digest`, which takes the same time whether the signature is nearly right or totally wrong, so attackers can't guess it bit by bit. A token is rejected if it isn't exactly 2 parts separated by a dot, has bad base64, has a bad signature, has a crawl id that isn't a valid 12-character id, or has a member id that isn't a positive whole number.
- **The invite token** proves "I was given the share link for crawl X". It is `b64u(HMAC-SHA256(key=SECRET_KEY, msg=b"invite:" + crawl_id))`, 43 characters long. The same crawl always gives the same invite token, and nothing is stored (OQ-8). The `member:` and `invite:` prefixes inside the signature keep the two kinds apart, so neither can be used as the other.
- **How tokens are sent.** Member tokens go in the request header `Authorization: Bearer <member_token>`, the standard header for "here is my proof of identity". Invite tokens go in the body of the join request. The share link carries the invite in the URL fragment: `/c/{crawl_id}#invite={invite_token}`, so the token stays out of access logs.
- Tokens don't expire in M2 (OQ-9). A member token stays valid until `SECRET_KEY` changes.

Function signatures in `app/tokens.py`: `new_crawl_id()`, `sign_member(secret, crawl_id, member_id)`, `verify_member(secret, token) -> (crawl_id, member_id)` (raises `InvalidToken`), `invite_token(secret, crawl_id)`, `verify_invite(secret, crawl_id, token) -> bool`.

### Endpoints: shared rules

In plain words: all endpoints share one error format, one order of checks, and a few JSON shapes. HTTP status codes used here: **200** OK, **201** created, **401** "we don't know who you are" (no token or a bad one), **403** "we know who you are, but you can't do that", **404** not found, **409** conflict (a limit is reached or the name is taken), **422** the request body is invalid.

- Every error uses FastAPI's default body, `{"detail": ...}`.
- A path `{id}` that isn't a valid 12-character crawl id (`^[A-Za-z0-9_-]{12}$`) returns 404.
- For write endpoints, checks run in this order: **401** (token missing, malformed, tampered, or its member no longer exists) → **403** (the token is valid but belongs to another crawl, or the body's `member_id` isn't the token's member) → **404** (crawl not found) → **409** (limit or conflict) → **422** (validation). FastAPI's body validation can return 422 at any point, so tests aimed at the token rules send valid bodies.

Shared JSON shapes (Pydantic models, which describe and validate JSON):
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

### Endpoints

- **Create a crawl: `POST /api/crawls`.** No token needed.
  - Request: `{"title": str, "when": str|null, "host_name": str, "interests": [str], "vibe_text": str}`.
  - **201**: `{"crawl": CrawlDetail, "member_id": int, "member_token": str, "invite_token": str, "invite_path": "/c/{id}#invite={invite_token}"}`.
  - The host is added as the first member with `is_host=true`, using `host_name`, `interests` and `vibe_text` (OQ-10).
  - Publishes `crawl_created`.
  - Errors: **422** on invalid input.
- **Join a crawl: `POST /api/crawls/{id}/join`.** No member token needed; the invite token is the proof.
  - Request: `{"invite_token": str, "name": str, "interests": [str], "vibe_text": str}`.
  - **201**: `{"member": Member, "member_token": str}`.
  - Publishes `member_joined`.
  - Errors: **401** if the invite token is wrong or belongs to another crawl; **404** if the crawl doesn't exist (checked after the invite, since an invite can only be valid for a well-formed id); **409** if the name is already taken in this crawl, ignoring case (OQ-13), or the crawl already has 20 members; **422** on invalid input.
- **Add a candidate café: `POST /api/crawls/{id}/candidates`.** Needs a member token. Any member may add cafés (OQ-11).
  - Request: `{"place_id": str}`.
  - **201** with the new `Candidate` (up, down and score all 0). Publishes `candidate_added`.
  - **200** with the existing `Candidate` if the café is already on the list. No event is published, because nothing changed. Adding is idempotent: doing it twice has the same effect as once.
  - Errors: 401, 403, 404; **409** if the crawl already has 50 candidates; **422** if `place_id` isn't an existing café (`kind='cafe'`).
- **Vote: `POST /api/crawls/{id}/votes`.** Needs a member token.
  - Request: `{"member_id": int, "place_id": str, "value": -1|1}`. `member_id` is required and must be the token's own member, or the answer is **403**.
  - Upserts on `(crawl_id, member_id, place_id)`, so each member has one vote per café. Voting again replaces the value.
  - **200**: `{"vote": Vote, "tally": Tally}`.
  - Always publishes `vote_cast`, even if the value didn't change.
  - Errors: 401, 403, 404; **422** if `value` isn't -1 or 1 (0, 2 and text are rejected), or if `place_id` isn't on this crawl's list.
  - There is no way to clear a vote in M2 (OQ-12).
- **Read a crawl: `GET /api/crawls/{id}`.** No token needed (OQ-7). **200** with `CrawlDetail`. **404** for an unknown or malformed id.

### Events (a fixed interface from M2 on)

In plain words: after each successful write, the api sends one small JSON message on the crawl's Redis channel. The format is versioned and fixed, because later milestones rely on it.

- **Format.** After the database change is saved (committed), each write runs `PUBLISH crawl:{crawl_id} <json>`. The JSON is compact UTF-8. Every event has `"v": 1` (the format version), `"type"`, `"crawl_id"` and `"ts"` (the time, ISO-8601 in UTC) (OQ-23). The types are:
  - `crawl_created`: `{"v":1,"type":"crawl_created","crawl_id","ts","crawl":{"id","title","when","host_name","created_at"},"member":Member}`
  - `member_joined`: `{"v":1,"type":"member_joined","crawl_id","ts","member":Member}`
  - `candidate_added`: `{"v":1,"type":"candidate_added","crawl_id","ts","candidate":Candidate}`
  - `vote_cast`: `{"v":1,"type":"vote_cast","crawl_id","ts","vote":Vote,"tally":Tally}`

  Later milestones may add new types, but must not change these.
- **A failed publish doesn't fail the write.** If publishing fails (for example, Redis is down), the api logs a warning and still returns its success code (OQ-20). Reason: the database is the source of truth, and pages catch up through the resync.
- **One publisher.** All publishing goes through one `Publisher` object on `app.state.publisher`, with the method `async publish(crawl_id: str, event: dict) -> None`. In production it is `RedisPublisher`, which connects to Redis the first time it is used, through `redis.asyncio.from_url`. Tests swap in a fake, `RecordingPublisher`, that records events instead of sending them. Each event type has one builder function in `events.py`, so each shape is defined in one place.

### Realtime service

In plain words: realtime is a relay. It accepts a browser's WebSocket for one crawl, listens on that crawl's Redis channel, and passes every message on unchanged. WebSocket close codes used here: **1008** means "policy violation" (we refused the request), and **1011** means "server error" (something broke on our side, so try again).

- **Health check.** `GET /healthz` returns `200 {"status":"ok"}` when Redis answers a `PING`, and `503 {"status":"redis_unavailable"}` when it doesn't. So Docker only calls realtime healthy when it can actually deliver events.
- **The live connection `WS /ws/crawls/{crawl_id}`.**
  - If `crawl_id` isn't a valid 12-character id, the connection is closed with **1008** before it is accepted.
  - Otherwise realtime accepts it and subscribes to `crawl:{crawl_id}`, with one Redis subscription per connection (OQ-21). **Only after Redis confirms the subscription** does it send `{"v":1,"type":"subscribed","crawl_id":"..."}`. This way, anything published after the page sees "subscribed" is sure to reach it.
  - It then forwards every Redis message on that channel to the browser as a text message, unchanged. It never reads the messages' contents; the only message it builds itself is `subscribed` (OQ-23).
  - Anything the browser sends is read and ignored.
  - When the browser disconnects, realtime unsubscribes. When the Redis connection drops, realtime closes the WebSocket with **1011**, so the browser knows to reconnect.
  - It doesn't check the database. A well-formed id for a crawl that doesn't exist just never receives events.

### Web

In plain words: the browser keeps a live connection that reconnects by itself, a tiny router for the new page, two forms (start and join), the crawl page, and a saved session so a refresh doesn't lose who you are.

- **The live connection in the browser (`liveSocket.ts`).**
  - The URL is `ws(s)://{location.host}/ws/crawls/{id}`, using `wss` (the encrypted form) when the page is on https.
  - Its status is one of `connecting`, `live`, `reconnecting` and `closed`.
  - Every time it receives `subscribed`, it reloads `GET /api/crawls/{id}` (the resync), so events missed while disconnected are recovered.
  - If the connection closes without the page asking, it reconnects after `nextDelay(attempt)`: the first wait is 500 ms, each later wait doubles, up to a cap of 10 s. Each wait is shifted up or down by up to 20% at random (**jitter**), so many pages don't all reconnect at the same instant. The random source is passed in, so tests can control it. The attempt count goes back to zero on `subscribed`. After the page calls `close()`, it doesn't reconnect.
  - The page shows the status as a small label (a "pill"): "Live" or "Reconnecting…".
- **Routing.** A small hand-written router decides which page to show for a URL (OQ-6). `/` is the M1 map, unchanged. `/c/:crawlId` is the crawl page. Any other URL, or a crawl URL with a bad id, shows the map. A trailing slash is fine. It changes pages with the browser's `history.pushState` and listens for back and forward with `popstate`. `main.tsx` renders `<Root/>`, which shows `App` (the map) or `CrawlPage`.
- **The "Start a crawl" form (`StartCrawl`).** The map's sidebar gets a "Start a crawl" button. It opens a form with a title, an optional date and time, your name, hobby chips (from the interests in `GET /api/filters`, labelled with `INTEREST_LABELS`), and an optional vibe text. On submit it calls `POST /api/crawls`, saves the session, and goes to `/c/{id}`.
- **The crawl page `/c/:crawlId` (`CrawlPage`).** It shows:
  - the title, date and host;
  - the live-status pill;
  - an **invite link**: the full URL (the site's origin plus `invite_path`) with a Copy button. Any member who has the invite token sees it;
  - the **member list**: each name, a host badge, and hobby chips;
  - a **join form** (`JoinForm`: name, hobbies, vibe) when the visitor isn't a member yet and the URL or saved session has an invite token. With no invite token, the page says "Ask the host for an invite link" and is read-only;
  - the **candidate cafés** (`CandidateList`), each with up and down buttons (your current vote highlighted), the up, down and score counts, and a "rule-based guess" note when `attr_source === 'rules'` (the café's tags were guessed by rules, not confirmed);
  - for members, a **café search box** (`CafePicker`) that calls `GET /api/cafes?q=` with a small limit and shows "Add" buttons (OQ-17);
  - a **live tally**: `candidate_added`, `member_joined` and `vote_cast` events update the page without a reload. Tapping the vote you already chose does nothing (OQ-12).
- **The saved session.** The browser's localStorage (small storage that survives a page reload) holds, under the key `beanthere:crawl:{crawlId}`, the JSON `{"memberId": number, "memberToken": string, "inviteToken": string, "name": string}`. A guest who opens an invite link has `inviteToken` saved before joining. If any api call returns 401, the page deletes `memberId` and `memberToken` (keeping `inviteToken`) and shows the join form again.
- **Web api functions (`api.ts`).** Crawl types and the functions `createCrawl`, `joinCrawl`, `getCrawl`, `addCandidate`, `vote`, plus an `ApiError` that carries the HTTP status.
- **Web tests.** Vitest runs with `npm test` (`vitest run`), in plain Node with no fake browser (`test: { environment: 'node' }` in `vite.config.ts`, or a separate `vitest.config.ts`). The UI-free modules have unit tests: router, invite link, session storage, backoff, event handling, live socket, and the crawl api client. Screen components are covered by `npm run build` and the manual browser checks; there is no jsdom or component testing library (OQ-5).
- **Dev server forward.** `vite.config.ts` gains a development-only forward of live connections: `'/ws': { target: process.env.REALTIME_URL ?? 'http://localhost:8002', ws: true }`.

### The scripted live check

In plain words: a script that acts like two people on a real running stack, so anyone can measure live speed and reconnects without opening a browser.

`services/realtime/scripts/live_check.py` uses Python's built-in `urllib` and the `websockets` library. It runs against a running stack.
- **Default mode:** it finds 2 cafés with `GET /api/cafes?limit=2`, creates a crawl with host "Ana", joins "Ben" with the invite, and adds a candidate. It opens two WebSockets through nginx, A for Ana and B for Ben, and waits for `subscribed` on both. Then Ben votes +1, and it times how long A takes to receive the matching `vote_cast`. Then Ana votes -1, timed to B. It prints both times and exits with code 0 (success) only if both are under 1.0 s.
- **`--restart` mode:** the same setup, then one WebSocket. It runs `docker compose restart realtime` (from the repo root) and reconnects using the same backoff timings as the web page. After the next `subscribed` it casts a vote and checks the event arrives. It prints how long reconnecting took, and exits 0 only if it reconnected and received the event within 30 s.
- **Options:** `--base`, the site address (default `http://localhost:8080`, matching `WEB_PORT`). The script never prints tokens.

### Settings (env vars)

- `SECRET_KEY` (api): the key that signs every token. Compose uses `${SECRET_KEY:-dev-insecure-change-me}`, which means "use the env var if set, otherwise this dev default". `.env.example` has the same value with the comment "dev only; production must set a long random value, e.g. `openssl rand -hex 32`". The api refuses to start if it is empty, and logs a warning (without the value) if it equals the dev default. There is no `APP_ENV` setting in M2 (OQ-22). Changing the key makes every existing member and invite token invalid.
- `REDIS_URL` (api and realtime): where Redis is. Compose uses `${REDIS_URL:-redis://redis:6379/0}`. It is internal and normally not changed.
- Test-only, never in compose: `TEST_DATABASE_URL` (already exists) and `TEST_REDIS_URL` (new). They point the tests at throwaway Postgres and Redis containers.
- `REALTIME_URL` is read only by the Vite development server's `/ws` forward (default `http://localhost:8002`). Realtime has no host port, so this is only useful when running realtime by hand outside Docker.
- No host port is hard-coded. `API_PORT` and `WEB_PORT` work as before.

### Deployment notes

- Environments: only local Docker Compose in M2. Deploying to a server is M5.
- `redis`: no host port, no volume. In M2 it only relays messages, so losing its data is harmless. M3 decides whether to keep data, because its Cohere budget counter must survive restarts (OQ-19).
- `realtime`: container port 8000, no host port, reachable only through nginx at `/ws/`.
- Data safety: the database change only adds tables and is safe to run again. M2 never needs `docker compose down -v`.
- In M5, Caddy (the HTTPS server in front of nginx) must also pass WebSocket upgrades for `/ws/`.
- **The M5 deploy must set a real `SECRET_KEY`**, and the deploy step must check it isn't the dev default.

## UI

Existing web pieces it uses:
- `App` (the M1 map page), `MapView`, `CafeCard`, `Filters` — unchanged, still shown at `/`. `App` gains the "Start a crawl" button in its sidebar (slice 6).
- `INTEREST_LABELS` from `labels.ts` — labels the hobby chips on the start and join forms (slice 6).
- `GET /api/filters` — the source of the hobby chips (slice 6). `GET /api/cafes?q=` — the café search (slice 7).

New pieces:
- New: `Root` in `main.tsx`, which shows the map or the crawl page based on the URL — slice 5.
- New: UI-free modules `router.ts`, `invite.ts`, `session.ts`, `backoff.ts`, `crawlState.ts`, `liveSocket.ts` — slice 5.
- New: `CrawlPage` — a placeholder in slice 5; header (title, date, host), invite link with Copy button, the no-invite message and the member list in slice 6; candidates, voting, the live tally and the live-status pill in slice 7.
- New: `StartCrawl` (the "Start a crawl" form) — slice 6.
- New: `JoinForm` — slice 6.
- New: `CandidateList` (shortlist with up and down buttons, your vote highlighted, counts, and the "rule-based guess" note) — slice 7.
- New: `CafePicker` (café search with "Add" buttons) — slice 7.
- New: the live-status pill ("Live" or "Reconnecting…") on `CrawlPage` — slice 7.

## Telemetry

Logs only. M2 comes before OpenTelemetry, which arrives in M5, and the milestone doesn't ask for any count, chart or audit. The log lines this spec does specify:

- **The api is running with the dev signing key** → a warning log line at api startup when `SECRET_KEY` equals the dev default. It never contains the key's value. Slice 1 (checked by AC5).
- **An event couldn't be published** (for example, Redis is down) → a warning log line from `publish_safely()` in the api; the write still succeeds. Slice 2 (the behaviour is checked by AC19 in slice 3).

No log line may contain `SECRET_KEY`, a member token or an invite token.

## Acceptance criteria

Each criterion has a stable ID and belongs to exactly one slice. Each says what must be true, then how we check it. "(manual)" means a person must check it in a browser. If nobody can, it is marked UNVERIFIED, which never counts as a pass, and handed to the owner. "(milestone promise)" marks the five promises this milestone exists to keep; each is proven by the slice it sits in.

In the checks, `$B` is the site address through nginx and `$T` is a scratch folder (see Test plan, "Shared setup"). "The api test command" means `cd services/api && uv run --python 3.13 pytest -rs`, with `TEST_DATABASE_URL` and `TEST_REDIS_URL` both set.

### Slice 1: Schema, migration and tokens (api)

- **AC1 (slice 1): The tables are created safely.** The schema code creates the `crawls`, `crawl_members`, `crawl_candidates` and `votes` tables with all their columns, keys and checks: a 12-character crawl id, one name per crawl ignoring case, one vote per member per café, a vote value of only -1 or 1, a voter who must be a member of that crawl, and a voted café that must be on that crawl's list. It works on a new database, on an existing M1 database, and when run twice. *How we check it:* tests run the schema twice on an empty database, and once on an M1 database: `test_schema.py::test_apply_schema_is_idempotent`, `test_schema.py::test_apply_schema_on_m1_database_adds_tables`.
- **AC2 (slice 1): Café reloads aren't blocked.** Deleting every row in `places` still works when crawl candidates and votes point at those cafés, because there is no database link from candidates to `places`. *How we check it:* a test adds a candidate and a vote, deletes all places, and then undoes it in the same transaction, so the M1 test data still has 7 places: `test_schema.py::test_deleting_places_with_candidates_does_not_fail`.
- **AC3 (slice 1): Member tokens can't be forged.** A member token checks out as the member it was made for. A token whose signature was changed, whose member id was swapped, that is badly formed, or that was signed with a different key, is rejected. *How we check it:* unit tests try each kind of bad token: `test_tokens.py::test_member_token_round_trip`, `::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`, `::test_malformed_tokens_rejected` (for `""`, `"abc"`, `"a.b.c"`, not base64, a member id that isn't a number, and a bad crawl id), `::test_other_secret_rejects`.
- **AC4 (slice 1): Invite and member tokens stay separate.** An invite token only works for its own crawl. An invite token is never accepted as a member token, and a member token is never accepted as an invite. *How we check it:* unit tests try each swap: `test_tokens.py::test_invite_token_verifies_only_for_its_crawl`, `::test_invite_token_is_not_a_member_token`, `::test_member_token_is_not_an_invite`.
- **AC5 (slice 1): The secret key is handled safely.** The api won't start with an empty `SECRET_KEY`, warns (without showing the key) when it is the dev default, and never writes the key to its logs. *How we check it:* `docker compose logs api | grep -c <SECRET_KEY value>` returns 0. Then start the api with `SECRET_KEY` set to empty and see it exit instead of becoming healthy.
- **AC6 (slice 1): Existing setups upgrade in place.** On an existing M1 database volume, `docker compose up -d --build` (without wiping data via `down -v`) creates the four tables. The api stays healthy across two restarts, and `GET /api/healthz` keeps its M1 shape. *How we check it:* rebuild, then `docker compose exec db psql -U ${POSTGRES_USER:-coffee} -d ${POSTGRES_DB:-coffee} -c '\dt'` shows `crawls`, `crawl_members`, `crawl_candidates` and `votes`. Run `docker compose restart api` twice: the api is healthy and `docker compose logs api` shows no errors. `curl -s $B/api/healthz` returns `{"status":"ok","places":<n>}`.
- **AC7 (slice 1): Nothing broke.** All 10 M1 api tests and the new tests pass, and none were skipped. *How we check it:* the api test command reports all passed, 0 skipped.

### Slice 2: Redis, the publisher, and create / join / get (api)

- **AC8 (slice 2): Redis runs privately.** The `redis` service is healthy, has no port open on the host, and the api waits for it before starting (`depends_on: redis: service_healthy`). *How we check it:* `docker compose up -d --build`, then `docker compose ps` shows `redis` healthy with no published port.
- **AC9 (slice 2): Creating a crawl works.** Creating a crawl returns 201 with the crawl, the host's member id, the host's member token, the invite token and the invite path. The host is listed as a member marked as host. A bad request body gets 422. *How we check it:* `test_crawls.py::test_create_crawl_returns_tokens_and_host_member`, `::test_create_crawl_validation_422`.
- **AC10 (slice 2): Only people with the link can join.** Joining with a valid invite returns 201 with the new member and their member token. A wrong or altered invite, or another crawl's invite, gets 401. An unknown crawl gets 404. A name already used in the crawl (ignoring case), or a 21st member, gets 409. *How we check it:* `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`, `::test_join_unknown_crawl_404`, `::test_join_duplicate_name_409`, `::test_join_member_cap_409`. Then by hand with curl: joining with the invite from the create call returns 201, joining with the invite altered returns 401, and `GET` then lists 2 members.
- **AC11 (slice 2): One call loads a crawl.** `GET /api/crawls/{id}` returns the full crawl (members, candidates and votes), with members in the order they joined and candidates in the order they were added. An unknown or badly formed id gets 404. *How we check it:* `test_crawls.py::test_get_crawl_snapshot`, `::test_get_unknown_or_malformed_crawl_404`.
- **AC12 (slice 2): Writes announce themselves.** Creating and joining each publish exactly one event on the Redis channel `crawl:{id}`, through a real Redis. Each event is compact JSON with `"v": 1`, its `type` (`crawl_created` or `member_joined`), the `crawl_id`, a UTC time `ts`, and the new crawl or member. *How we check it:* `test_crawls.py::test_create_publishes_crawl_created`, `::test_join_publishes_member_joined`, and the create and join part of `test_events.py::test_writes_publish_to_real_redis`. Then by hand: start a listener with `(timeout 5 docker compose exec -T redis redis-cli PSUBSCRIBE 'crawl:*' > $T/ev.txt &)`, then `curl -s -XPOST $B/api/crawls -H 'content-type: application/json' -d '{"title":"Check","host_name":"Ana"}'`. It returns 201 with `member_token` and `invite_token`, and `$T/ev.txt` contains `"type":"crawl_created"`.
- **AC13 (slice 2): All api tests ran and passed.** Every api test ran against real services, and all passed. *How we check it:* the api test command reports 0 failed and 0 skipped.

### Slice 3: Candidates, votes and permissions (api)

- **AC14 (slice 3): Members build the shortlist.** Any member can add a café (201, and a `candidate_added` event is published). Adding the same café again returns 200 with the existing entry and publishes nothing. A place that isn't a café gets 422. A 51st café gets 409. *How we check it:* `test_votes.py::test_add_candidate_any_member_201`, `::test_add_candidate_publishes_candidate_added`, `::test_add_candidate_duplicate_200_no_event`, `::test_add_candidate_rejects_non_cafe_422`, `::test_candidate_cap_409`. By hand, adding a café with curl and the host's token returns 201.
- **AC15 (slice 3): One vote per member per café.** A vote is saved, or replaces the member's earlier vote on that café. The response is 200 with the vote and the new count. A `vote_cast` event with the count is always published. A value other than -1 or 1 gets 422, and so does voting on a café that isn't on the list. *How we check it:* `test_votes.py::test_vote_upsert_and_tally`, `::test_vote_publishes_vote_cast_with_tally`, `::test_vote_value_must_be_plus_or_minus_one`, `::test_vote_on_non_candidate_422`. By hand, a +1 vote with curl returns 200 with `up=1` in the tally.
- **AC16 (slice 3): A tampered member token gets a 401 response. (milestone promise)** Any change to a member token (one signature character changed, the member id swapped but the old signature kept, or the token cut short) is rejected with 401, on both adding cafés and voting. *How we check it:* `test_votes.py::test_tampered_member_token_is_401` tries all three changes on both `/candidates` and `/votes`. The token unit tests `test_tokens.py::test_tampered_signature_rejected` and `::test_swapped_member_id_rejected` also pass. By hand, repeat the curl vote with the token's last character changed: 401.
- **AC17 (slice 3): Writes need a real member token.** A request with no token, or with the invite token sent as if it were a member token, gets 401. *How we check it:* `test_votes.py::test_missing_token_401`, `::test_invite_token_as_bearer_401`.
- **AC18 (slice 3): API tests cover join, vote and permissions, including that a token can't vote as another member. (milestone promise)** Automated tests against a real PostGIS database cover joining with good and bad invites, voting, and the 401 and 403 rules. A valid token sent with another member's `member_id` gets 403, and a valid token from another crawl gets 403. *How we check it:* `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`; `test_votes.py::test_vote_upsert_and_tally`, `::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`, `::test_missing_token_401`, `::test_invite_token_as_bearer_401`. Run with `pytest -rs`, with 0 skipped. By hand, a curl vote with Ben's token and Ana's `member_id`: 403.
- **AC19 (slice 3): Redis being down never loses a vote.** A write still returns its success code when publishing the event fails. *How we check it:* a test uses a publisher that always fails, and checks the vote is still saved and returned: `test_votes.py::test_vote_succeeds_when_publish_fails`.
- **AC20 (slice 3): Reloading café data doesn't break crawls.** `docker compose run --rm ingest --force` (a full reload of the café data) succeeds while candidates and votes exist, and `GET /api/crawls/{id}` still returns 200 afterwards. *How we check it:* run the reload; it exits 0; then `GET` the crawl and get 200. Also `test_schema.py::test_deleting_places_with_candidates_does_not_fail` passes.
- **AC21 (slice 3): The whole api is tested against real services.** All api tests pass against a real Postgres and a real Redis, including the vote event through real Redis. *How we check it:* the api test command reports 0 failed and 0 skipped, including the vote part of `test_events.py::test_writes_publish_to_real_redis`.

### Slice 4: The realtime service and the nginx /ws proxy

- **AC22 (slice 4): Health reflects Redis.** Realtime's `/healthz` returns 200 `{"status":"ok"}` when Redis is up, and 503 `{"status":"redis_unavailable"}` when it is down. *How we check it:* `test_ws.py::test_healthz_ok`; `test_ws.py::test_healthz_503_when_redis_down`, with `REDIS_URL` pointed at a port where nothing listens.
- **AC23 (slice 4): A realtime test shows that a published event reaches a connected client. (milestone promise)** A connection gets `subscribed` only once the Redis subscription is confirmed. An event published on `crawl:{id}` after that, from outside the realtime service, reaches the connection unchanged within 1 s. Two connections on the same crawl both get it, and a connection on a different crawl doesn't. *How we check it:* `test_ws.py::test_published_event_reaches_connected_client` uses a real Redis through `TEST_REDIS_URL`, publishes with a separate Redis client after `subscribed`, and checks the exact JSON arrives within 1 s. Also `test_ws.py::test_subscribed_message_on_connect`, `::test_two_clients_same_crawl_both_receive`, `::test_events_are_isolated_per_crawl`. Run with `pytest -rs`, with 0 skipped.
- **AC24 (slice 4): Bad input is refused and nothing leaks.** A bad crawl id is closed with code 1008. When a browser disconnects, its Redis subscription is removed. If the Redis connection is lost, the WebSocket is closed with code 1011, so the browser reconnects. *How we check it:* `test_ws.py::test_malformed_crawl_id_closed_1008`; `::test_client_disconnect_unsubscribes` (Redis's subscriber count for `crawl:{id}`, from `PUBSUB NUMSUB`, goes back to 0); `::test_redis_loss_closes_socket_1011` (cuts realtime's Redis connection with `CLIENT KILL TYPE pubsub`).
- **AC25 (slice 4): The new services are private.** After `docker compose up -d --build`, every service is healthy, and neither `realtime` nor `redis` has a port open on the host. *How we check it:* `docker compose ps` shows all services healthy, and `docker compose ps realtime` and `docker compose ps redis` show no host port.
- **AC26 (slice 4): Live votes are fast through the real stack.** On the running stack, through nginx, a vote from one member reaches the other member's live connection in under 1.0 s, in both directions. *How we check it:* `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B` exits 0 and prints both times under 1.0 s.
- **AC27 (slice 4): Connections recover after a restart.** After `docker compose restart realtime`, a connection reconnects by itself and receives the next event within 30 s. *How we check it:* `uv run --python 3.13 python scripts/live_check.py --base $B --restart` exits 0.
- **AC28 (slice 4): nginx finds a recreated realtime.** After the realtime container is recreated (so it gets a new network address), nginx still reaches it. *How we check it:* `docker compose up -d --force-recreate realtime`, then the default `live_check.py` still exits 0.
- **AC29 (slice 4): All realtime tests ran and passed.** *How we check it:* `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs` reports 0 failed and 0 skipped.

### Slice 5: Web test harness and pure logic

- **AC30 (slice 5): Web tests and build work.** `npm ci`, `npm test` and `npm run build` all pass in `services/web`. *How we check it:* `cd services/web && npm ci && npm test && npm run build`.
- **AC31 (slice 5): Links open the right page.** The router sends `/` to the map and `/c/<12-character id>` to the crawl page, sends a bad id to the map, and accepts a trailing slash. *How we check it:* `router.test.ts`, `parseRoute`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok".
- **AC32 (slice 5): Invite links and sessions work.** The invite URL is the site's origin plus the invite path. The invite token is read from `#invite=` in the URL, or is empty when there is none. The saved session loads back correctly for each crawl; clearing the member keeps the invite token; and broken saved data is treated as "no session" instead of crashing. *How we check it:* `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"; `session.test.ts` (with an in-memory stand-in for localStorage): "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null".
- **AC33 (slice 5): Reconnect waits are sensible.** The first wait is 500 ms, each wait doubles, waits stop growing at 10 s, and the random shift stays within 20% either way. *How we check it:* `backoff.test.ts`, `nextDelay`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%".
- **AC34 (slice 5): Events update the page correctly.** A new member or café is added once, even if its event arrives twice. A vote event updates the count and the member's vote, replacing their earlier vote. Events for other crawls, and event types the page doesn't know, are ignored. *How we check it:* `crawlState.test.ts`, `applyEvent`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types".
- **AC35 (slice 5): The live connection behaves.** Its status goes from `connecting` to `live` when `subscribed` arrives. It hands each event to the page. It reloads the crawl on every `subscribed`. After an unexpected close it reconnects after the backoff wait. It resets the wait after `subscribed`. It doesn't reconnect after the page closes it on purpose. It uses `wss` on https pages. *How we check it:* `liveSocket.test.ts`, with a fake WebSocket and fake timers: "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https".
- **AC36 (slice 5): The new route doesn't break M1. (manual, for the map part)** A crawl link `/c/<id>` is served (200) through nginx, and the map at `/` still loads. *How we check it:* `docker compose up -d --build web`, then `curl -s -o /dev/null -w '%{http_code}' $B/c/abcdefghijkl` returns 200. That the map at `/` still loads is checked by hand in a browser.

### Slice 6: Start a crawl, the join flow, the invite link and the member list (web)

- **AC37 (slice 6): The web app talks to the api correctly.** The crawl api functions send JSON, send the member token and `member_id` when voting, and raise an `ApiError` carrying the HTTP status when the api returns an error. `npm test` and `npm run build` pass. *How we check it:* `api.test.ts`, with a stubbed `fetch`: "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status"; then `cd services/web && npm test && npm run build`.
- **AC38 (slice 6): Shared links open the app.** After a crawl is created, `/c/<id>` returns the app's page (`index.html`, 200) through nginx. *How we check it:* `docker compose up -d --build web`; create a crawl with curl; `curl -s $B/c/<id>` returns `index.html` with 200.
- **AC39 (slice 6): The share-and-join flow works for real people. (manual)** A host can start a crawl from the map. A guest can open the invite link in another browser profile and join. Both members show after a refresh. Opening `/c/<id>` without an invite shows "Ask the host for an invite link" and no join form. *How we check it:* in a browser, start a crawl from the map, open the invite link in a private window, join, and see 2 members after a refresh. Then open the bare crawl link and see the message.

### Slice 7: Candidates, voting and the live tally with reconnect (web)

- **AC40 (slice 7): The finished UI builds and is tested.** `npm test` and `npm run build` pass, including tests for any new UI-free logic. *How we check it:* `cd services/web && npm test && npm run build`.
- **AC41 (slice 7): The whole stack still keeps the live promises by script.** On the full stack every service is healthy, and `live_check.py` passes in both its default and `--restart` modes through nginx. *How we check it:* `docker compose up -d --build`; `docker compose ps` shows every service healthy; `live_check.py --base $B` and `live_check.py --base $B --restart` both exit 0.
- **AC42 (slice 7): Two browser windows on the same crawl see each other's votes within 1 second. (milestone promise) (manual)** Two browser windows on the same crawl, as two different members, see each other's votes in under 1 second without reloading. The vote travels the real path: browser → nginx → api → Redis → realtime → nginx → other browser. *How we check it:* by hand in two browser windows. Supporting automated checks: `live_check.py --base $B` exits 0 with both times under 1.0 s through nginx; `test_ws.py::test_two_clients_same_crawl_both_receive`; `crawlState.test.ts` "vote_cast updates tally and votes"; `liveSocket.test.ts` "delivers parsed events to onEvent".
- **AC43 (slice 7): Restarting the `realtime` container makes the page reconnect on its own. (milestone promise) (manual)** With the crawl page open, `docker compose restart realtime` makes the pill show "Reconnecting…" and then "Live", with no reload. The page reloads the crawl to catch up, and a vote from another window still shows up afterwards. *How we check it:* by hand in a browser. Supporting automated checks: `live_check.py --base $B --restart` exits 0; `liveSocket.test.ts` "reconnects after an unexpected close using nextDelay", "resyncs on every subscribed", "resets attempts after subscribed", "does not reconnect after close()"; all of `backoff.test.ts`; `test_ws.py::test_redis_loss_closes_socket_1011`.
- **AC44 (slice 7): The voting screen is complete. (manual)** Each café shows up and down buttons with your current vote highlighted, the up, down and score counts, and the "rule-based guess" note when its tags were guessed (`attr_source === 'rules'`). Members can search for cafés and add them. If the api says your token is invalid (401), the page forgets your membership (keeping the invite) and shows the join form again. *How we check it:* by hand in a browser.

## Slices

### Slice 1: Schema, migration and tokens (api)

- ACs: AC1, AC2, AC3, AC4, AC5, AC6, AC7
- Ticket: none
- Changes: This slice creates the four database tables for crawls, and the code that makes and checks the two kinds of signed token. It comes first because every later slice reads or writes these tables and signs or checks these tokens, and it needs nothing beyond M1 and adds no new container. Afterwards there is nothing new in the browser: the four tables appear in the database, and the api still starts, survives restarts, and answers `/api/healthz` as before.
  - `services/api/app/schema.sql`: the four tables exactly as in Approach, "Schema".
  - `services/api/app/migrate.py`: `apply_schema`, run at api startup under a database lock.
  - `services/api/app/tokens.py`: member and invite tokens as in Approach, "Tokens".
  - `services/api/app/main.py`: at startup, read `SECRET_KEY` (refuse to start if empty; warn, without printing it, if it is the dev default) and call `apply_schema`.
  - `services/api/tests/conftest.py`: the test reset drops the new tables too (`DROP TABLE IF EXISTS votes, crawl_candidates, crawl_members, crawls, places, ingest_runs CASCADE`), then applies `001_schema.sql` as today; sets `SECRET_KEY=test-secret`.
  - `services/api/tests/test_tokens.py`, `services/api/tests/test_schema.py` (new).
  - `docker-compose.yml`: api gets `SECRET_KEY`.
  - `.env.example`: `SECRET_KEY`, with a comment that the value is for development only.

### Slice 2: Redis, the publisher, and create / join / get (api)

- ACs: AC8, AC9, AC10, AC11, AC12, AC13
- Ticket: none
- Changes: This slice adds Redis, and lets the api create a crawl, let a guest join with the invite, and return a crawl's full details; creating and joining each announce an event on Redis. It comes now because a crawl and its members must exist before anyone can add cafés or vote, and it readies the publisher and endpoint structure for the voting endpoints in slice 3. Afterwards, with curl, you can create a crawl, join it with the invite, read it back with two members, and see the `crawl_created` and `member_joined` events arrive in Redis.
  - `docker-compose.yml`: the `redis` service; api gets `REDIS_URL` and waits for Redis.
  - `.env.example`: `REDIS_URL`.
  - `services/api/pyproject.toml`, `services/api/uv.lock`: add the `redis` library (OQ-2).
  - `services/api/app/events.py` (new): the `Publisher` interface, `RedisPublisher`, the `crawl_created` and `member_joined` builders, and `publish_safely()`.
  - `services/api/app/crawls.py` (new): `POST /api/crawls`, `POST /api/crawls/{id}/join`, `GET /api/crawls/{id}`.
  - `services/api/app/crawl_queries.py` (new), `services/api/app/models.py`: the queries and the new shapes.
  - `services/api/app/main.py`: read `REDIS_URL`, set `app.state.publisher`, `include_router(crawls.router)`.
  - `services/api/tests/conftest.py`: the `publisher` fixture (`RecordingPublisher`) and the helpers `make_crawl()` and `join()`.
  - `services/api/tests/test_crawls.py` (new), `services/api/tests/test_events.py` (new; the create and join part).

### Slice 3: Candidates, votes and permissions (api)

- ACs: AC14, AC15, AC16, AC17, AC18, AC19, AC20, AC21
- Ticket: none
- Changes: This slice lets members add cafés to the shortlist and vote on them, checks every member token, refuses anyone pretending to be someone else, and announces each change. It comes now because it needs members from slice 2, and it finishes the api so realtime and the web pages are built against a complete, tested backend; it keeps two milestone promises (the tampered token and the api tests). Afterwards, with curl, you can add a café, vote and see the new count; a token with one character changed gets 401, and Ben's token voting as Ana gets 403.
  - `services/api/app/crawls.py`: `POST /api/crawls/{id}/candidates`, `POST /api/crawls/{id}/votes`, and `current_member`, which reads the `Authorization: Bearer` header and applies the 401 and 403 rules.
  - `services/api/app/crawl_queries.py`, `services/api/app/models.py`: candidate and vote queries, tallies, and shapes.
  - `services/api/app/events.py`: the `candidate_added` and `vote_cast` builders.
  - `services/api/tests/test_votes.py` (new).
  - `services/api/tests/test_events.py`: the vote part.

### Slice 4: The realtime service and the nginx /ws proxy

- ACs: AC22, AC23, AC24, AC25, AC26, AC27, AC28, AC29
- Ticket: none
- Changes: This slice adds the realtime service, which keeps live connections open to browsers and passes each crawl's events on to everyone watching it, teaches nginx to send live connections there, and adds a script that proves the whole live path works. It comes now because it needs the api events from slices 2 and 3, and proving live speed and reconnects by script before any page exists means the web slices are written against a working `/ws/`; it keeps the realtime-test promise. Afterwards there is no new page, but `docker compose ps` shows `realtime` healthy, and `live_check.py` shows a vote reaching another member in well under a second and a connection recovering after a restart.
  - `services/realtime/pyproject.toml`, `services/realtime/uv.lock` (new; OQ-2, OQ-4).
  - `services/realtime/Dockerfile` (new).
  - `services/realtime/app/__init__.py`, `services/realtime/app/main.py` (new): `/healthz`, the WebSocket, `subscribed`, and the 1008 and 1011 closes.
  - `services/realtime/tests/conftest.py`, `services/realtime/tests/test_ws.py` (new).
  - `services/realtime/scripts/live_check.py` (new).
  - `docker-compose.yml`: the `realtime` service; `web` waits for `realtime`.
  - `services/web/nginx.conf`: the `/ws/` rule with run-time address lookup.
  - `.env.example`: a comment that realtime also uses `REDIS_URL`.

### Slice 5: Web test harness and pure logic

- ACs: AC30, AC31, AC32, AC33, AC34, AC35, AC36
- Ticket: none
- Changes: This slice sets up web testing with Vitest and builds the small, UI-free pieces the crawl page needs: routing, invite links, the saved session, reconnect timing, applying events, and the live connection, each with tests. It comes now because the event formats and the `subscribed` message are settled after slice 4, and the reconnect and event logic behind the two live promises is easiest to prove with fakes, away from React, so slices 6 and 7 only connect tested pieces. Afterwards `/c/<id>` opens a placeholder page, the map at `/` works as before, and `npm test` runs the new web tests.
  - `services/web/package.json`, `services/web/package-lock.json`: add `vitest` (development only, OQ-5) and `"test": "vitest run"`.
  - `services/web/vite.config.ts`: Vitest in plain Node, and the development-only `/ws` forward.
  - `services/web/src/router.ts`, `invite.ts`, `session.ts`, `backoff.ts`, `crawlState.ts`, `liveSocket.ts` and their `*.test.ts` files (new).
  - `services/web/src/main.tsx`: render `<Root/>`, which shows `App` for `/` and `CrawlPage` for `/c/:id`.
  - `services/web/src/components/CrawlPage.tsx` (new): a placeholder.

### Slice 6: Start a crawl, the join flow, the invite link and the member list (web)

- ACs: AC37, AC38, AC39
- Ticket: none
- Changes: This slice adds the "Start a crawl" button on the map and the first real version of the crawl page: title, invite link with a Copy button, a join form for guests, and the member list; the page loads its data once, and live updates come in slice 7. It comes now because a guest can't vote until they can get into a crawl, and it uses the router and session from slice 5 and the api from slice 2; it gets two people into one crawl, which the live-votes promise needs. Afterwards, in a browser, you can start a crawl, open the invite link in a private window, join as a second person, and see both members after a refresh; without an invite you see "Ask the host for an invite link".
  - `services/web/src/api.ts`: crawl types, `createCrawl`, `joinCrawl`, `getCrawl`, `addCandidate`, `vote`, and `ApiError`.
  - `services/web/src/api.test.ts` (new).
  - `services/web/src/App.tsx`: the "Start a crawl" button and the `StartCrawl` form, in the map's sidebar only.
  - `services/web/src/components/StartCrawl.tsx`, `services/web/src/components/JoinForm.tsx` (new).
  - `services/web/src/components/CrawlPage.tsx`: header, invite link and Copy button, join form or no-invite message, member list.
  - `services/web/src/styles.css`.

### Slice 7: Candidates, voting and the live tally with reconnect (web)

- ACs: AC40, AC41, AC42, AC43, AC44
- Ticket: none
- Changes: This slice finishes the crawl page: members search for cafés and add them, vote up or down, and watch the counts change live, with a pill showing "Live" or "Reconnecting…". It comes last because it joins every earlier piece (the vote api, the live channel, the tested socket and event handling, and the joined member), and it keeps the two headline promises in a real browser. Afterwards two browser windows on the same crawl see each other's votes almost instantly, and restarting realtime makes the page recover on its own with no reload.
  - `services/web/src/components/CafePicker.tsx` (new): café search with `GET /api/cafes?q=` and "Add" buttons.
  - `services/web/src/components/CandidateList.tsx` (new): up and down buttons with your vote highlighted, counts, and the "rule-based guess" note.
  - `services/web/src/components/CrawlPage.tsx`: wire in `liveSocket` (the status pill, a reload on every `subscribed`, events applied with `applyEvent`); on a 401, clear the member part of the session and show the join form again.
  - `services/web/src/api.ts`, `services/web/src/crawlState.ts` (if needed), `services/web/src/styles.css`, plus tests for any new UI-free logic.

## Test plan

Commands are in the [README](../../README.md#tests). The rule for every run: tests use a real Postgres and a real Redis, never fakes of them (OQ-3). Web tests run in plain Node with fakes: an in-memory localStorage, a fake WebSocket, fake timers and a stub `fetch`.

**Skipped tests are not passes.** The api and realtime tests skip themselves when `TEST_DATABASE_URL` or `TEST_REDIS_URL` isn't set. Whoever checks the build must run with both set, using `pytest -rs` (which lists skipped tests and why), and confirm **0 skipped**.

### Shared setup

These commands start a throwaway Postgres and Redis for the tests, and set a few shell variables:

```bash
docker run -d --name bt-test-pg    -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine
docker run -d --name bt-test-redis -p 6380:6379 redis:7-alpine      # any free host port
export TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres
export TEST_REDIS_URL=redis://localhost:6380/0
B=http://localhost:${WEB_PORT:-8080}    # always go through nginx; the local .env has API_PORT=8001
T=$(mktemp -d)                          # scratch dir for check output
```

### Check commands

- api: `cd services/api && uv run --python 3.13 pytest -rs` (both test URLs exported).
- realtime: `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs`.
- live check: `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B`, and the same with `--restart`.
- web: `cd services/web && npm ci && npm test && npm run build`.
- ingest (unchanged, must still pass): `cd services/ingest && uv run --python 3.13 pytest`.
- stack: `docker compose up -d --build`, then `docker compose ps`.

### Automated tests per slice

**Slice 1.** `services/api/tests/test_tokens.py` (no database):
- `test_member_token_round_trip`: a token signed for a member checks out as that member.
- `test_tampered_signature_rejected`
- `test_swapped_member_id_rejected`
- `test_malformed_tokens_rejected` (for each of `""`, `"abc"`, `"a.b.c"`, not base64, a member id that isn't a number, a bad crawl id)
- `test_other_secret_rejects`: a token signed with a different key fails.
- `test_invite_token_verifies_only_for_its_crawl`
- `test_invite_token_is_not_a_member_token`
- `test_member_token_is_not_an_invite`

`services/api/tests/test_schema.py`:
- `test_apply_schema_is_idempotent`
- `test_apply_schema_on_m1_database_adds_tables`
- `test_deleting_places_with_candidates_does_not_fail` (runs in a transaction that is undone at the end, so the M1 test data still has 7 places)

Plus the 10 unchanged M1 tests in `test_api.py`.

**Slice 2.** `services/api/tests/test_crawls.py`:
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

`services/api/tests/test_events.py`: `test_writes_publish_to_real_redis`, create and join part (needs `TEST_REDIS_URL`; listens on Redis with redis-py and checks the event JSON).

**Slice 3.** `services/api/tests/test_votes.py`:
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

`services/api/tests/test_events.py`: `test_writes_publish_to_real_redis`, vote part.

**Slice 4.** `services/realtime/tests/test_ws.py` (real Redis through `TEST_REDIS_URL`; a fixture runs the app under uvicorn in a background thread on a free port; tests connect with `websockets` and use `asyncio.wait_for` time limits so a failure can't hang forever):
- `test_healthz_ok`
- `test_healthz_503_when_redis_down` (`REDIS_URL` pointed at a port nothing listens on)
- `test_subscribed_message_on_connect`
- `test_published_event_reaches_connected_client` (after `subscribed`, publishes with a separate Redis client and checks the exact JSON arrives within 1 s)
- `test_two_clients_same_crawl_both_receive`
- `test_events_are_isolated_per_crawl`
- `test_malformed_crawl_id_closed_1008`
- `test_client_disconnect_unsubscribes` (the subscriber count from `PUBSUB NUMSUB` goes back to 0)
- `test_redis_loss_closes_socket_1011` (cuts realtime's Redis connection with `CLIENT KILL TYPE pubsub`)

Plus the scripted checks: `live_check.py` in default and `--restart` modes, and again after `docker compose up -d --force-recreate realtime`.

**Slice 5.** `services/web/src/*.test.ts` (Vitest):
- `router.test.ts`, `parseRoute`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok"
- `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"
- `session.test.ts` (in-memory localStorage): "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null"
- `backoff.test.ts`, `nextDelay`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%"
- `crawlState.test.ts`, `applyEvent`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types"
- `liveSocket.test.ts` (fake WebSocket class and fake timers): "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https"

**Slice 6.** `services/web/src/api.test.ts` (stub `fetch`): "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status".

**Slice 7.** Tests for any new UI-free logic added in this slice; `npm run build`; both `live_check.py` modes on the full stack.

### Manual browser checks

These need a person with a browser. If none is available, the check is marked UNVERIFIED (not passed) and handed to the owner.
- Slice 5 (AC36): the map at `/` still loads and works as in M1.
- Slice 6 (AC39): start a crawl from the map; open the invite link in a private window and join; see 2 members after a refresh; open the bare crawl link and see "Ask the host for an invite link" with no join form.
- Slice 7 (AC42): two windows on the same crawl, as two members, see each other's votes in under 1 second without reloading.
- Slice 7 (AC43): with the crawl page open, `docker compose restart realtime` shows "Reconnecting…" then "Live" with no reload, and a vote from the other window still arrives.
- Slice 7 (AC44): vote buttons with your vote highlighted, counts, the "rule-based guess" note, café search and "Add", and a 401 clearing the membership and showing the join form.

### Whole-milestone check

After every slice is merged, a final check of the whole milestone runs on `main`. As well as every acceptance criterion, it re-runs:
- the `services/ingest` tests (21 tests);
- the `services/api` tests, with both test URLs set and 0 skipped;
- the `services/realtime` tests;
- `npm test` and `npm run build` in `services/web`;
- a fresh `git clone` into a temporary folder, then `docker compose up --build`, with every service healthy.

## Out of scope / open questions

Out of scope (deliberately not done here):
- Any Cohere call, ranking, the planner, user accounts and logins. Ranking is M3, the planner is M4, and accounts are not planned.
- The "Best for our group" sort and "vibe votes" (M3).
- Broadcasting a finished plan over the live channel (M4).
- Removing a candidate café, clearing a vote, deleting or editing a crawl (not planned yet).
- Tokens that expire or can be cancelled, and rate limiting (not planned yet).
- A map on the crawl page, and an "Add to crawl" button on the M1 café card (members add cafés with a search box instead; OQ-17).

Open questions. Each default is what the build uses unless the owner says otherwise on the spec PR.

- **OQ-1: How do existing M1 databases get the new tables?** Files in `db/init/` only run when the database is first created, so an existing database would never see a new one there. Default: the api runs `services/api/app/schema.sql` at every startup; it is safe to repeat and runs under a lock, and there is no `db/init/002` file, so the table definitions live in one place. Alternative: add `db/init/002_crawls.sql` for new databases and also run the same SQL at startup for old ones, keeping two copies in step. Affects slice 1. (owner; default stands unless changed)
- **OQ-2: Which library do the api and realtime use to talk to Redis?** Default: `redis` (redis-py, which includes an async version). We treat it as part of "Redis 7" in the fixed stack, but it is still a new Python dependency. Alternative: none proposed. Affects slices 2 and 4. (owner decides)
- **OQ-3: Do the tests use a real Redis or a fake one?** A fake is easier to set up but may behave differently from the real thing. Default: a real `redis:7-alpine` container through `TEST_REDIS_URL`, the same way tests already reach a real Postgres; most api tests use a recording fake publisher, plus one test with real Redis. Alternative: fakeredis, an in-memory imitation, which is a dependency outside the fixed stack. Affects slices 2, 3 and 4. (owner; default stands unless changed)
- **OQ-4: Do we formally list `websockets` as a development-only dependency of realtime,** for its tests and the live-check script? Default: yes; it is already installed as part of `uvicorn[standard]`, and listing it means it can't silently disappear. Alternative: use the copy `uvicorn[standard]` brings in, without listing it. Affects slice 4. (owner decides)
- **OQ-5: Do we add Vitest, and how much?** A fake browser would allow testing screens, at the cost of more dependencies. Default: add `vitest` as a web development-only dependency, running in plain Node, with no jsdom or Testing Library; screens are covered by `npm run build` and the manual browser checks. Alternative: also add jsdom and Testing Library, to test screens automatically. Affects slice 5. (owner decides)
- **OQ-6: How does the web app choose which page to show for a URL?** Default: a hand-written router of about 40 lines (`parseRoute`, `pushState`, `popstate`); there are only two pages, so a library isn't needed. Alternative: react-router, a well-known library, but a new dependency. Affects slice 5. (owner decides)
- **OQ-7: Who can see a crawl?** Default: reading a crawl (`GET /api/crawls/{id}`) and its live connection are open to anyone who has the crawl id, which is 12 random characters and hard to guess; every change needs a member token. Alternative: require a member or invite token to read a crawl and to open its live connection (sent as `?token=`); realtime would then also need `SECRET_KEY`. Affects slices 2 and 4. (owner decides)
- **OQ-8: How do invite tokens work?** Storing them would allow cancelling a link, but adds a column and more code. Default: a signature of the crawl id made with `SECRET_KEY`; nothing is stored, it never expires and can't be cancelled, and it travels in the link after `#invite=`, so it isn't sent to servers or written to logs. Alternative: none proposed. Affects slices 1, 2 and 6. (owner; default stands unless changed)
- **OQ-9: Do tokens expire?** Expiry is safer, but guests would need to rejoin. Default: not in M2; a member token stays valid until `SECRET_KEY` changes. Alternative: none proposed. Affects slice 1. (owner; default stands unless changed)
- **OQ-10: Is the host also a member?** If yes, the host can vote and add cafés like everyone else. Default: yes; the host is added as a member, marked as host, when the crawl is created, and gets a member token in the response. Alternative: none proposed. Affects slice 2. (owner; default stands unless changed)
- **OQ-11: Who may add cafés to the shortlist?** Default: any member; cafés can't be removed in M2. Alternative: none proposed. Affects slice 3. (owner; default stands unless changed)
- **OQ-12: Can someone take back a vote?** Default: no; a vote is up (+1) or down (-1), voting again replaces it, and tapping the vote you already chose does nothing. Clearing a vote would need a sixth endpoint, which the milestone doesn't list. Alternative: none proposed. Affects slices 3 and 7. (owner; default stands unless changed)
- **OQ-13: What if two people in one crawl pick the same name?** Default: the second gets 409 ("name taken"), ignoring upper and lower case; someone whose browser forgot them rejoins under a new name. Alternative: none proposed. Affects slices 1 and 2. (owner; default stands unless changed)
- **OQ-14: Is the crawl's "when" a real date and time, or free text?** Default: a real date and time with time zone (`timestamptz`), and optional, so M4 can check whether places are open at that time. Alternative: free text, like "Saturday afternoon"; friendlier, but M4 couldn't use it. Affects slices 1, 2 and 6. (owner; default stands unless changed)
- **OQ-15: Which hobby values are accepted?** Checking against the café data is stricter but ties crawls to the data. Default: the api only checks the format (lowercase letters and underscores, up to 32 characters, at most 10), and the web form only offers the known hobby chips from `/api/filters`. Alternative: the api checks each hobby against the interests found in `places`. Affects slices 2 and 6. (owner; default stands unless changed)
- **OQ-16: How big can a crawl get?** Default: up to 20 members and 50 candidate cafés; one more gets 409. The 50 matches M3, which ranks the top 50 candidates. Alternative: none proposed. Affects slices 2 and 3. (owner; default stands unless changed)
- **OQ-17: How do members add cafés to the shortlist?** Default: a café search box on the crawl page (`GET /api/cafes?q=`); an "Add to crawl" button on the map's café card is left for later. Alternative: add the button on the map's café card too. Affects slice 7. (owner; default stands unless changed)
- **OQ-18: Which Redis image do we use?** The alpine version is smaller; the plain tag matches the wording "redis:7" exactly. Default: `redis:7-alpine`; it is still Redis 7, and matches the project's use of the alpine PostGIS image for tests. Alternative: the plain `redis:7` image. Affects slices 2 and 4. (owner decides)
- **OQ-19: Does Redis keep its data on disk?** Default: no storage in M2, since Redis only relays messages here; M3 decides, because its Cohere budget counter must survive restarts. Alternative: add a storage volume now. Affects slice 2. (owner; default stands unless changed)
- **OQ-20: What happens if the api can't publish an event** (for example, Redis is down)? Default: log a warning, still save the change and return success; pages catch up when they next reconnect and reload the crawl. Alternative: none proposed. Affects slices 2 and 3. (owner; default stands unless changed)
- **OQ-21: How does realtime handle many browsers?** Default: one Redis subscription for each open WebSocket; the simplest design, and fine for demo-sized groups. Alternative: one shared subscription per realtime process, which hands messages out to the browsers itself; more efficient, more code. Affects slice 4. (owner; default stands unless changed)
- **OQ-22: How do we make sure production uses a real secret key?** Default: the api refuses to start only if `SECRET_KEY` is empty, and warns if it is the dev default; the M5 deploy step must check it was changed. There is no "production mode" setting in M2. Alternative: none proposed. Affects slice 1 and the M5 deploy. (owner; default stands unless changed)
- **OQ-23: How do we keep events compatible as later milestones add more?** Default: every event carries a version, `"v": 1`, and realtime passes messages on unchanged and never reads them, except the `subscribed` message it sends itself. Alternative: none proposed. Affects slices 2, 3 and 4. (owner; default stands unless changed)
- **OQ-24: May the spec add database columns beyond the ones the milestone's scope names?** Votes need a member number to point at, and the page needs a host flag and join times. Default: add `crawl_members.id`, `is_host` and `joined_at`; `crawl_candidates.added_by` and `added_at`; and `votes.updated_at`. No named column is renamed or removed. Alternative: only the columns the scope names. Affects slice 1. (owner decides)

## Build tracker

Status values: `not started`, `in review`, `merged`.

| Slice | Status | PR |
|---|---|---|
| 1: Schema, migration and tokens (api) | not started | |
| 2: Redis, the publisher, and create / join / get (api) | not started | |
| 3: Candidates, votes and permissions (api) | not started | |
| 4: The realtime service and the nginx /ws proxy | not started | |
| 5: Web test harness and pure logic | not started | |
| 6: Start a crawl, the join flow, the invite link and the member list (web) | not started | |
| 7: Candidates, voting and the live tally with reconnect (web) | not started | |
