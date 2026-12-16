# M2: Crawls, invites and live voting

- **Milestone:** M2, crawls, invites and live voting
- **Status:** building, once this spec PR is merged
- **Spec PR:** #2
- **Slices:** 7. See the Build tracker at the end.

Every spec uses these sections, in this order. The CLAUDE.md milestone section (`### M2: Crawls, invites and live voting`) is the contract. This spec adds detail and must never contradict it. If the two disagree, CLAUDE.md wins.

## 1. Problem statement

Today Bean There is a map for one person: you can filter cafés and see nearby activities, but you can't plan with friends. A host who wants to take a group out has no way to share a plan, collect each friend's hobbies, or let the group choose a café together. The milestone goal in CLAUDE.md: "one person makes a crawl and shares a link. Friends join as guests, add their hobbies, and vote on cafés. Everyone sees the votes change live." Solved means a host clicks "Start a crawl", sends a link, guests join with just a name (no accounts), everyone adds and votes on cafés, and every open page shows the tally change within a second, recovering on its own if the live connection drops. For the demo, this is the step that turns a café map into a group app, and it lays the crawl data and live channel that M3 (ranking) and M4 (the planner) build on.

## 2. What changes in the repo

- **New:**
  - Containers: `redis` (`redis:7-alpine`, OQ-18) and `realtime` (a new FastAPI app in `services/realtime`, WebSocket at `/ws/crawls/{crawl_id}`).
  - Tables: `crawls`, `crawl_members`, `crawl_candidates`, `votes`, created by an idempotent schema file the api applies at startup.
  - Endpoints: `POST /api/crawls`, `POST /api/crawls/{id}/join`, `POST /api/crawls/{id}/candidates`, `POST /api/crawls/{id}/votes`, `GET /api/crawls/{id}`. Realtime: `GET /healthz`, `WS /ws/crawls/{crawl_id}`.
  - Stateless HMAC member tokens and invite tokens, both signed with `SECRET_KEY`.
  - A versioned Redis event format (`"v": 1`). It becomes a fixed interface for M3 and M4.
  - Web: a "Start a crawl" button, a `/c/:crawlId` page, a hand-rolled client-side router, and Vitest with unit tests for all new web logic.
  - A scripted end-to-end live check, `services/realtime/scripts/live_check.py`, so a verifier can check latency and reconnects without a browser.
  - Dependencies: `redis` (redis-py) in api and realtime (OQ-2); `websockets` as a realtime dev dependency (OQ-4); `vitest` as a web dev dependency (OQ-5).
  - Env vars: `SECRET_KEY`, `REDIS_URL`.
- **Changed:**
  - `docker-compose.yml`: the two new services, new env vars and new `depends_on` entries.
  - `services/web/nginx.conf`: a `/ws/` proxy to `realtime`, with Upgrade headers and a runtime DNS resolver so restarts are picked up.
  - `services/api/app/main.py`: the lifespan applies the schema, reads `SECRET_KEY` and `REDIS_URL`, sets up the publisher, and includes the crawl router.
  - `services/api/tests/conftest.py`: a wider reset, `SECRET_KEY`, a recording publisher and crawl helpers.
  - Web `main.tsx`, `App.tsx`, `api.ts`, `styles.css`, `vite.config.ts`, `package.json`.
- **Stays the same:**
  - `GET /api/cafes`, `/api/cafes/{id}`, `/api/cafes/{id}/nearby`, `/api/filters` and `/api/healthz` keep their exact request and response shapes. `GET /api/healthz` still returns exactly `{"status": "ok", "places": N}`, because the M1 test `test_healthz` asserts that.
  - The `places` and `ingest_runs` tables do not change. `db/init/001_schema.sql` does not change.
  - The env vars `POSTGRES_*`, `WEB_PORT` and `API_PORT` keep their meaning.
  - The map at `/` behaves as before. The existing api Pydantic models and M1 web api functions don't change.
- **Out of scope:**
  - From CLAUDE.md, verbatim: any Cohere call, ranking, the planner, user accounts and logins.
  - Following from that, or deferred: the "Best for our group" sort and vibe votes (M3), plan broadcast events (M4), removing candidates, clearing a vote, deleting or editing a crawl, token expiry or revocation, rate limiting, a map on the crawl page, and an "Add to crawl" button on the M1 café card (OQ-17).

## 3. Context

### 3.1 Files changed

All paths are from the repo root.

| File | New or changed | What changes | Slice |
|---|---|---|---|
| `services/api/app/schema.sql` | new | The DDL for the four tables (3.2, R7), with `CREATE TABLE IF NOT EXISTS` and `CREATE [UNIQUE] INDEX IF NOT EXISTS`. | 1 |
| `services/api/app/migrate.py` | new | `apply_schema(conn)`: runs `schema.sql` in one transaction after `SELECT pg_advisory_xact_lock(hashtext('bean-there-schema'))`. | 1 |
| `services/api/app/tokens.py` | new | Pure token functions: `new_crawl_id()`, `sign_member`, `verify_member`, `invite_token`, `verify_invite`, `InvalidToken`. | 1 |
| `services/api/app/main.py` | changed | S1: lifespan reads `SECRET_KEY` (empty means fail; dev default means warn, without the value) and calls `apply_schema`. S2: reads `REDIS_URL`, sets `app.state.publisher`, `include_router(crawls.router)`. M1 routes don't change. | 1, 2 |
| `services/api/tests/conftest.py` | changed | S1: widen the reset to `DROP TABLE IF EXISTS votes, crawl_candidates, crawl_members, crawls, places, ingest_runs CASCADE`, then apply `001_schema.sql` as today; set `SECRET_KEY=test-secret`. S2: add the `publisher` fixture (`RecordingPublisher`) and the helpers `make_crawl()` and `join()`. M1 fixtures and place data don't change. | 1, 2 |
| `services/api/tests/test_tokens.py` | new | Pure token tests (no DB). | 1 |
| `services/api/tests/test_schema.py` | new | Schema idempotency, M1-upgrade and ingest-delete tests. | 1 (the ingest-delete test may land in 3) |
| `services/api/app/events.py` | new | S2: the `Publisher` protocol, `RedisPublisher(url)` (a lazy `redis.asyncio.from_url`), one event builder per type, and `publish_safely()` (R18). S3: builders for `candidate_added` and `vote_cast`. | 2, 3 |
| `services/api/app/crawls.py` | new | `APIRouter(prefix="/api/crawls")`. S2: create, join, get. S3: candidates, votes, and the `current_member` dependency that parses the Bearer header. | 2, 3 |
| `services/api/app/crawl_queries.py` | new | The SQL for crawls. `"when"` is always quoted. | 2, 3 |
| `services/api/app/models.py` | changed | New Pydantic request and response models. Existing models don't change. | 2, 3 |
| `services/api/pyproject.toml`, `services/api/uv.lock` | changed | Add `redis`. | 2 |
| `services/api/tests/test_crawls.py` | new | Create, join and get tests. | 2 |
| `services/api/tests/test_events.py` | new | `test_writes_publish_to_real_redis`: the create and join part in S2, the vote part in S3. | 2, 3 |
| `services/api/tests/test_votes.py` | new | Candidate, vote and permission tests. | 3 |
| `services/realtime/pyproject.toml`, `services/realtime/uv.lock` | new | Dependencies `fastapi`, `uvicorn[standard]`, `redis`. Dev group: pytest, `websockets`, and the same HTTP test client the api uses. | 4 |
| `services/realtime/app/__init__.py`, `services/realtime/app/main.py` | new | Lifespan builds a `redis.asyncio` client from `REDIS_URL`. Serves `GET /healthz` and `WS /ws/crawls/{crawl_id}` (R20, R21). | 4 |
| `services/realtime/Dockerfile` | new | Same pattern as the api: python:3.13-slim, uv 0.9, non-root `app` user, `EXPOSE 8000`, `HEALTHCHECK` against `http://localhost:8000/healthz`, `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers`. | 4 |
| `services/realtime/tests/conftest.py` | new | Skips without `TEST_REDIS_URL`. Provides the uvicorn-in-a-background-thread server fixture on a free port. | 4 |
| `services/realtime/tests/test_ws.py` | new | Realtime tests (3.2, "Tests"). | 4 |
| `services/realtime/scripts/live_check.py` | new | The scripted live check (R28). | 4 |
| `docker-compose.yml` | changed | S1: api `SECRET_KEY`. S2: `redis` service, api `REDIS_URL` and `depends_on: redis`. S4: `realtime` service, `web` `depends_on: realtime`. | 1, 2, 4 |
| `.env.example` | changed | S1: `SECRET_KEY` with its dev-only comment. S2: `REDIS_URL`. S4: a comment that realtime also uses `REDIS_URL`. | 1, 2, 4 |
| `services/web/nginx.conf` | changed | The `/ws/` location (R4). `/api/` doesn't change. | 4 |
| `services/web/package.json`, `services/web/package-lock.json` | changed | Add `vitest` (dev) and the script `"test": "vitest run"`. | 5 |
| `services/web/vite.config.ts` | changed | `test: { environment: 'node' }` (or a separate `vitest.config.ts`), and a dev-only proxy `'/ws': { target: process.env.REALTIME_URL ?? 'http://localhost:8002', ws: true }`. | 5 |
| `services/web/src/router.ts` + `router.test.ts` | new | `parseRoute`, `navigate`, `useRoute`. | 5 |
| `services/web/src/invite.ts` + `invite.test.ts` | new | `buildInviteUrl`, `readInvite`. | 5 |
| `services/web/src/session.ts` + `session.test.ts` | new | localStorage session (R26). | 5 |
| `services/web/src/backoff.ts` + `backoff.test.ts` | new | `nextDelay(attempt)`. | 5 |
| `services/web/src/crawlState.ts` + `crawlState.test.ts` | new | Types plus `applyEvent`, `fromDetail`. May be touched again in S7 if needed. | 5 (7) |
| `services/web/src/liveSocket.ts` + `liveSocket.test.ts` | new | `createLiveSocket({url, onEvent, onStatus, onResync, WebSocketImpl, timers, random})`. | 5 |
| `services/web/src/main.tsx` | changed | Render `<Root/>`, which switches between `App` (the M1 map) and `CrawlPage` by route. | 5 |
| `services/web/src/components/CrawlPage.tsx` | new | S5: placeholder. S6: header, invite link, join form, member list. S7: candidates, voting, live tally. | 5, 6, 7 |
| `services/web/src/api.ts` + `api.test.ts` | changed / new test | Crawl types, `createCrawl`, `joinCrawl`, `getCrawl`, `addCandidate`, `vote`, and an `ApiError` with `status`. M1 functions don't change. | 6 (7) |
| `services/web/src/App.tsx` | changed | The "Start a crawl" button and the `StartCrawl` form, in the sidebar only. | 6 |
| `services/web/src/components/StartCrawl.tsx` | new | The create-crawl form (R24). | 6 |
| `services/web/src/components/JoinForm.tsx` | new | The join form (R25). | 6 |
| `services/web/src/components/CandidateList.tsx` | new | Candidates with up and down buttons, counts, the rule-based note. | 7 |
| `services/web/src/components/CafePicker.tsx` | new | Café search (`GET /api/cafes?q=`) with "Add" buttons. | 7 |
| `services/web/src/styles.css` | changed | Styles for the new UI. | 6, 7 |

Not changed: `db/init/001_schema.sql`, `services/api/app/queries.py`, `services/api/Dockerfile` (it already copies `app/`, so `schema.sql` ships with it), `services/api/tests/test_api.py`, everything in `services/ingest`, `services/web/Dockerfile`.

### 3.2 Interfaces and design

The R-numbers are kept so slices and tests can refer to them.

#### Infrastructure
- **R1.** `docker-compose.yml` gains a `redis` service (`redis:7-alpine`, OQ-18) with the healthcheck `redis-cli ping` and `restart: unless-stopped`. It publishes no host port.
- **R2.** A new `realtime` service, built from `./services/realtime`, runs a FastAPI app on container port 8000. It publishes no host port, has a Docker `HEALTHCHECK` on `GET /healthz`, has `depends_on: redis: service_healthy`, and uses `restart: unless-stopped`.
- **R3.** `api` gains `depends_on: redis: service_healthy`, in addition to the existing `ingest: service_completed_successfully`. `web` gains `depends_on: realtime: service_healthy`, in addition to `api: service_healthy`.
- **R4.** nginx proxies `location /ws/` to `realtime:8000` with `proxy_http_version 1.1`, `Upgrade $http_upgrade`, `Connection "upgrade"` and `proxy_read_timeout 3600s`. It resolves the upstream at request time (`resolver 127.0.0.11 valid=10s ipv6=off;` plus a variable in `proxy_pass`). Reason: a restarted or recreated `realtime` container gets found again.

#### Schema
- **R6.** The api applies `services/api/app/schema.sql` at startup, inside one transaction guarded by `pg_advisory_xact_lock`. Every statement is idempotent (`CREATE ... IF NOT EXISTS`). Running it on a fresh database, on an M1 database, or twice in a row all succeed. Reason: existing M1 volumes get the new tables without `docker compose down -v`, and the DDL lives in one place (OQ-1).
- **R7.** Every column named in CLAUDE.md is kept with its name. The only extra columns are the ones marked **added** (OQ-24):
  - `crawls`: `id text PK` (12-char URL-safe random, `CHECK (id ~ '^[A-Za-z0-9_-]{12}$')`), `title text NOT NULL` (1 to 80 chars), `"when" timestamptz NULL` (quoted, because `when` is a reserved word; OQ-14), `host_name text NOT NULL`, `created_at timestamptz NOT NULL DEFAULT now()`.
  - `crawl_members`: **added** `id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY`, `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE`, `name text NOT NULL`, `interests text[] NOT NULL DEFAULT '{}'`, `vibe_text text NOT NULL DEFAULT ''`, **added** `is_host boolean NOT NULL DEFAULT false`, **added** `joined_at timestamptz NOT NULL DEFAULT now()`. A `UNIQUE (crawl_id, id)` constraint and a unique index on `(crawl_id, lower(name))`.
  - `crawl_candidates`: `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE`, `place_id text NOT NULL`, **added** `added_by bigint NULL REFERENCES crawl_members(id) ON DELETE SET NULL`, **added** `added_at timestamptz NOT NULL DEFAULT now()`, with `PRIMARY KEY (crawl_id, place_id)`. There is **no foreign key to `places`**. Reason: ingest runs `DELETE FROM places` on reload, and a foreign key would make it fail.
  - `votes`: `crawl_id text NOT NULL`, `member_id bigint NOT NULL`, `place_id text NOT NULL`, `value smallint NOT NULL CHECK (value IN (-1, 1))`, **added** `updated_at timestamptz NOT NULL DEFAULT now()`, with `PRIMARY KEY (crawl_id, member_id, place_id)`, `FOREIGN KEY (crawl_id, member_id) REFERENCES crawl_members (crawl_id, id) ON DELETE CASCADE` and `FOREIGN KEY (crawl_id, place_id) REFERENCES crawl_candidates (crawl_id, place_id) ON DELETE CASCADE`.
- **R8.** `docker compose run --rm ingest --force` still succeeds when crawls with candidates and votes exist.

#### Tokens
- **R9.** The **member token** is `b64u(payload) + "." + b64u(sig)`, where:
  - `payload = f"{crawl_id}.{member_id}"` (UTF-8);
  - `sig = HMAC-SHA256(key=SECRET_KEY, msg=b"member:" + payload)`;
  - `b64u` is URL-safe base64 with no `=` padding.

  Verification uses `hmac.compare_digest`. It rejects anything that isn't exactly 2 dot-separated parts, has bad base64, a bad signature, a crawl id that doesn't match the id regex, or a member id that isn't a positive integer.
- **R10.** The **invite token** is `b64u(HMAC-SHA256(key=SECRET_KEY, msg=b"invite:" + crawl_id))`, which is 43 characters. It is deterministic and stateless; no column stores it (OQ-8). The `member:` and `invite:` prefixes keep the two kinds apart, so neither can be used as the other.
- **R11.** Member tokens are sent as `Authorization: Bearer <member_token>`. Invite tokens are sent in the join request body. The web share link carries the invite in the URL fragment: `/c/{crawl_id}#invite={invite_token}`. Reason: browsers don't send the fragment to the server, so it stays out of access logs.
- Tokens don't expire in M2 (OQ-9). A member token is valid until `SECRET_KEY` changes.

Function signatures in `app/tokens.py`: `new_crawl_id()`, `sign_member(secret, crawl_id, member_id)`, `verify_member(secret, token) -> (crawl_id, member_id)` (raises `InvalidToken`), `invite_token(secret, crawl_id)`, `verify_invite(secret, crawl_id, token) -> bool`.

#### Endpoints: shared rules
- Every error uses FastAPI's default body, `{"detail": ...}`.
- A path `{id}` that doesn't match `^[A-Za-z0-9_-]{12}$` returns 404.
- For write endpoints, checks run in this order: **401** (token missing, malformed, tampered, or its member row doesn't exist) → **403** (the token is valid but its crawl isn't this crawl, or the body's `member_id` isn't the token's member) → **404** (crawl not found) → **409** (cap or conflict) → **422** (validation). Pydantic body validation can return 422 at any point; tests that target auth send valid bodies.

Shared JSON shapes:
- `Member`: `{"id": 12, "name": "Ben", "interests": ["books"], "vibe_text": "quiet corner", "is_host": false, "joined_at": "2026-12-14T18:00:00Z"}`
- `Candidate`: `{"place_id": "...", "name": "...", "address": "...|null", "locality": "...|null", "style": "independent", "price_tier": 2, "vibes": ["cozy"], "attr_source": "rules", "lon": -79.39, "lat": 43.64, "added_by": 12, "added_at": "...", "up": 1, "down": 0, "score": 1}`
- `Tally`: `{"place_id": "...", "up": 1, "down": 0, "score": 1}`, where `score = up - down`.
- `Vote`: `{"member_id": 12, "place_id": "...", "value": 1}`
- `CrawlDetail`: `{"id", "title", "when": "ISO-8601|null", "host_name", "created_at", "members": [Member], "candidates": [Candidate], "votes": [Vote]}`. Members are ordered by `joined_at, id`. Candidates are ordered by `added_at, place_id`. Reason: a stable order, so rows don't jump while people vote. A candidate whose place no longer exists in `places` is left out, along with its votes.

Validation shared by create and join:
- `name` and `host_name`: stripped, 1 to 40 chars.
- `title`: stripped, 1 to 80 chars.
- `vibe_text`: up to 280 chars, default `""`.
- `interests`: up to 10 items, each matching `^[a-z_]{1,32}$`, de-duplicated, default `[]` (OQ-15).
- `when`: an ISO-8601 datetime with an offset, or null.

Caps (OQ-16): 20 members and 50 candidates per crawl.

#### Endpoints
- **R12. `POST /api/crawls`.** No auth.
  - Request: `{"title": str, "when": str|null, "host_name": str, "interests": [str], "vibe_text": str}`.
  - **201**: `{"crawl": CrawlDetail, "member_id": int, "member_token": str, "invite_token": str, "invite_path": "/c/{id}#invite={invite_token}"}`.
  - The host is auto-joined as a member with `is_host=true`, using `host_name`, `interests` and `vibe_text` (OQ-10).
  - Publishes `crawl_created`.
  - **422** on validation errors.
- **R13. `POST /api/crawls/{id}/join`.** No Bearer token.
  - Request: `{"invite_token": str, "name": str, "interests": [str], "vibe_text": str}`.
  - **201**: `{"member": Member, "member_token": str}`.
  - Publishes `member_joined`.
  - Errors: **401** if the invite token is invalid or belongs to another crawl; **404** if the crawl is unknown (checked after the invite, which can only be valid for a well-formed id); **409** if the name is already taken in this crawl (case-insensitive, OQ-13) or the crawl already has 20 members; **422** on validation errors.
- **R14. `POST /api/crawls/{id}/candidates`.** Needs a Bearer member token. **Any member** may add candidates (OQ-11).
  - Request: `{"place_id": str}`.
  - **201** `Candidate` for a new candidate (up=down=score=0), and it publishes `candidate_added`.
  - **200** with the existing `Candidate` if the place is already a candidate. No event is published, because nothing was written.
  - Errors: 401, 403, 404; **409** if the crawl already has 50 candidates; **422** if `place_id` isn't an existing `kind='cafe'` place.
- **R15. `POST /api/crawls/{id}/votes`.** Needs a Bearer member token.
  - Request: `{"member_id": int, "place_id": str, "value": -1|1}`. `member_id` is required and must equal the token's member, or the response is **403**.
  - Upserts on `(crawl_id, member_id, place_id)`, so one vote per member per place. Voting again replaces the value.
  - **200**: `{"vote": Vote, "tally": Tally}`.
  - Always publishes `vote_cast`, even when the value didn't change.
  - Errors: 401, 403, 404; **422** if `value` isn't -1 or 1 (0, 2 and strings are rejected) or if `place_id` isn't a candidate of this crawl.
  - There is no way to clear a vote in M2 (OQ-12).
- **R16. `GET /api/crawls/{id}`.** No auth (OQ-7). **200** `CrawlDetail`. **404** for an unknown or malformed id.

#### Events (a fixed interface from M2 on)
- **R17.** After a successful commit, each write calls `PUBLISH crawl:{crawl_id} <json>`. The JSON is compact UTF-8, and every event has `"v": 1`, `"type"`, `"crawl_id"` and `"ts"` (an ISO-8601 UTC time) (OQ-23). The types are:
  - `crawl_created`: `{"v":1,"type":"crawl_created","crawl_id","ts","crawl":{"id","title","when","host_name","created_at"},"member":Member}`
  - `member_joined`: `{"v":1,"type":"member_joined","crawl_id","ts","member":Member}`
  - `candidate_added`: `{"v":1,"type":"candidate_added","crawl_id","ts","candidate":Candidate}`
  - `vote_cast`: `{"v":1,"type":"vote_cast","crawl_id","ts","vote":Vote,"tally":Tally}`

  Later milestones may add types, but must not change these.
- **R18.** If publishing fails (for example, Redis is down), the api logs a warning and still returns the 2xx (OQ-20). Reason: the database write is the source of truth. Clients catch up through the resync in R22.
- **R19.** All publishing goes through one `Publisher` object on `app.state.publisher`, with the method `async publish(crawl_id: str, event: dict) -> None`. In production it is backed by `redis.asyncio`. Tests swap in a recording fake. Event builders live in `events.py`, one per type, so each shape lives in one place.

#### Realtime service
- **R20.** `GET /healthz` returns `200 {"status":"ok"}` when Redis `PING` succeeds, and `503 {"status":"redis_unavailable"}` when it doesn't.
- **R21.** `WS /ws/crawls/{crawl_id}`:
  - A `crawl_id` that doesn't match the id regex is closed with code **1008** before it is accepted.
  - Otherwise the service accepts the connection, subscribes to `crawl:{crawl_id}` (one pub/sub per connection, OQ-21), and **only after the subscription is confirmed** sends `{"v":1,"type":"subscribed","crawl_id":"..."}`.
  - It then forwards every Redis message on that channel to the client as a text frame, unchanged. It never parses payloads, apart from sending its own `subscribed` message (OQ-23).
  - Client-to-server frames are read and ignored.
  - When the client disconnects, it unsubscribes. When Redis drops, it closes the socket with **1011**, so the client reconnects.
  - It doesn't check the database; a well-formed but unknown id simply never receives events.

#### Data flow
1. A browser calls `POST /api/crawls/{id}/votes` through nginx to the api.
2. The api upserts the vote and computes the tally in one transaction, commits, then runs `PUBLISH crawl:{id}`.
3. Redis delivers the message to `realtime`, which has one pub/sub per WebSocket.
4. `realtime` forwards it through the nginx `/ws/` proxy to every browser on that crawl.
5. Each browser runs `applyEvent` and re-renders.

The api never talks to realtime directly.

#### Web
- **R22.** Live client (`liveSocket.ts`):
  - The URL is `ws(s)://{location.host}/ws/crawls/{id}` (`wss` on https).
  - Statuses are `connecting`, `live`, `reconnecting` and `closed`.
  - Each time the client receives `subscribed`, it refetches `GET /api/crawls/{id}` (a resync), so events missed while disconnected are recovered.
  - On any close it didn't ask for, it reconnects after `nextDelay(attempt)`: base 500 ms, doubling, capped at 10 s, with ±20% jitter from an injected random source. The attempt count resets on `subscribed`. After `close()` it doesn't reconnect.
  - The status shows on the page as a pill: "Live" or "Reconnecting…".
- **R23.** Routing uses a hand-rolled router (OQ-6). `/` is the M1 map, unchanged. `/c/:crawlId` is the crawl page. Anything else falls back to the map. A bad crawl id falls back to the map; a trailing slash is fine. It uses `history.pushState` and `popstate`; nginx's existing `try_files ... /index.html` already serves deep links.
- **R24.** The map sidebar has a "Start a crawl" button. It opens a form with title, optional date and time, your name, hobby chips (from `GET /api/filters` interests, labelled with `INTEREST_LABELS`) and an optional vibe text. On submit it calls `POST /api/crawls`, saves the session (R26) and navigates to `/c/{id}`.
- **R25.** The crawl page `/c/:crawlId` shows:
  - title, date and host;
  - the live-status pill;
  - an **invite link** (an absolute URL built from `invite_path`, i.e. origin + `invite_path`) with a Copy button, visible to any member who has the invite token;
  - the **member list** (name, a host badge, hobby chips);
  - a **join form** (name, hobbies, vibe) when the visitor isn't a member yet and the URL or storage has an invite token. With no invite token, the page shows "Ask the host for an invite link" and stays read-only;
  - **candidate cafés**, each with up and down buttons (the member's current vote highlighted), up/down/score counts, and the rule-based-guess note when `attr_source === 'rules'`;
  - for members, a **café search box** that calls `GET /api/cafes?q=` with a small limit and has "Add" buttons (OQ-17);
  - a **live tally**: `candidate_added`, `member_joined` and `vote_cast` events update the page without a reload. Tapping your current vote choice does nothing (OQ-12).
- **R26.** The session is stored in `localStorage` under the key `beanthere:crawl:{crawlId}` as `{"memberId": number, "memberToken": string, "inviteToken": string, "name": string}`. A guest who opens an invite link has `inviteToken` stored before joining. When an api call returns 401, the page clears `memberId` and `memberToken` (keeping `inviteToken`) and shows the join form again.
- **R27.** Vitest is set up (`npm test` runs `vitest run`, in the node environment). These pure modules have unit tests: router, invite link, session storage, backoff, event reducer, live socket, and the crawl api client. `npm run build` passes. Components are covered by `npm run build` and the manual checks (no jsdom or Testing Library, OQ-5).

#### Verification tooling
- **R28.** `services/realtime/scripts/live_check.py` (stdlib `urllib`, plus `websockets` from the dev group) runs against a live stack:
  - **Default mode:** it finds 2 cafés with `GET /api/cafes?limit=2`, creates a crawl (host "Ana"), joins "Ben" with the invite, adds a candidate, and opens WS clients A (Ana) and B (Ben) through nginx, waiting for `subscribed` on both. Then Ben votes +1, and it times how long A takes to receive the matching `vote_cast`. Then Ana votes -1, timed to B. It prints both latencies and exits 0 only if both are under 1.0 s.
  - **`--restart` mode:** the same setup, then one WS client. It runs `docker compose restart realtime` (cwd = repo root) and reconnects with the same backoff schedule as the web. After the next `subscribed` it casts a vote and checks the event arrives. It prints the reconnect time and exits 0 only if it reconnected and received the event within 30 s.
  - **Options:** `--base` (default `http://localhost:8080`, from `WEB_PORT`). The script never prints tokens.

#### Tests (full list)

`services/api/tests/test_tokens.py` (pure, no DB):
- `test_member_token_round_trip`
- `test_tampered_signature_rejected`
- `test_swapped_member_id_rejected`
- `test_malformed_tokens_rejected` (parametrized: `""`, `"abc"`, `"a.b.c"`, non-base64, non-integer member id, bad crawl id)
- `test_other_secret_rejects`
- `test_invite_token_verifies_only_for_its_crawl`
- `test_invite_token_is_not_a_member_token`
- `test_member_token_is_not_an_invite`

`services/api/tests/test_schema.py`:
- `test_apply_schema_is_idempotent`
- `test_apply_schema_on_m1_database_adds_tables`
- `test_deleting_places_with_candidates_does_not_fail` (runs in a transaction that is rolled back, so the M1 place count stays 7)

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
- `test_tampered_member_token_is_401` (flipped signature char, swapped member id with the old signature, truncated token, each on both `/candidates` and `/votes`)
- `test_invite_token_as_bearer_401`
- `test_cannot_vote_as_another_member_403`
- `test_token_from_other_crawl_403`
- `test_vote_succeeds_when_publish_fails`

`services/api/tests/test_events.py`:
- `test_writes_publish_to_real_redis` (needs `TEST_REDIS_URL`; subscribes with redis-py, creates a crawl and votes, and asserts the event JSON)

`services/realtime/tests/test_ws.py` (real Redis through `TEST_REDIS_URL`; a fixture runs the app under uvicorn in a background thread on a free port; tests connect with `websockets` using `asyncio.wait_for` timeouts so a failure can't hang):
- `test_healthz_ok`
- `test_healthz_503_when_redis_down` (`REDIS_URL` pointed at an unused port)
- `test_subscribed_message_on_connect`
- `test_published_event_reaches_connected_client` (publishes with a separate Redis client after `subscribed` and asserts the exact JSON arrives within 1 s)
- `test_two_clients_same_crawl_both_receive`
- `test_events_are_isolated_per_crawl`
- `test_malformed_crawl_id_closed_1008`
- `test_client_disconnect_unsubscribes` (`PUBSUB NUMSUB crawl:{id}` goes back to 0)
- `test_redis_loss_closes_socket_1011` (`CLIENT KILL TYPE pubsub` on the test Redis)

`services/web/src/*.test.ts` (vitest; the `describe` / `it` names):
- `router.test.ts`, `parseRoute`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok"
- `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"
- `session.test.ts` (in-memory Storage): "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null"
- `backoff.test.ts`, `nextDelay`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%"
- `crawlState.test.ts`, `applyEvent`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types"
- `liveSocket.test.ts` (fake WebSocket class and fake timers): "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https"
- `api.test.ts` (stub `fetch`): "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status"

### 3.3 Constraints and assumptions

**Stack and guardrails (from CLAUDE.md)**
- Fixed stack only: Python 3.13 + uv + FastAPI + psycopg 3 for api and realtime; React 19 + TypeScript + Vite for web, served by nginx; Postgres 17 + PostGIS; Redis 7 (new in M2). Host tests run with `uv run --python 3.13`.
- Items outside the fixed stack, each with an open question: `redis` (redis-py, with asyncio) in api and realtime (OQ-2); `websockets` as a realtime dev dependency, already installed through `uvicorn[standard]` (OQ-4); `vitest` as a web dev dependency (OQ-5). Nothing else is new: no react-router, no fakeredis, no jsdom.
- Pick a vitest version whose peer range accepts the installed `vite ^8`. Check with `npm view vitest peerDependencies`.
- No Cohere calls in M2. No external services; no external URLs beyond the existing OpenFreeMap tiles.
- Every long-running service has a healthcheck. `docker compose up --build` works after every slice.
- Secrets come from env and are never logged. The api never prints `SECRET_KEY`; `live_check.py` never prints tokens.
- The UI says when data is a rule-based guess (`attr_source = 'rules'`).

**Env vars (R5)**
- `SECRET_KEY` (api). Compose uses `${SECRET_KEY:-dev-insecure-change-me}`. `.env.example` has the same value with the comment "dev only; production must set a long random value, e.g. `openssl rand -hex 32`". The api refuses to start if it is empty, and logs a warning (without the value) when it equals the dev default. There is no `APP_ENV` in M2 (OQ-22). Changing the key invalidates every member and invite token.
- `REDIS_URL` (api, realtime). Compose uses `${REDIS_URL:-redis://redis:6379/0}`. It is internal and normally not overridden.
- Test-only, never in compose: `TEST_DATABASE_URL` (existing) and `TEST_REDIS_URL` (new).
- No host port is hardcoded. `API_PORT` and `WEB_PORT` behave as before. The dev machine uses `API_PORT=8001` in `.env` because host port 8000 is busy, so every verifier check goes through `WEB_PORT` (nginx).
- `REALTIME_URL` is read only by the Vite dev server proxy (`'/ws'`, default `http://localhost:8002`). It is dev-only; realtime has no host port, so this proxy is only useful when running realtime locally.

**How tests reach real services (OQ-3)**
- API tests use a real PostGIS through `TEST_DATABASE_URL`, as in M1. Most API tests use an in-process `RecordingPublisher`; `test_events.py` uses a real Redis through `TEST_REDIS_URL`.
- Realtime tests use a real `redis:7-alpine` container through `TEST_REDIS_URL`. No fakeredis.
- **Skips are not passes.** API and realtime tests skip when `TEST_DATABASE_URL` or `TEST_REDIS_URL` isn't set. The verifier must run with both set, using `pytest -rs`, and confirm **0 skipped**.
- Web tests run in the node environment with fakes (in-memory Storage, fake WebSocket, fake timers, stub `fetch`).

**Deployment notes**
- Environments: local Docker Compose only in M2. Deploying is M5.
- `redis` (`redis:7-alpine`): no host port, no volume. In M2 it is pub/sub only, so losing its data is harmless. M3 decides on persistence for the budget counter (OQ-19).
- `realtime` (built from `services/realtime`): container port 8000, no host port, reachable only through nginx at `/ws/`.
- Startup order: `db` (healthy) → `ingest` (completed) and `redis` (healthy) → `api` (healthy; applies `schema.sql`) and `realtime` (healthy) → `web`.
- Healthchecks: `redis` uses `redis-cli ping` in compose. `realtime` uses a Dockerfile `HEALTHCHECK` that hits `/healthz`, which checks Redis `PING`. The existing api and web checks don't change.
- Data safety: the migration is additive and idempotent. M2 never needs `docker compose down -v`.
- nginx: WebSockets need `proxy_read_timeout 3600s`. The runtime `resolver 127.0.0.11` is Docker's embedded DNS. M5's Caddy, in front of nginx, must pass WebSocket upgrades for `/ws/` too.
- **M5 deploy must set a real `SECRET_KEY`**, and deploy-worker must check that it isn't the default.

**Assumptions about M1**
- `places` has `kind` (`cafe`/`activity`) and the columns `Candidate` reads; ingest reloads with `DELETE FROM places` (`services/ingest/ingest/load.py`) and supports `--force`.
- `GET /api/cafes` accepts `q` and `limit`, which the café picker and `live_check.py` use.
- `GET /api/filters` returns interest counts, and `labels.ts` has `INTEREST_LABELS`.
- nginx already has `try_files $uri /index.html`, so `/c/...` deep links work.
- The api image has a `HEALTHCHECK` on `/api/healthz`, which `web` already depends on.
- M1 has 10 api tests and 21 ingest tests, which must keep passing unchanged.

**Gate 3 whole-milestone verification** also re-runs:
- `services/ingest` pytest (21 tests);
- `services/api` pytest with both test URLs set and 0 skipped;
- `services/realtime` pytest;
- `services/web` `npm test` and `npm run build`;
- a fresh `git clone` into a temp folder followed by `docker compose up --build`, with every service healthy.

## 4. Slices

Slices are built in order, each as its own PR merged by the owner. The app must still start with `docker compose up --build` after every slice.

Shared setup for the checks below:
```bash
docker run -d --name bt-test-pg    -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine
docker run -d --name bt-test-redis -p 6380:6379 redis:7-alpine      # any free host port
export TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres
export TEST_REDIS_URL=redis://localhost:6380/0
B=http://localhost:${WEB_PORT:-8080}    # always go through nginx; the local .env has API_PORT=8001
T=$(mktemp -d)                          # scratch dir for check output
```
"The api pytest command" below means `cd services/api && uv run --python 3.13 pytest -rs`, with both test URLs exported.

### Slice 1: Schema, migration and tokens (api)
- **What it does:** adds `schema.sql` and `apply_schema`, run at api startup, so the four crawl tables exist on fresh and existing M1 databases. Adds the pure HMAC member and invite token functions. Adds `SECRET_KEY` handling: fail when empty, warn on the dev default, never log the value.
- **Why:** every later slice reads or writes these tables and signs or checks these tokens. It comes first because it has no dependencies beyond M1 and adds no new container, so the stack stays exactly as healthy as M1 while the data model and security core are proven in isolation.
- **Files:** `services/api/app/schema.sql`, `services/api/app/migrate.py`, `services/api/app/tokens.py`, `services/api/app/main.py`, `services/api/tests/conftest.py`, `services/api/tests/test_tokens.py`, `services/api/tests/test_schema.py`, `docker-compose.yml` (api `SECRET_KEY`), `.env.example`.
- **Acceptance criteria:**
  - **S1-AC1:** `apply_schema` creates `crawls`, `crawl_members`, `crawl_candidates` and `votes` with the R7 columns and constraints, and succeeds on a fresh database, on an M1 database, and when run twice.
  - **S1-AC2:** deleting all `places` rows succeeds while candidates and votes reference them (no foreign key to `places`).
  - **S1-AC3:** a member token round-trips, and a tampered signature, a swapped member id, a malformed token or a token signed with another secret is rejected.
  - **S1-AC4:** an invite token verifies only for its own crawl, an invite token is never accepted as a member token, and a member token is never accepted as an invite.
  - **S1-AC5:** the api refuses to start with an empty `SECRET_KEY`, warns (without the value) on the dev default, and never writes the key to its logs.
  - **S1-AC6:** on the existing M1 volume, `docker compose up -d --build` (no `down -v`) creates the four tables; the api stays healthy across two restarts; `GET /api/healthz` keeps its M1 shape.
  - **S1-AC7:** all 10 M1 api tests and the new tests pass, with 0 skipped.
- **How it's verified:**
  - S1-AC1: `test_schema.py::test_apply_schema_is_idempotent`, `::test_apply_schema_on_m1_database_adds_tables`.
  - S1-AC2: `test_schema.py::test_deleting_places_with_candidates_does_not_fail` (may land in slice 3 instead; see 3.1).
  - S1-AC3: `test_tokens.py::test_member_token_round_trip`, `::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`, `::test_malformed_tokens_rejected`, `::test_other_secret_rejects`.
  - S1-AC4: `test_tokens.py::test_invite_token_verifies_only_for_its_crawl`, `::test_invite_token_is_not_a_member_token`, `::test_member_token_is_not_an_invite`.
  - S1-AC5: `docker compose logs api | grep -c <SECRET_KEY value>` returns 0. The empty-key refusal is checked by starting the api with `SECRET_KEY=` set empty and seeing it exit instead of turning healthy.
  - S1-AC6: `docker compose up -d --build`, then `docker compose exec db psql -U ${POSTGRES_USER:-coffee} -d ${POSTGRES_DB:-coffee} -c '\dt'` lists `crawls, crawl_members, crawl_candidates, votes`. `docker compose restart api` twice: the api is healthy, with no errors in `docker compose logs api`. `curl -s $B/api/healthz` returns `{"status":"ok","places":<n>}`.
  - S1-AC7: the api pytest command gives all passed, 0 skipped (10 M1 tests plus the new ones).

### Slice 2: Redis, the publisher, and create / join / get (api)
- **What it does:** adds the `redis` service and the `RedisPublisher` behind the `Publisher` interface. Adds `POST /api/crawls` (with the host auto-joined), `POST /api/crawls/{id}/join` and `GET /api/crawls/{id}`. Create and join publish `crawl_created` and `member_joined`.
- **Why:** a crawl and its members must exist before anyone can add candidates or vote, and the event pipeline must exist before realtime has anything to forward. It comes after slice 1 because it uses the tables and tokens, and before slice 3 so the publisher and router are in place for the write endpoints that matter most.
- **Files:** `docker-compose.yml` (redis service, api `REDIS_URL` and `depends_on`), `.env.example`, `services/api/pyproject.toml`, `services/api/uv.lock`, `services/api/app/events.py`, `services/api/app/crawls.py`, `services/api/app/crawl_queries.py`, `services/api/app/models.py`, `services/api/app/main.py`, `services/api/tests/conftest.py`, `services/api/tests/test_crawls.py`, `services/api/tests/test_events.py` (create and join part).
- **Acceptance criteria:**
  - **S2-AC1:** `redis` runs healthy with no published host port, and the api waits for it (`depends_on: redis: service_healthy`).
  - **S2-AC2:** `POST /api/crawls` returns 201 with `crawl`, `member_id`, `member_token`, `invite_token` and `invite_path`; the host is a member with `is_host=true`; invalid bodies return 422.
  - **S2-AC3:** join with a valid invite returns 201 with a `Member` and a `member_token`; a bad or altered invite, or another crawl's invite, returns 401; an unknown crawl returns 404; a duplicate name (case-insensitive) or a 21st member returns 409.
  - **S2-AC4:** `GET /api/crawls/{id}` returns the `CrawlDetail` snapshot in the documented order; an unknown or malformed id returns 404.
  - **S2-AC5:** create and join each publish exactly one event of the documented shape on `crawl:{id}`, through a real Redis.
  - **S2-AC6:** the api pytest command gives 0 failed, 0 skipped.
- **How it's verified:**
  - S2-AC1: `docker compose up -d --build`, then `docker compose ps` shows `redis` healthy with no published port.
  - S2-AC2: `test_crawls.py::test_create_crawl_returns_tokens_and_host_member`, `::test_create_crawl_validation_422`.
  - S2-AC3: `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`, `::test_join_unknown_crawl_404`, `::test_join_duplicate_name_409`, `::test_join_member_cap_409`. Curl: joining with the invite from the create call returns 201; joining with the invite altered returns 401; `GET` then lists 2 members.
  - S2-AC4: `test_crawls.py::test_get_crawl_snapshot`, `::test_get_unknown_or_malformed_crawl_404`.
  - S2-AC5: `test_crawls.py::test_create_publishes_crawl_created`, `::test_join_publishes_member_joined`, `test_events.py::test_writes_publish_to_real_redis` (create part). Command: run `(timeout 5 docker compose exec -T redis redis-cli PSUBSCRIBE 'crawl:*' > $T/ev.txt &)`, then `curl -s -XPOST $B/api/crawls -H 'content-type: application/json' -d '{"title":"Check","host_name":"Ana"}'`. It returns 201 with `member_token` and `invite_token`, and `$T/ev.txt` contains `"type":"crawl_created"`.
  - S2-AC6: the api pytest command.

### Slice 3: Candidates, votes and permissions (api)
- **What it does:** adds `POST /api/crawls/{id}/candidates` and `POST /api/crawls/{id}/votes`, the Bearer `current_member` dependency, the 401 and 403 rules, tallies, the `candidate_added` and `vote_cast` events, and publish-failure tolerance.
- **Why:** this is the core of the milestone's security and voting rules, and it carries M-AC3 and M-AC4. It needs members (slice 2) to exist. It finishes the api before realtime and web are built, so they code against a complete, tested backend.
- **Files:** `services/api/app/crawls.py`, `services/api/app/crawl_queries.py`, `services/api/app/models.py`, `services/api/app/events.py`, `services/api/tests/test_votes.py`, `services/api/tests/test_events.py`, `services/api/tests/test_schema.py` (the ingest-delete test, if not done in slice 1).
- **Acceptance criteria:**
  - **S3-AC1:** any member can add a café as a candidate (201, `candidate_added` published); adding it again returns 200 with the existing candidate and publishes nothing; a non-café place returns 422; a 51st candidate returns 409.
  - **S3-AC2:** a vote upserts (one per member per place; voting again replaces the value), returns 200 with `vote` and `tally`, and always publishes `vote_cast` with the tally; `value` other than -1 or 1 returns 422; voting on a place that isn't a candidate returns 422.
  - **S3-AC3:** a tampered member token (flipped signature character, swapped member id with the old signature, truncated) gets 401 on both `/candidates` and `/votes`.
  - **S3-AC4:** a missing token, or an invite token sent as a Bearer token, gets 401.
  - **S3-AC5:** a valid token can't vote as another member (403), and a token from another crawl gets 403.
  - **S3-AC6:** a write still returns its 2xx when publishing fails.
  - **S3-AC7:** `docker compose run --rm ingest --force` succeeds while candidates and votes exist, and `GET /api/crawls/{id}` still returns 200 afterwards.
  - **S3-AC8:** the api pytest command gives 0 failed, 0 skipped, including the real-Redis vote event.
- **How it's verified:**
  - S3-AC1: `test_votes.py::test_add_candidate_any_member_201`, `::test_add_candidate_publishes_candidate_added`, `::test_add_candidate_duplicate_200_no_event`, `::test_add_candidate_rejects_non_cafe_422`, `::test_candidate_cap_409`. Curl: add a candidate with the host token returns 201.
  - S3-AC2: `test_votes.py::test_vote_upsert_and_tally`, `::test_vote_publishes_vote_cast_with_tally`, `::test_vote_value_must_be_plus_or_minus_one`, `::test_vote_on_non_candidate_422`. Curl: vote +1 returns 200 with tally `up=1`.
  - S3-AC3: `test_votes.py::test_tampered_member_token_is_401`. Curl: repeat the vote with the last signature character of the token changed: **401**.
  - S3-AC4: `test_votes.py::test_missing_token_401`, `::test_invite_token_as_bearer_401`.
  - S3-AC5: `test_votes.py::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`. Curl: Ben's token with `member_id` = Ana's id: **403**.
  - S3-AC6: `test_votes.py::test_vote_succeeds_when_publish_fails`.
  - S3-AC7: `docker compose run --rm ingest --force` exits 0; afterwards `GET` returns 200. Plus `test_schema.py::test_deleting_places_with_candidates_does_not_fail`.
  - S3-AC8: the api pytest command, including `test_events.py::test_writes_publish_to_real_redis`.

### Slice 4: The realtime service and the nginx /ws proxy
- **What it does:** adds `services/realtime`: `GET /healthz`, WebSocket forwarding from `crawl:{id}`, the `subscribed` handshake, and the 1008 and 1011 closes. Adds the compose service and healthcheck, the nginx `/ws/` location with a runtime resolver, and `web` `depends_on: realtime`. Adds `live_check.py`.
- **Why:** this is the live channel the web page needs, and it carries M-AC5. It needs the api events from slices 2 and 3 to exist. It comes before the web work so latency and reconnects can be proven with a script (`live_check.py`) before any UI exists, and so the web slices code against a working `/ws/`.
- **Files:** `services/realtime/pyproject.toml`, `services/realtime/uv.lock`, `services/realtime/Dockerfile`, `services/realtime/app/__init__.py`, `services/realtime/app/main.py`, `services/realtime/tests/conftest.py`, `services/realtime/tests/test_ws.py`, `services/realtime/scripts/live_check.py`, `docker-compose.yml`, `services/web/nginx.conf`, `.env.example` (comment on `REDIS_URL` use).
- **Acceptance criteria:**
  - **S4-AC1:** `/healthz` returns 200 `{"status":"ok"}` with Redis up and 503 `{"status":"redis_unavailable"}` with Redis down.
  - **S4-AC2:** a client gets `subscribed` only after the subscription is confirmed; an event published to `crawl:{id}` then reaches it unchanged within 1 s; two clients on the same crawl both receive it; a client on another crawl doesn't.
  - **S4-AC3:** a malformed crawl id is closed with 1008; a client disconnect unsubscribes; losing Redis closes the socket with 1011.
  - **S4-AC4:** after `docker compose up -d --build`, every service is healthy, and neither `realtime` nor `redis` publishes a host port.
  - **S4-AC5:** through nginx on the running stack, a vote from one member reaches the other member's socket in under 1.0 s, both ways.
  - **S4-AC6:** after `docker compose restart realtime`, a client reconnects on its own and receives the next event within 30 s.
  - **S4-AC7:** after `realtime` is recreated (new container IP), nginx still reaches it.
  - **S4-AC8:** the realtime pytest gives 0 failed, 0 skipped.
- **How it's verified:**
  - S4-AC1: `test_ws.py::test_healthz_ok`, `::test_healthz_503_when_redis_down`.
  - S4-AC2: `test_ws.py::test_subscribed_message_on_connect`, `::test_published_event_reaches_connected_client`, `::test_two_clients_same_crawl_both_receive`, `::test_events_are_isolated_per_crawl`.
  - S4-AC3: `test_ws.py::test_malformed_crawl_id_closed_1008`, `::test_client_disconnect_unsubscribes`, `::test_redis_loss_closes_socket_1011`.
  - S4-AC4: `docker compose up -d --build`; `docker compose ps` shows all services healthy; `docker compose ps realtime` and `docker compose ps redis` show no host port.
  - S4-AC5: `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B` exits 0 and prints both latencies under 1.0 s.
  - S4-AC6: `uv run --python 3.13 python scripts/live_check.py --base $B --restart` exits 0.
  - S4-AC7: `docker compose up -d --force-recreate realtime`, then rerun the default `live_check.py`; it still exits 0.
  - S4-AC8: `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs`.

### Slice 5: Web test harness and pure logic
- **What it does:** adds vitest and the pure modules the crawl page is built from: router, invite, session, backoff, crawlState and liveSocket, each with tests. `main.tsx` now routes `/` to the M1 `App` and `/c/:id` to a placeholder `CrawlPage`.
- **Why:** CLAUDE.md requires vitest for web logic, and the reconnect and event-handling logic behind M-AC1 and M-AC2 is easiest to prove with fakes, away from React. Doing it before any UI means slices 6 and 7 only wire tested pieces together. It comes after slice 4 because the event shapes and `subscribed` handshake it models are then fixed.
- **Files:** `services/web/package.json`, `services/web/package-lock.json`, `services/web/vite.config.ts`, `services/web/src/router.ts`, `services/web/src/invite.ts`, `services/web/src/session.ts`, `services/web/src/backoff.ts`, `services/web/src/crawlState.ts`, `services/web/src/liveSocket.ts`, their `*.test.ts` files, `services/web/src/main.tsx`, `services/web/src/components/CrawlPage.tsx` (placeholder).
- **Acceptance criteria:**
  - **S5-AC1:** `npm ci`, `npm test` and `npm run build` all pass in `services/web`.
  - **S5-AC2:** `parseRoute` maps `/` to the map and `/c/<12-char id>` to the crawl page, falls back to the map for a bad id, and accepts a trailing slash.
  - **S5-AC3:** the invite URL is origin + `invite_path`; `#invite=` is parsed from the fragment (null without one); the session round-trips per crawl, `clearMember` keeps `inviteToken`, and corrupt JSON returns null.
  - **S5-AC4:** `nextDelay` starts at 500 ms, doubles, caps at 10 s, and keeps jitter within ±20%.
  - **S5-AC5:** `applyEvent` adds members and candidates once each, updates tallies and votes on `vote_cast` (replacing a member's earlier vote), and ignores other crawl ids and unknown types.
  - **S5-AC6:** the live socket goes `connecting` → `live` on `subscribed`, delivers parsed events, resyncs on every `subscribed`, reconnects after an unexpected close using `nextDelay`, resets attempts after `subscribed`, doesn't reconnect after `close()`, and uses `wss` on https.
  - **S5-AC7:** a deep link `/c/<id>` is served (200) through nginx, and the map at `/` still loads.
- **How it's verified:**
  - S5-AC1: `cd services/web && npm ci && npm test && npm run build`.
  - S5-AC2: `router.test.ts`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok".
  - S5-AC3: `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"; `session.test.ts`: "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null".
  - S5-AC4: `backoff.test.ts`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%".
  - S5-AC5: `crawlState.test.ts`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types".
  - S5-AC6: `liveSocket.test.ts`: "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https".
  - S5-AC7: `docker compose up -d --build web`, then `curl -s -o /dev/null -w '%{http_code}' $B/c/abcdefghijkl` returns 200. The map at `/` loading is a **manual** browser check.

### Slice 6: Start a crawl, the join flow, the invite link and the member list (web)
- **What it does:** adds the crawl functions to `api.ts`, the "Start a crawl" form on the map sidebar, and the crawl page with header, invite link and Copy button, join form (including the no-invite state) and member list. Data comes from `GET`, with no live updates yet.
- **Why:** a guest can't vote until they can get into a crawl, so the create, share and join flow comes first in the UI. It uses the router and session from slice 5 and the api from slice 2. Leaving live updates out keeps the slice small and lets slice 7 focus on voting and reconnects.
- **Files:** `services/web/src/api.ts`, `services/web/src/api.test.ts`, `services/web/src/App.tsx`, `services/web/src/components/StartCrawl.tsx`, `services/web/src/components/CrawlPage.tsx`, `services/web/src/components/JoinForm.tsx`, `services/web/src/styles.css`.
- **Acceptance criteria:**
  - **S6-AC1:** the crawl api client posts JSON, sends the Bearer token and `member_id` on votes, and throws `ApiError` with the status on a non-2xx; `npm test` and `npm run build` pass.
  - **S6-AC2:** after a crawl is created, `/c/<id>` is served as `index.html` (200) through nginx.
  - **S6-AC3:** a host can start a crawl from the map, a guest can open the invite link in another browser profile and join, and both members show after a refresh. Opening `/c/<id>` without an invite shows "Ask the host for an invite link" and no join form. (**manual**)
- **How it's verified:**
  - S6-AC1: `api.test.ts`: "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status"; `cd services/web && npm test && npm run build`.
  - S6-AC2: `docker compose up -d --build web`; create a crawl with curl; `curl -s $B/c/<id>` returns index.html (200).
  - S6-AC3: **manual** in a browser: start a crawl from the map, open the invite link in a private window, join, and see 2 members after a refresh. The verifier marks it UNVERIFIED if no browser is available.

### Slice 7: Candidates, voting and the live tally with reconnect (web)
- **What it does:** adds the café picker (`/api/cafes?q=`) with Add, and the candidate list with up and down buttons, counts and the rule-based note. Wires in `liveSocket` with the status pill and a resync on `subscribed`, applies events through `applyEvent`, and clears the member session on a 401.
- **Why:** this is the user-facing finish for M-AC1 and M-AC2: votes changing live in two windows, and a page that recovers on its own after a realtime restart. It comes last because it joins every earlier piece: the vote api (slice 3), the live channel (slice 4), the tested socket and reducer (slice 5) and the joined member (slice 6).
- **Files:** `services/web/src/components/CrawlPage.tsx`, `services/web/src/components/CandidateList.tsx`, `services/web/src/components/CafePicker.tsx`, `services/web/src/api.ts`, `services/web/src/crawlState.ts` (if needed), `services/web/src/styles.css`, plus tests for any new pure logic.
- **Acceptance criteria:**
  - **S7-AC1:** `npm test` and `npm run build` pass, including tests for any new pure logic.
  - **S7-AC2:** on the full stack, every service is healthy, and `live_check.py` passes in both default and `--restart` modes through nginx.
  - **S7-AC3:** two browser windows on the same crawl, as two members, see each other's votes in under 1 s without a reload. (**manual**)
  - **S7-AC4:** with the crawl page open, `docker compose restart realtime` makes the pill go "Reconnecting…" then "Live" with no reload, and a vote from another window shows up afterwards. (**manual**)
  - **S7-AC5:** candidates show up and down buttons with the member's current vote highlighted, up/down/score counts, and the rule-based-guess note when `attr_source === 'rules'`; members can search cafés and add them; a 401 clears the member session and shows the join form again. (**manual**)
- **How it's verified:**
  - S7-AC1: `cd services/web && npm test && npm run build`.
  - S7-AC2: `docker compose up -d --build`; `docker compose ps` shows every service healthy; `live_check.py --base $B` and `live_check.py --base $B --restart` both exit 0.
  - S7-AC3, S7-AC4, S7-AC5: **manual** browser checks, handed to the user as UNVERIFIED if no browser is available.

## 5. Acceptance criteria

### 5.1 Milestone criteria (copied word for word from CLAUDE.md)

| ID | Criterion | What it means in practice | Proven by | Slice |
|---|---|---|---|---|
| M-AC1 | Two browser windows on the same crawl see each other's votes within 1 second. | A vote cast in one member's page shows in another member's page in under 1 s, with no reload, through the real nginx → api → Redis → realtime path. | `services/realtime/scripts/live_check.py` (exit 0, both latencies < 1.0 s, through nginx on the running stack); `services/realtime/tests/test_ws.py::test_two_clients_same_crawl_both_receive`; `services/web/src/crawlState.test.ts` "applyEvent vote_cast updates tally and votes"; `services/web/src/liveSocket.test.ts` "delivers parsed events to onEvent". The browser check itself is **manual** (S7-AC3). | S4 (scripted), S5 (client logic), S7 (in the browser) |
| M-AC2 | Restarting the `realtime` container makes the page reconnect on its own. | After `docker compose restart realtime`, the open page shows "Reconnecting…", then "Live", without a reload, resyncs, and keeps receiving votes. | `live_check.py --restart` (exit 0); `liveSocket.test.ts` "reconnects after an unexpected close using nextDelay", "resyncs on every subscribed", "resets attempts after subscribed", "does not reconnect after close()"; `backoff.test.ts`; `test_ws.py::test_redis_loss_closes_socket_1011`. The browser check itself is **manual** (S7-AC4). | S4 (scripted), S5 (client logic), S7 (in the browser) |
| M-AC3 | A tampered member token gets a 401 response. | Any change to a member token (signature, member id, truncation) is rejected with 401 on every endpoint that takes one. | `services/api/tests/test_votes.py::test_tampered_member_token_is_401` (flipped signature char, swapped member id with the old signature, truncated token, each on both `/candidates` and `/votes`); `services/api/tests/test_tokens.py::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`; the curl check in slice 3. | S1 (token checks), S3 (endpoint 401) |
| M-AC4 | API tests cover join, vote and permissions, including that a token can't vote as another member. | pytest against a real PostGIS covers joining with good and bad invites, voting, and the 401/403 rules, including a valid token sending another member's `member_id`. | `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`; `test_votes.py::test_vote_upsert_and_tally`, `::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`, `::test_missing_token_401`, `::test_invite_token_as_bearer_401`. Run with `pytest -rs`, 0 skipped. | S2 (join), S3 (vote and permissions) |
| M-AC5 | A realtime test shows that a published event reaches a connected client. | An automated test connects a WebSocket, publishes to Redis from outside the service, and sees the exact message arrive. | `services/realtime/tests/test_ws.py::test_published_event_reaches_connected_client` (real Redis through `TEST_REDIS_URL`; publishes with a separate Redis client after `subscribed` and asserts the exact JSON arrives within 1 s). Run with `pytest -rs`, 0 skipped. | S4 |

### 5.2 Slice criteria

| ID | Criterion | What it means in practice | Proven by |
|---|---|---|---|
| S1-AC1 | `apply_schema` creates the four tables with the R7 columns, and succeeds on a fresh DB, an M1 DB, and twice. | Upgrading never needs `down -v`, and restarts are safe. | `test_schema.py::test_apply_schema_is_idempotent`, `::test_apply_schema_on_m1_database_adds_tables` |
| S1-AC2 | Deleting all `places` rows succeeds while candidates and votes exist. | An ingest reload can't be blocked by crawl data. | `test_schema.py::test_deleting_places_with_candidates_does_not_fail` |
| S1-AC3 | Member tokens round-trip; tampered, swapped, malformed or other-secret tokens are rejected. | Only the api can mint a valid member token. | `test_tokens.py::test_member_token_round_trip`, `::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`, `::test_malformed_tokens_rejected`, `::test_other_secret_rejects` |
| S1-AC4 | Invite tokens verify only for their crawl; invite and member tokens can't stand in for each other. | A share link can't be used as a login, and a login can't be used to join another crawl. | `test_tokens.py::test_invite_token_verifies_only_for_its_crawl`, `::test_invite_token_is_not_a_member_token`, `::test_member_token_is_not_an_invite` |
| S1-AC5 | The api refuses an empty `SECRET_KEY`, warns on the dev default, and never logs the key. | A misconfigured deploy fails loudly, and the secret never reaches logs. | `docker compose logs api \| grep -c <SECRET_KEY value>` returns 0; starting the api with an empty `SECRET_KEY` exits instead of turning healthy |
| S1-AC6 | On the existing M1 volume, `up -d --build` creates the tables; the api survives two restarts; `/api/healthz` keeps its shape. | A developer's current stack upgrades in place, and M1 keeps working. | `psql ... -c '\dt'` lists the four tables; `docker compose restart api` twice with no log errors; `curl -s $B/api/healthz` |
| S1-AC7 | All 10 M1 api tests and the new tests pass, 0 skipped. | Nothing in M1 broke, and the new tests really ran. | `cd services/api && uv run --python 3.13 pytest -rs` |
| S2-AC1 | `redis` is healthy with no host port; the api waits for it. | Redis is internal only and up before the api publishes. | `docker compose ps` |
| S2-AC2 | Create returns 201 with crawl, member id, both tokens and `invite_path`; the host is an `is_host` member; bad bodies get 422. | The host can start and immediately act in a crawl. | `test_crawls.py::test_create_crawl_returns_tokens_and_host_member`, `::test_create_crawl_validation_422` |
| S2-AC3 | Join: 201 with a valid invite; 401 for a bad or other crawl's invite; 404 unknown crawl; 409 duplicate name or 21st member. | Only people with the link can join, with unique names, up to the cap. | `test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`, `::test_join_unknown_crawl_404`, `::test_join_duplicate_name_409`, `::test_join_member_cap_409`; curl join (201) and altered invite (401), then `GET` lists 2 members |
| S2-AC4 | `GET` returns the `CrawlDetail` snapshot in order; unknown or malformed id gets 404. | The page has one call to load everything, in a stable order. | `test_crawls.py::test_get_crawl_snapshot`, `::test_get_unknown_or_malformed_crawl_404` |
| S2-AC5 | Create and join each publish exactly one documented event, through real Redis. | Realtime gets something to forward, in the fixed format. | `test_crawls.py::test_create_publishes_crawl_created`, `::test_join_publishes_member_joined`; `test_events.py::test_writes_publish_to_real_redis`; `redis-cli PSUBSCRIBE` plus curl check finds `"type":"crawl_created"` |
| S2-AC6 | The api pytest gives 0 failed, 0 skipped. | All tests ran against real services. | `cd services/api && uv run --python 3.13 pytest -rs` |
| S3-AC1 | Any member adds a candidate (201 + event); a duplicate gets 200 and no event; non-café 422; 51st 409. | Members build the shortlist safely and idempotently. | `test_votes.py::test_add_candidate_any_member_201`, `::test_add_candidate_publishes_candidate_added`, `::test_add_candidate_duplicate_200_no_event`, `::test_add_candidate_rejects_non_cafe_422`, `::test_candidate_cap_409`; curl add (201) |
| S3-AC2 | Votes upsert, return vote and tally, always publish `vote_cast`; bad value or non-candidate gets 422. | One vote per member per café, and every vote reaches other pages with the new tally. | `test_votes.py::test_vote_upsert_and_tally`, `::test_vote_publishes_vote_cast_with_tally`, `::test_vote_value_must_be_plus_or_minus_one`, `::test_vote_on_non_candidate_422`; curl vote +1 (200, `up=1`) |
| S3-AC3 | A tampered member token gets 401 on `/candidates` and `/votes`. | Delivers M-AC3 at the endpoint level. | `test_votes.py::test_tampered_member_token_is_401`; curl with the last signature char changed (401) |
| S3-AC4 | A missing token, or an invite token as Bearer, gets 401. | Writes always need a real member token. | `test_votes.py::test_missing_token_401`, `::test_invite_token_as_bearer_401` |
| S3-AC5 | A token can't vote as another member (403), and another crawl's token gets 403. | Delivers the M-AC4 permission rule. | `test_votes.py::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`; curl with Ben's token and Ana's id (403) |
| S3-AC6 | Writes still return 2xx when publishing fails. | Redis being down never loses a vote. | `test_votes.py::test_vote_succeeds_when_publish_fails` |
| S3-AC7 | `ingest --force` succeeds with candidates and votes present; `GET` still returns 200. | Reloading café data doesn't break live crawls. | `docker compose run --rm ingest --force` exits 0, then `GET` 200; `test_schema.py::test_deleting_places_with_candidates_does_not_fail` |
| S3-AC8 | The api pytest gives 0 failed, 0 skipped, including the real-Redis vote event. | The full api is proven against real Postgres and Redis. | `cd services/api && uv run --python 3.13 pytest -rs`, including `test_events.py::test_writes_publish_to_real_redis` |
| S4-AC1 | `/healthz` is 200 with Redis up, 503 with it down. | Compose only reports realtime healthy when it can deliver events. | `test_ws.py::test_healthz_ok`, `::test_healthz_503_when_redis_down` |
| S4-AC2 | `subscribed` comes after the subscription; published events reach the client unchanged within 1 s; two clients both get it; other crawls don't. | Delivers M-AC5; no events are missed between connect and subscribe. | `test_ws.py::test_subscribed_message_on_connect`, `::test_published_event_reaches_connected_client`, `::test_two_clients_same_crawl_both_receive`, `::test_events_are_isolated_per_crawl` |
| S4-AC3 | Malformed id closes 1008; disconnect unsubscribes; Redis loss closes 1011. | Bad input is refused, nothing leaks, and clients know to reconnect. | `test_ws.py::test_malformed_crawl_id_closed_1008`, `::test_client_disconnect_unsubscribes`, `::test_redis_loss_closes_socket_1011` |
| S4-AC4 | All services healthy; `realtime` and `redis` publish no host port. | The new services are internal and reachable only through nginx. | `docker compose up -d --build`; `docker compose ps` |
| S4-AC5 | A vote reaches the other member's socket in under 1.0 s, both ways, through nginx. | The scripted form of M-AC1. | `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B` exits 0 |
| S4-AC6 | After `docker compose restart realtime`, a client reconnects and gets the next event within 30 s. | The scripted form of M-AC2. | `uv run --python 3.13 python scripts/live_check.py --base $B --restart` exits 0 |
| S4-AC7 | After `realtime` is recreated, nginx still reaches it. | The runtime resolver picks up a new container IP. | `docker compose up -d --force-recreate realtime`, then the default `live_check.py` exits 0 |
| S4-AC8 | The realtime pytest gives 0 failed, 0 skipped. | The realtime tests really ran against Redis. | `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs` |
| S5-AC1 | `npm ci`, `npm test` and `npm run build` pass. | Vitest is wired in and nothing broke the build. | `cd services/web && npm ci && npm test && npm run build` |
| S5-AC2 | `parseRoute` handles `/`, `/c/<id>`, bad ids and trailing slashes. | Deep links open the right page; junk falls back to the map. | `router.test.ts` (4 cases) |
| S5-AC3 | Invite URL and fragment parsing work; the session round-trips, `clearMember` keeps the invite, corrupt JSON returns null. | A guest's link and identity survive reloads, and a bad entry can't crash the page. | `invite.test.ts` (3 cases), `session.test.ts` (3 cases) |
| S5-AC4 | `nextDelay`: 500 ms first, doubling, 10 s cap, ±20% jitter. | Reconnects are quick at first and never hammer the server. | `backoff.test.ts` (4 cases) |
| S5-AC5 | `applyEvent` is idempotent for members and candidates, updates and replaces votes, ignores other crawls and unknown types. | Live events keep the page correct even if they repeat or arrive from later milestones. | `crawlState.test.ts` (5 cases) |
| S5-AC6 | The live socket's statuses, event delivery, resync, backoff reconnect, attempt reset, `close()` and `wss` all behave as in R22. | The client half of M-AC1 and M-AC2, proven without a browser. | `liveSocket.test.ts` (7 cases) |
| S5-AC7 | `/c/<id>` is served (200) through nginx, and the map at `/` still loads. | The new route doesn't break M1. | `curl -s -o /dev/null -w '%{http_code}' $B/c/abcdefghijkl` returns 200; map at `/` is **manual** |
| S6-AC1 | The crawl api client posts JSON, sends Bearer and `member_id` on votes, throws `ApiError` with status; tests and build pass. | The UI talks to the api correctly and can react to 401. | `api.test.ts` (3 cases); `npm test && npm run build` |
| S6-AC2 | `/c/<id>` for a created crawl returns index.html (200). | Shared links open the app. | curl create, then `curl -s $B/c/<id>` |
| S6-AC3 | Host starts a crawl from the map; a guest joins from the invite link; both members show after refresh; no invite shows "Ask the host for an invite link". | The share-and-join flow works for real people. | **manual** browser check |
| S7-AC1 | `npm test` and `npm run build` pass, with tests for any new pure logic. | The finished UI still builds and its logic is tested. | `cd services/web && npm test && npm run build` |
| S7-AC2 | All services healthy; `live_check.py` passes in default and `--restart` modes. | The whole stack still meets M-AC1 and M-AC2 by script after the UI lands. | `docker compose up -d --build`; `docker compose ps`; both `live_check.py` runs exit 0 |
| S7-AC3 | Two browser windows see each other's votes in under 1 s without a reload. | M-AC1 in a real browser. | **manual** |
| S7-AC4 | Restarting `realtime` shows "Reconnecting…" then "Live", and later votes still arrive. | M-AC2 in a real browser. | **manual** |
| S7-AC5 | Candidates show buttons, highlights, counts and the rule-based note; members can search and add cafés; a 401 clears the session and shows the join form. | The voting UI meets R25 and R26. | **manual** |

Every milestone criterion is delivered by at least one slice (see the Slice column in 5.1).

## 6. Open questions

Each question has a recommended default, which is used unless the owner says otherwise on the spec PR.

| ID | Question | Recommended default | Alternative | What it affects (slice, dependency or interface) | Needs the owner's decision? |
|---|---|---|---|---|---|
| OQ-1 | How do existing M1 volumes get the new tables? | The api applies `services/api/app/schema.sql` at startup (idempotent, under an advisory lock). No `db/init/002` file, so the DDL lives in one place. | `db/init/002_crawls.sql` plus the same SQL at startup, which duplicates it. | S1; `schema.sql`, `migrate.py` | no |
| OQ-2 | Which Redis client library? | `redis` (redis-py, which includes `redis.asyncio`) in api and realtime, treated as part of the fixed "Redis 7" stack. It is technically a new Python dependency, so it needs the owner's OK. | None proposed. | S2, S4; new dependency in api and realtime | yes |
| OQ-3 | How do realtime and API tests reach Redis? | A real `redis:7-alpine` container through `TEST_REDIS_URL`, like `TEST_DATABASE_URL`. API tests mostly use an in-process `RecordingPublisher`, plus one real-Redis test. | fakeredis, which is a dependency outside the stack. | S2, S3, S4; test setup | no |
| OQ-4 | Add `websockets` as a realtime dev dependency (for tests and `live_check.py`)? | Yes. It is already installed through `uvicorn[standard]`; this only declares it. | Use only what `uvicorn[standard]` pulls in, undeclared. | S4; realtime dev dependency | yes |
| OQ-5 | Add Vitest? | Add `vitest` as a web dev dependency, node environment only. No jsdom or Testing Library; components are covered by `npm run build` and the manual checks. | Also add jsdom and Testing Library for component tests. | S5; web dev dependency | yes |
| OQ-6 | How does client-side routing work? | A hand-rolled router of about 40 lines (`parseRoute`, `pushState`, `popstate`). | react-router, which is a new dependency. | S5; `router.ts`, `main.tsx` | yes |
| OQ-7 | Who can read a crawl? | `GET /api/crawls/{id}` and the WebSocket are open to anyone with the unguessable 12-character crawl id; writes need a member token. | Require a member or invite token on GET and on the WebSocket (as `?token=`), which adds `SECRET_KEY` to realtime. | S2, S4; `GET` endpoint, WS interface, realtime env | yes |
| OQ-8 | How are invite tokens designed? | A deterministic HMAC of the crawl id, with no storage, no expiry and no revocation, carried in the URL fragment `#invite=`. | None proposed. | S1, S2, S6; token interface | no |
| OQ-9 | Do tokens expire? | Not in M2. A member token is valid until `SECRET_KEY` changes. | None proposed. | S1; token interface | no |
| OQ-10 | Is the host a member? | Yes: auto-joined on create with `is_host=true`, with a member token in the 201 response. | None proposed. | S2; `POST /api/crawls` response | no |
| OQ-11 | Who may add candidates? | Any member. Candidates can't be removed in M2. | None proposed. | S3; `POST /candidates` | no |
| OQ-12 | Can a vote be cleared? | No. Values are strictly -1 or 1; voting again replaces the value. Tapping your current choice does nothing. No DELETE endpoint (it would be a 6th endpoint). | None proposed. | S3, S7; votes endpoint, UI | no |
| OQ-13 | What happens with duplicate member names? | 409, case-insensitive, per crawl. Someone who loses localStorage rejoins under a new name. | None proposed. | S1 (unique index), S2 (join) | no |
| OQ-14 | What type is the `when` column? | `timestamptz NULL`, so M4 can check opening hours. | Free text ("Saturday afternoon"). | S1 schema; S2 create validation; S6 form | no |
| OQ-15 | What interest values are allowed? | The api checks only the slug format (`^[a-z_]{1,32}$`, max 10 items); the web offers only the known chips from `/api/filters`. | The api checks against the `places` interests. | S2 validation; S6 form | no |
| OQ-16 | What are the caps? | 20 members and 50 candidates per crawl; going over returns 409. The 50 matches M3's "rerank the top 50 candidates". | None proposed. | S2 (join), S3 (candidates) | no |
| OQ-17 | How do members add candidates? | A café search box on the crawl page (`GET /api/cafes?q=`). An "Add to crawl" button on the M1 map card is deferred. | Add the button on the M1 card too. | S7; `CafePicker.tsx` | no |
| OQ-18 | Which Redis image tag? | `redis:7-alpine`, matching the alpine PostGIS precedent; it is still Redis 7. | The literal `redis:7`. | S2, S4; compose, test setup | yes |
| OQ-19 | Does Redis persist data? | No volume in M2 (pub/sub only). M3 decides, because the Cohere budget counter needs to survive restarts. | Add a volume now. | S2; compose | no |
| OQ-20 | What if publishing fails? | Log a warning and still return the 2xx; clients resync on their next `subscribed`. | None proposed. | S2, S3; `events.py` | no |
| OQ-21 | How does realtime fan out? | One Redis pub/sub connection per WebSocket. The simplest design, and fine at demo scale. | One shared subscriber with in-process fan-out. | S4; `realtime/app/main.py` | no |
| OQ-22 | How is a production `SECRET_KEY` enforced? | The api fails only when `SECRET_KEY` is empty, and warns on the dev default. M5's deploy-worker must check it's overridden. No `APP_ENV` variable in M2. | None proposed. | S1; api startup, M5 deploy | no |
| OQ-23 | How are events versioned? | Every event carries `"v": 1`. Realtime forwards payloads unchanged and never parses them, except for its own `subscribed` message. | None proposed. | S2, S3, S4; event interface | no |
| OQ-24 | Can the spec add columns beyond the ones CLAUDE.md lists? | Add `crawl_members.id`, `is_host` and `joined_at`; `crawl_candidates.added_by` and `added_at`; and `votes.updated_at`. `votes.member_id` needs a member id to reference, and the others support the UI and ordering. No listed column is renamed or dropped. | Only the listed columns. | S1; schema | yes |

## Build tracker

Each slice PR updates its own row. Rows are set to `merged` in the next PR. A slice starts only after the previous row is `merged`.

| # | Slice | Status | PR |
|---|---|---|---|
| 1 | Schema, migration and tokens (api) | not started | |
| 2 | Redis, the publisher, and create / join / get (api) | not started | |
| 3 | Candidates, votes and permissions (api) | not started | |
| 4 | The realtime service and the nginx /ws proxy | not started | |
| 5 | Web test harness and pure logic | not started | |
| 6 | Start a crawl, the join flow, the invite link and the member list (web) | not started | |
| 7 | Candidates, voting and the live tally with reconnect (web) | not started | |
