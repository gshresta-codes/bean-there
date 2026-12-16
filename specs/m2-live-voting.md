# M2: Crawls, invites and live voting

- **Milestone:** M2, crawls, invites and live voting
- **Status:** building, once this spec PR is merged
- **Spec PR:** opened from branch `m2-spec`
- **Slices:** 7. See the Build tracker at the end.

Source of truth: `CLAUDE.md`, section `### M2: Crawls, invites and live voting`. Sections 0.1 to 0.4 copy it word for word. Everything after that adds detail and must never contradict it.

---

## 0. Milestone text (copied verbatim from CLAUDE.md)

### 0.1 Goal
**Goal:** one person makes a crawl and shares a link. Friends join as guests, add their hobbies, and vote on cafés. Everyone sees the votes change live.

### 0.2 Scope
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

### 0.3 Acceptance criteria
- [ ] Two browser windows on the same crawl see each other's votes within 1 second.
- [ ] Restarting the `realtime` container makes the page reconnect on its own.
- [ ] A tampered member token gets a 401 response.
- [ ] API tests cover join, vote and permissions, including that a token can't vote as another member.
- [ ] A realtime test shows that a published event reaches a connected client.

### 0.4 Out of scope
**Out of scope:** any Cohere call, ranking, the planner, user accounts and logins.

---

## 1. Goal

A host creates a crawl from the map page and gets a share link. Guests open the link, join with a name, hobbies and a short vibe, add cafés as candidates, and vote each one up or down. Every member's page shows the tally changing live through a new `realtime` WebSocket service, fed by Redis pub/sub. This is for small groups of friends planning a Toronto café outing, and it needs no accounts.

## 2. Scope

### In scope
- Everything in 0.2.
- An idempotent schema migration, so existing M1 database volumes get the new tables without `docker compose down -v`.
- Stateless HMAC member tokens and invite tokens, both signed with `SECRET_KEY`.
- A versioned Redis event format. It becomes a fixed interface for M3 and M4.
- An nginx `/ws/` proxy to `realtime`, with Upgrade headers and a runtime DNS resolver so restarts are picked up.
- Vitest in `services/web`, unit tests for all new web logic, and a hand-rolled client-side router.
- A scripted end-to-end live check (`services/realtime/scripts/live_check.py`), so a verifier can check latency and reconnects without a browser.

### Out of scope (verbatim, plus what follows from it)
- Any Cohere call, ranking, the planner, user accounts and logins.
- These follow from that list, or are deferred: the "Best for our group" sort and vibe votes (M3), plan broadcast events (M4), removing candidates, clearing a vote, deleting or editing a crawl, token expiry or revocation, rate limiting, a map on the crawl page, and an "Add to crawl" button on the M1 café card (see OQ-17).

### M1 interfaces that must not change
`GET /api/cafes`, `/api/cafes/{id}`, `/api/cafes/{id}/nearby`, `/api/filters` and `/api/healthz` keep their exact request and response shapes. `GET /api/healthz` still returns exactly `{"status": "ok", "places": N}`, because the M1 test `test_healthz` asserts that. The `places` and `ingest_runs` tables do not change. The env vars `POSTGRES_*`, `WEB_PORT` and `API_PORT` keep their meaning.

---

## 3. Requirements

### Infrastructure
- **R1.** `docker-compose.yml` gains a `redis` service (`redis:7-alpine`, see OQ-18) with the healthcheck `redis-cli ping` and `restart: unless-stopped`. It publishes no host port.
- **R2.** A new `services/realtime` service, built from `./services/realtime`, runs a FastAPI app on container port 8000. It publishes no host port, has a Docker `HEALTHCHECK` on `GET /healthz`, has `depends_on: redis: service_healthy`, and uses `restart: unless-stopped`.
- **R3.** `api` gains `depends_on: redis: service_healthy`, in addition to the existing `ingest: service_completed_successfully`. `web` gains `depends_on: realtime: service_healthy`, in addition to `api: service_healthy`.
- **R4.** nginx proxies `location /ws/` to `realtime:8000` with `proxy_http_version 1.1`, `Upgrade $http_upgrade`, `Connection "upgrade"` and `proxy_read_timeout 3600s`. It resolves the upstream at request time (`resolver 127.0.0.11 valid=10s ipv6=off;` plus a variable in `proxy_pass`), so a restarted or recreated `realtime` container is found again.
- **R5.** New env vars: `SECRET_KEY` (api) and `REDIS_URL` (api, realtime). Both are in `.env.example` and compose with safe dev defaults. The api refuses to start if `SECRET_KEY` is empty. It logs a warning, without the value, when `SECRET_KEY` equals the dev default. No host port is hardcoded; `API_PORT` and `WEB_PORT` behave as before.

### Schema
- **R6.** The api applies `services/api/app/schema.sql` at startup, inside one transaction guarded by `pg_advisory_xact_lock`. Every statement is idempotent (`CREATE ... IF NOT EXISTS`). Running it on a fresh database, on an M1 database, or twice in a row all succeed.
- **R7.** Every column named in 0.2 is kept with its name. The only extra columns are the ones marked **added** below (see OQ-24):
  - `crawls`: `id text PK` (12-char URL-safe random, `CHECK (id ~ '^[A-Za-z0-9_-]{12}$')`), `title text NOT NULL` (1 to 80 chars), `"when" timestamptz NULL` (quoted identifier, because `when` is a reserved word), `host_name text NOT NULL`, `created_at timestamptz NOT NULL DEFAULT now()`.
  - `crawl_members`: **added** `id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY`, `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE`, `name text NOT NULL`, `interests text[] NOT NULL DEFAULT '{}'`, `vibe_text text NOT NULL DEFAULT ''`, **added** `is_host boolean NOT NULL DEFAULT false`, **added** `joined_at timestamptz NOT NULL DEFAULT now()`. There is a `UNIQUE (crawl_id, id)` constraint and a unique index on `(crawl_id, lower(name))`.
  - `crawl_candidates`: `crawl_id text NOT NULL REFERENCES crawls ON DELETE CASCADE`, `place_id text NOT NULL`, **added** `added_by bigint NULL REFERENCES crawl_members(id) ON DELETE SET NULL`, **added** `added_at timestamptz NOT NULL DEFAULT now()`, with `PRIMARY KEY (crawl_id, place_id)`. There is **no foreign key to `places`**, because ingest runs `DELETE FROM places` on reload and a foreign key would make it fail.
  - `votes`: `crawl_id text NOT NULL`, `member_id bigint NOT NULL`, `place_id text NOT NULL`, `value smallint NOT NULL CHECK (value IN (-1, 1))`, **added** `updated_at timestamptz NOT NULL DEFAULT now()`, with `PRIMARY KEY (crawl_id, member_id, place_id)`, `FOREIGN KEY (crawl_id, member_id) REFERENCES crawl_members (crawl_id, id) ON DELETE CASCADE` and `FOREIGN KEY (crawl_id, place_id) REFERENCES crawl_candidates (crawl_id, place_id) ON DELETE CASCADE`.
- **R8.** `docker compose run --rm ingest --force` still succeeds when crawls with candidates and votes exist.

### Tokens
- **R9.** The **member token** is `b64u(payload) + "." + b64u(sig)`, where:
  - `payload = f"{crawl_id}.{member_id}"` (UTF-8);
  - `sig = HMAC-SHA256(key=SECRET_KEY, msg=b"member:" + payload)`;
  - `b64u` is URL-safe base64 with no `=` padding.

  Verification uses `hmac.compare_digest`. It rejects anything that isn't exactly 2 dot-separated parts, has bad base64, a bad signature, a crawl id that doesn't match the id regex, or a member id that isn't a positive integer.
- **R10.** The **invite token** is `b64u(HMAC-SHA256(key=SECRET_KEY, msg=b"invite:" + crawl_id))`, which is 43 characters. It is deterministic and stateless; no column stores it. The `member:` and `invite:` prefixes keep the two kinds apart, so neither can be used as the other.
- **R11.** Member tokens are sent as `Authorization: Bearer <member_token>`. Invite tokens are sent in the join request body. The web share link carries the invite in the URL fragment: `/c/{crawl_id}#invite={invite_token}`. Browsers don't send the fragment to the server, so it stays out of access logs.

### Endpoints
Every error uses FastAPI's default body, `{"detail": ...}`. A path `{id}` that doesn't match `^[A-Za-z0-9_-]{12}$` returns 404. For write endpoints, checks run in this order: **401** (token missing, malformed, tampered, or its member row doesn't exist) → **403** (the token is valid but its crawl isn't this crawl, or the body's `member_id` isn't the token's member) → **404** (crawl not found) → **409** (cap or conflict) → **422** (validation). Pydantic body validation can return 422 at any point; tests that target auth send valid bodies.

Shared JSON shapes:
- `Member`: `{"id": 12, "name": "Ben", "interests": ["books"], "vibe_text": "quiet corner", "is_host": false, "joined_at": "2026-12-14T18:00:00Z"}`
- `Candidate`: `{"place_id": "...", "name": "...", "address": "...|null", "locality": "...|null", "style": "independent", "price_tier": 2, "vibes": ["cozy"], "attr_source": "rules", "lon": -79.39, "lat": 43.64, "added_by": 12, "added_at": "...", "up": 1, "down": 0, "score": 1}`
- `Tally`: `{"place_id": "...", "up": 1, "down": 0, "score": 1}`, where `score = up - down`.
- `Vote`: `{"member_id": 12, "place_id": "...", "value": 1}`
- `CrawlDetail`: `{"id", "title", "when": "ISO-8601|null", "host_name", "created_at", "members": [Member], "candidates": [Candidate], "votes": [Vote]}`. Members are ordered by `joined_at, id`. Candidates are ordered by `added_at, place_id` (a stable order, so rows don't jump while people vote). A candidate whose place no longer exists in `places` is left out, along with its votes.

Validation shared by create and join:
- `name` and `host_name`: stripped, 1 to 40 chars.
- `title`: stripped, 1 to 80 chars.
- `vibe_text`: up to 280 chars, default `""`.
- `interests`: up to 10 items, each matching `^[a-z_]{1,32}$`, de-duplicated, default `[]` (see OQ-15).
- `when`: an ISO-8601 datetime with an offset, or null.

- **R12. `POST /api/crawls`**. No auth.
  - Request: `{"title": str, "when": str|null, "host_name": str, "interests": [str], "vibe_text": str}`.
  - **201** response: `{"crawl": CrawlDetail, "member_id": int, "member_token": str, "invite_token": str, "invite_path": "/c/{id}#invite={invite_token}"}`.
  - The host is auto-joined as a member with `is_host=true`, using `host_name`, `interests` and `vibe_text`.
  - Publishes `crawl_created`.
  - 422 on validation errors.
- **R13. `POST /api/crawls/{id}/join`**. No Bearer token.
  - Request: `{"invite_token": str, "name": str, "interests": [str], "vibe_text": str}`.
  - **201** response: `{"member": Member, "member_token": str}`.
  - Publishes `member_joined`.
  - Errors: **401** if the invite token is invalid or belongs to another crawl; **404** if the crawl is unknown (checked after the invite, which can only be valid for a well-formed id); **409** if the name is already taken in this crawl (case-insensitive) or the crawl already has 20 members; **422** on validation errors.
- **R14. `POST /api/crawls/{id}/candidates`**. Needs a Bearer member token. **Any member** may add candidates.
  - Request: `{"place_id": str}`.
  - **201** `Candidate` for a new candidate (up=down=score=0), and it publishes `candidate_added`.
  - **200** with the existing `Candidate` if the place is already a candidate. No event is published, because nothing was written.
  - Errors: 401, 403, 404; **409** if the crawl already has 50 candidates; **422** if `place_id` isn't an existing `kind='cafe'` place.
- **R15. `POST /api/crawls/{id}/votes`**. Needs a Bearer member token.
  - Request: `{"member_id": int, "place_id": str, "value": -1|1}`. `member_id` is required and must equal the token's member, or the response is **403**.
  - Upserts on `(crawl_id, member_id, place_id)`, so one vote per member per place. Voting again replaces the value.
  - **200** response: `{"vote": Vote, "tally": Tally}`.
  - Always publishes `vote_cast`, even when the value didn't change.
  - Errors: 401, 403, 404; **422** if `value` isn't -1 or 1 (0, 2 and strings are rejected) or if `place_id` isn't a candidate of this crawl.
  - There is no way to clear a vote in M2 (OQ-12).
- **R16. `GET /api/crawls/{id}`**. No auth (OQ-7). **200** `CrawlDetail`. **404** for an unknown or malformed id.

### Events (fixed interface from M2 on)
- **R17.** After a successful commit, each write calls `PUBLISH crawl:{crawl_id} <json>`. The JSON is compact UTF-8, and every event has `"v": 1`, `"type"`, `"crawl_id"` and `"ts"` (an ISO-8601 UTC time). The event types are:
  - `crawl_created`: `{"v":1,"type":"crawl_created","crawl_id","ts","crawl":{"id","title","when","host_name","created_at"},"member":Member}`
  - `member_joined`: `{"v":1,"type":"member_joined","crawl_id","ts","member":Member}`
  - `candidate_added`: `{"v":1,"type":"candidate_added","crawl_id","ts","candidate":Candidate}`
  - `vote_cast`: `{"v":1,"type":"vote_cast","crawl_id","ts","vote":Vote,"tally":Tally}`

  Later milestones may add types, but must not change these.
- **R18.** If publishing fails (for example, Redis is down), the api logs a warning and still returns the 2xx, because the database write is the source of truth. Clients catch up through the resync in R22.
- **R19.** All publishing goes through one `Publisher` object on `app.state.publisher`, with the method `async publish(crawl_id: str, event: dict) -> None`. In production it is backed by `redis.asyncio`. Tests swap in a recording fake.

### Realtime service
- **R20.** `GET /healthz` returns `200 {"status":"ok"}` when Redis `PING` succeeds, and `503 {"status":"redis_unavailable"}` when it doesn't.
- **R21.** `WS /ws/crawls/{crawl_id}`:
  - A `crawl_id` that doesn't match the id regex is closed with code **1008** before it is accepted.
  - Otherwise the service accepts the connection, subscribes to `crawl:{crawl_id}` (one pub/sub per connection, OQ-21), and **only after the subscription is confirmed** sends `{"v":1,"type":"subscribed","crawl_id":"..."}`.
  - It then forwards every Redis message on that channel to the client as a text frame, unchanged.
  - Client-to-server frames are read and ignored.
  - When the client disconnects, it unsubscribes. When Redis drops, it closes the socket with **1011**, so the client reconnects.
  - It doesn't check the database; a well-formed but unknown id simply never receives events.

### Web
- **R22.** Live client:
  - The URL is `ws(s)://{location.host}/ws/crawls/{id}`.
  - Statuses are `connecting`, `live`, `reconnecting` and `closed`.
  - Each time the client receives `subscribed`, it refetches `GET /api/crawls/{id}` (a resync), so events missed while disconnected are recovered.
  - On any close it didn't ask for, it reconnects after `nextDelay(attempt)`: base 500 ms, doubling, capped at 10 s, with ±20% jitter from an injected random source. The attempt count resets on `subscribed`.
  - The status shows on the page as a pill: "Live" or "Reconnecting…".
- **R23.** Routing uses a hand-rolled router (OQ-6). `/` is the M1 map, unchanged. `/c/:crawlId` is the crawl page. Anything else falls back to the map. It uses `history.pushState` and `popstate`; nginx's existing `try_files ... /index.html` already serves deep links.
- **R24.** The map sidebar has a "Start a crawl" button. It opens a form with title, optional date and time, your name, hobby chips (from `GET /api/filters` interests, labelled with `INTEREST_LABELS`) and an optional vibe text. On submit it calls `POST /api/crawls`, saves the session (R26) and navigates to `/c/{id}`.
- **R25.** The crawl page `/c/:crawlId` shows:
  - title, date and host;
  - the live-status pill;
  - an **invite link** (an absolute URL built from `invite_path`) with a Copy button, visible to any member who has the invite token;
  - the **member list** (name, a host badge, hobby chips);
  - a **join form** (name, hobbies, vibe) when the visitor isn't a member yet and the URL or storage has an invite token. If there's no invite token, the page shows "Ask the host for an invite link" and stays read-only;
  - **candidate cafés**, each with up and down buttons (the member's current vote highlighted), up/down/score counts, and the rule-based-guess note when `attr_source === 'rules'`;
  - for members, a **café search box** that calls `GET /api/cafes?q=` with a small limit and has "Add" buttons;
  - a **live tally**: `candidate_added`, `member_joined` and `vote_cast` events update the page without a reload.
- **R26.** The session is stored in `localStorage` under the key `beanthere:crawl:{crawlId}` as `{"memberId": number, "memberToken": string, "inviteToken": string, "name": string}`. A guest who opens an invite link has `inviteToken` stored before joining. When an api call returns 401, the page clears `memberId` and `memberToken` and shows the join form again.
- **R27.** Vitest is set up (`npm test` runs `vitest run`, in the node environment). These pure modules have unit tests: router, invite link, session storage, backoff, event reducer, live socket, and the crawl api client. `npm run build` passes.

### Verification tooling
- **R28.** `services/realtime/scripts/live_check.py` (stdlib `urllib`, plus `websockets` from the dev group) runs against a live stack:
  - **default mode:** it finds 2 cafés with `GET /api/cafes?limit=2`, creates a crawl (host "Ana"), joins "Ben" with the invite, adds a candidate, and opens WS clients A (Ana) and B (Ben) through nginx, waiting for `subscribed` on both. Then Ben votes +1, and it times how long A takes to receive the matching `vote_cast`. Then Ana votes -1, timed to B. It prints both latencies and exits 0 only if both are under 1.0 s.
  - **`--restart` mode:** it does the same setup, opens one WS client, runs `docker compose restart realtime` (cwd = repo root), and reconnects with the same backoff schedule as the web. After the next `subscribed` it casts a vote and checks the event arrives. It prints the reconnect time and exits 0 only if it reconnected and received the event within 30 s.
  - **Options:** `--base` (default `http://localhost:8080`, from `WEB_PORT`). The script never prints tokens.

---

## 4. Acceptance criteria and the tests that prove them

### 4.1 The milestone criteria (verbatim) mapped to proof

| # | Criterion (verbatim) | Automated proof | Left for the user (UNVERIFIED until checked by hand) |
|---|---|---|---|
| AC1 | Two browser windows on the same crawl see each other's votes within 1 second. | `services/realtime/scripts/live_check.py` (exit 0, both latencies < 1.0 s, through nginx on the running stack); `services/realtime/tests/test_ws.py::test_two_clients_same_crawl_both_receive`; `services/web/src/crawlState.test.ts` "applyEvent vote_cast updates tally and votes"; `services/web/src/liveSocket.test.ts` "delivers parsed events to onEvent" | Open the crawl in two real browser windows as two members, vote in one, and see the other update in under 1 s without a reload. |
| AC2 | Restarting the `realtime` container makes the page reconnect on its own. | `live_check.py --restart` (exit 0); `services/web/src/liveSocket.test.ts` "reconnects after an unexpected close using nextDelay", "resyncs on every subscribed", "resets attempts after subscribed", "does not reconnect after close()"; `services/web/src/backoff.test.ts`; `services/realtime/tests/test_ws.py::test_redis_loss_closes_socket_1011` | With the crawl page open, run `docker compose restart realtime`. The pill goes "Reconnecting…" then "Live" with no reload, and a vote from another window shows up afterwards. |
| AC3 | A tampered member token gets a 401 response. | `services/api/tests/test_votes.py::test_tampered_member_token_is_401` (flipped signature char, swapped member id with the old signature, truncated token, each on both `/candidates` and `/votes`); `services/api/tests/test_tokens.py::test_tampered_signature_rejected`, `::test_swapped_member_id_rejected`; the curl check in slice 3 | none |
| AC4 | API tests cover join, vote and permissions, including that a token can't vote as another member. | `services/api/tests/test_crawls.py::test_join_with_invite_returns_member_token`, `::test_join_with_bad_invite_401`, `::test_join_with_other_crawls_invite_401`; `services/api/tests/test_votes.py::test_vote_upsert_and_tally`, `::test_cannot_vote_as_another_member_403`, `::test_token_from_other_crawl_403`, `::test_missing_token_401`, `::test_invite_token_as_bearer_401` | none |
| AC5 | A realtime test shows that a published event reaches a connected client. | `services/realtime/tests/test_ws.py::test_published_event_reaches_connected_client` (real Redis through `TEST_REDIS_URL`; it publishes with a separate Redis client after `subscribed` and asserts the exact JSON arrives within 1 s) | none |

**Skips are not passes.** API and realtime tests skip when `TEST_DATABASE_URL` or `TEST_REDIS_URL` isn't set. The verifier must run with both set, using `pytest -rs`, and confirm **0 skipped**.

### 4.2 Extra criteria (added by this spec)
- **E1.** On an existing M1 volume, `docker compose up --build` (without `down -v`) creates the four tables, and every service reports healthy, including `redis` and `realtime`. Proof: `tests/test_schema.py::test_apply_schema_on_m1_database_adds_tables`, plus the slice 1 command check.
- **E2.** `docker compose run --rm ingest --force` succeeds while candidates exist. Proof: `tests/test_schema.py::test_deleting_places_with_candidates_does_not_fail`, plus the slice 3 command check.
- **E3.** Every write publishes exactly one event of the documented shape; a duplicate candidate publishes none. Proof: `test_crawls.py::test_create_publishes_crawl_created`, `::test_join_publishes_member_joined`; `test_votes.py::test_add_candidate_publishes_candidate_added`, `::test_add_candidate_duplicate_200_no_event`, `::test_vote_publishes_vote_cast_with_tally`; `tests/test_events.py::test_writes_publish_to_real_redis`.
- **E4.** An invite token is never accepted as a member token, and a member token is never accepted as an invite. Proof: `test_tokens.py::test_invite_token_is_not_a_member_token`, `::test_member_token_is_not_an_invite`; `test_votes.py::test_invite_token_as_bearer_401`.
- **E5.** M1 keeps working: all 10 existing api tests and 21 ingest tests pass unchanged, `GET /api/healthz` has the same shape, and the map at `/` behaves as before.
- **E6.** `cd services/web && npm ci && npm test && npm run build` passes.
- **E7.** `realtime` and `redis` publish no host ports (`docker compose ps` shows none).
- **E8.** Writes still succeed when Redis is down. Proof: `test_votes.py::test_vote_succeeds_when_publish_fails`.

### 4.3 Full test list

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
- `test_tampered_member_token_is_401`
- `test_invite_token_as_bearer_401`
- `test_cannot_vote_as_another_member_403`
- `test_token_from_other_crawl_403`
- `test_vote_succeeds_when_publish_fails`

`services/api/tests/test_events.py`:
- `test_writes_publish_to_real_redis` (needs `TEST_REDIS_URL`; subscribes with redis-py, creates a crawl and votes, and asserts the event JSON)

`services/realtime/tests/test_ws.py` (real Redis through `TEST_REDIS_URL`; a fixture runs the app under uvicorn in a background thread on a free port, and tests connect with `websockets` using `asyncio.wait_for` timeouts so a failure can't hang):
- `test_healthz_ok`
- `test_healthz_503_when_redis_down` (`REDIS_URL` pointed at an unused port)
- `test_subscribed_message_on_connect`
- `test_published_event_reaches_connected_client`
- `test_two_clients_same_crawl_both_receive`
- `test_events_are_isolated_per_crawl`
- `test_malformed_crawl_id_closed_1008`
- `test_client_disconnect_unsubscribes` (`PUBSUB NUMSUB crawl:{id}` goes back to 0)
- `test_redis_loss_closes_socket_1011` (`CLIENT KILL TYPE pubsub` on the test Redis)

`services/web/src/*.test.ts` (vitest; the `describe` / `it` names are listed):
- `router.test.ts`, `parseRoute`: "/ is map", "/c/abcDEF123_-x is crawl", "bad crawl id falls back to map", "trailing slash ok"
- `invite.test.ts`: "buildInviteUrl uses origin + invite_path", "readInvite parses #invite=", "readInvite returns null without fragment"
- `session.test.ts` (with an in-memory Storage): "save/load round trip per crawl", "clearMember keeps inviteToken", "corrupt JSON returns null"
- `backoff.test.ts`, `nextDelay`: "500ms first", "doubles", "caps at 10s", "jitter stays within ±20%"
- `crawlState.test.ts`, `applyEvent`: "member_joined appends once (idempotent)", "candidate_added appends once", "vote_cast updates tally and votes", "vote_cast replaces a member's previous vote", "ignores other crawl ids and unknown types"
- `liveSocket.test.ts` (with a fake WebSocket class and fake timers): "status connecting→live on subscribed", "delivers parsed events to onEvent", "resyncs on every subscribed", "reconnects after an unexpected close using nextDelay", "resets attempts after subscribed", "does not reconnect after close()", "builds wss url on https"
- `api.test.ts` (with a stub `fetch`): "createCrawl posts JSON", "vote sends Bearer token and member_id", "non-2xx throws ApiError with status"

---

## 5. Technical approach

### 5.1 Stack
This is the fixed stack only, plus the items flagged in the open questions:
- `redis` (redis-py, with asyncio) in the api and realtime (OQ-2);
- `websockets` as a realtime dev dependency (OQ-4). It already comes in through `uvicorn[standard]`;
- `vitest` as a web dev dependency (OQ-5).

Nothing else is new: no react-router, no fakeredis, no jsdom.

### 5.2 Files

**api** (`services/api/`)
- `app/schema.sql` (new): the DDL from R7, with `CREATE TABLE IF NOT EXISTS` and `CREATE [UNIQUE] INDEX IF NOT EXISTS`.
- `app/migrate.py` (new): `apply_schema(conn)`. It runs the file in one transaction after `SELECT pg_advisory_xact_lock(hashtext('bean-there-schema'))`.
- `app/tokens.py` (new): pure functions `new_crawl_id()`, `sign_member(secret, crawl_id, member_id)`, `verify_member(secret, token) -> (crawl_id, member_id)` (raises `InvalidToken`), `invite_token(secret, crawl_id)`, `verify_invite(secret, crawl_id, token) -> bool`.
- `app/events.py` (new): the `Publisher` protocol, `RedisPublisher(url)` (a lazy `redis.asyncio.from_url`), event builder functions (one per type, so the shape lives in one place), and `publish_safely()` with the R18 behaviour.
- `app/crawls.py` (new): `APIRouter(prefix="/api/crawls")` with the 5 endpoints, plus the `current_member` dependency that parses the Bearer header.
- `app/crawl_queries.py` (new): the SQL for crawls. `"when"` is always quoted.
- `app/models.py` (edit): new Pydantic request and response models. The existing models don't change.
- `app/main.py` (edit): the lifespan reads `SECRET_KEY` (empty means fail; the dev default means warn) and `REDIS_URL`, calls `apply_schema`, sets `app.state.publisher`, and does `include_router(crawls.router)`. The M1 routes don't change.
- `pyproject.toml` and `uv.lock` (edit): add `redis`.
- `tests/conftest.py` (edit):
  - widen the reset to `DROP TABLE IF EXISTS votes, crawl_candidates, crawl_members, crawls, places, ingest_runs CASCADE`, then apply `001_schema.sql` as today (the api lifespan applies `schema.sql` when the client starts);
  - set `SECRET_KEY=test-secret`;
  - add a `publisher` fixture that swaps `app.state.publisher` for a `RecordingPublisher`, plus helpers `make_crawl()` and `join()`.

  The M1 fixtures and place data don't change.
- `tests/test_tokens.py`, `test_schema.py`, `test_crawls.py`, `test_votes.py`, `test_events.py` (new).

**realtime** (`services/realtime/`, new; it mirrors the api layout)
- `pyproject.toml` and `uv.lock`: dependencies `fastapi`, `uvicorn[standard]`, `redis`; the dev group is pytest plus `websockets` and the same HTTP test client the api uses.
- `app/__init__.py` and `app/main.py`: the lifespan builds a `redis.asyncio` client from `REDIS_URL`; it serves `GET /healthz` and `WS /ws/crawls/{crawl_id}` as in R20 and R21.
- `Dockerfile`: the same pattern as the api (python:3.13-slim, uv 0.9, non-root `app` user, `EXPOSE 8000`, `HEALTHCHECK` against `http://localhost:8000/healthz`, `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers`).
- `tests/conftest.py`: skips without `TEST_REDIS_URL`; provides the uvicorn-in-a-thread server fixture.
- `tests/test_ws.py`.
- `scripts/live_check.py` (R28).

**web** (`services/web/`)
- `package.json` and `package-lock.json`: add `vitest` (dev) and the script `"test": "vitest run"`. Pick a vitest version whose peer range accepts the installed `vite ^8`; check it with `npm view vitest peerDependencies`.
- `vite.config.ts`: add `test: { environment: 'node' }` (or a separate `vitest.config.ts`) and a dev proxy `'/ws': { target: process.env.REALTIME_URL ?? 'http://localhost:8002', ws: true }`, documented as dev-only. Realtime has no host port, so this proxy is only useful when running realtime locally.
- `nginx.conf`: the `/ws/` location from R4. `/api/` doesn't change.
- `src/router.ts` (`parseRoute`, `navigate`, `useRoute`), `src/invite.ts`, `src/session.ts`, `src/backoff.ts`, `src/crawlState.ts` (types plus `applyEvent`, `fromDetail`), `src/liveSocket.ts` (`createLiveSocket({url, onEvent, onStatus, onResync, WebSocketImpl, timers, random})`), each with a `*.test.ts` next to it.
- `src/api.ts` (edit): crawl types, plus `createCrawl`, `joinCrawl`, `getCrawl`, `addCandidate`, `vote` and an `ApiError` carrying `status`. The M1 functions don't change.
- `src/main.tsx` (edit): render `<Root/>`, which switches between `App` (the M1 map) and `CrawlPage` by route.
- `src/components/StartCrawl.tsx`, `src/components/CrawlPage.tsx`, `src/components/JoinForm.tsx`, `src/components/CandidateList.tsx`, `src/components/CafePicker.tsx` (new).
- `src/App.tsx` (edit): add the "Start a crawl" button and the `StartCrawl` form in the sidebar only.
- `src/styles.css` (edit).

**root**
- `docker-compose.yml`: R1 to R3, plus the env vars.
- `.env.example`: `SECRET_KEY`, `REDIS_URL`.

### 5.3 Data flow
1. A browser calls `POST /api/crawls/{id}/votes` through nginx to the api.
2. The api upserts the vote and computes the tally in one transaction, commits, then runs `PUBLISH crawl:{id}`.
3. Redis delivers the message to `realtime`, which has one pub/sub per WebSocket.
4. `realtime` forwards it through the nginx `/ws/` proxy to every browser on that crawl.
5. Each browser runs `applyEvent` and re-renders.

The api never talks to realtime directly.

### 5.4 External services
None. No Cohere calls; no external URLs beyond the existing OpenFreeMap tiles.

---

## 6. Slices

Each slice leaves `docker compose up --build` working. Shared setup for the checks below:
```bash
docker run -d --name bt-test-pg    -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine
docker run -d --name bt-test-redis -p 6380:6379 redis:7-alpine      # any free host port
export TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres
export TEST_REDIS_URL=redis://localhost:6380/0
B=http://localhost:${WEB_PORT:-8080}    # always go through nginx; the local .env has API_PORT=8001
T=$(mktemp -d)                          # scratch dir for check output
```

### Slice 1: Schema, migration and tokens (api)
- **Content:** `schema.sql` plus `apply_schema` run at api startup; pure HMAC member and invite tokens; `SECRET_KEY` handling.
- **Files:** `services/api/app/schema.sql`, `app/migrate.py`, `app/tokens.py`, `app/main.py`, `tests/conftest.py`, `tests/test_tokens.py`, `tests/test_schema.py`, `docker-compose.yml` (api `SECRET_KEY`), `.env.example`.
- **Acceptance check:**
  - `cd services/api && uv run --python 3.13 pytest -rs` gives all passed, 0 skipped (10 M1 tests plus the new ones).
  - On the **existing** M1 volume: `docker compose up -d --build`, then `docker compose exec db psql -U ${POSTGRES_USER:-coffee} -d ${POSTGRES_DB:-coffee} -c '\dt'` lists `crawls, crawl_members, crawl_candidates, votes`.
  - `docker compose restart api` twice: the api is healthy, with no errors in `docker compose logs api`.
  - `curl -s $B/api/healthz` returns `{"status":"ok","places":<n>}`.
  - `docker compose logs api | grep -c <SECRET_KEY value>` returns 0.

### Slice 2: Redis, the publisher, and create / join / get (api)
- **Content:** add the `redis` service; `RedisPublisher`; `POST /api/crawls`, `POST /api/crawls/{id}/join`, `GET /api/crawls/{id}`; the `crawl_created` and `member_joined` events.
- **Files:** `docker-compose.yml` (redis service, api `REDIS_URL` and depends_on), `.env.example`, `services/api/pyproject.toml`, `uv.lock`, `app/events.py`, `app/crawls.py`, `app/crawl_queries.py`, `app/models.py`, `app/main.py`, `tests/conftest.py`, `tests/test_crawls.py`, `tests/test_events.py` (create and join part).
- **Acceptance check:**
  - The pytest command above gives 0 failed, 0 skipped.
  - `docker compose up -d --build`, then `docker compose ps` shows `redis` healthy with no published port.
  - Run `(timeout 5 docker compose exec -T redis redis-cli PSUBSCRIBE 'crawl:*' > $T/ev.txt &)`, then `curl -s -XPOST $B/api/crawls -H 'content-type: application/json' -d '{"title":"Check","host_name":"Ana"}'`. It returns 201 with `member_token` and `invite_token`, and `$T/ev.txt` contains `"type":"crawl_created"`.
  - Joining with that invite returns 201. Joining with the invite altered returns 401. `GET` lists 2 members.

### Slice 3: Candidates, votes and permissions (api)
- **Content:** `POST /candidates` and `POST /votes`, the Bearer `current_member` dependency, the 401 and 403 rules, tallies, the `candidate_added` and `vote_cast` events, and publish-failure tolerance.
- **Files:** `services/api/app/crawls.py`, `app/crawl_queries.py`, `app/models.py`, `app/events.py`, `tests/test_votes.py`, `tests/test_events.py`, `tests/test_schema.py` (the ingest-delete test, if not done in slice 1).
- **Acceptance check:**
  - The pytest command gives 0 failed, 0 skipped. It includes `test_tampered_member_token_is_401` and `test_cannot_vote_as_another_member_403`.
  - Curl: add a candidate with the host token (201), vote +1 (200, tally `up=1`). Repeat with the last signature character of the token changed: **401**. With Ben's token and `member_id` = Ana's id: **403**.
  - `docker compose run --rm ingest --force` exits 0. Afterwards, `GET` still returns 200.

### Slice 4: The realtime service and the nginx /ws proxy
- **Content:** `services/realtime` (healthz, WebSocket forwarding, the `subscribed` handshake, 1008 and 1011 closes); the compose service and healthcheck; the nginx `/ws/` location with a runtime resolver; web depends_on realtime; `live_check.py`.
- **Files:** `services/realtime/**` (pyproject, uv.lock, Dockerfile, `app/main.py`, `tests/conftest.py`, `tests/test_ws.py`, `scripts/live_check.py`), `docker-compose.yml`, `services/web/nginx.conf`, `.env.example` (comment on `REDIS_URL` use).
- **Acceptance check:**
  - `cd services/realtime && TEST_REDIS_URL=$TEST_REDIS_URL uv run --python 3.13 pytest -rs` gives 0 failed, 0 skipped, and includes `test_published_event_reaches_connected_client`.
  - `docker compose up -d --build`: all services are healthy, and `docker compose ps realtime` shows no host port.
  - `cd services/realtime && uv run --python 3.13 python scripts/live_check.py --base $B` exits 0 and prints both latencies under 1.0 s.
  - `uv run --python 3.13 python scripts/live_check.py --base $B --restart` exits 0.
  - `docker compose up -d --force-recreate realtime`, then rerunning the default check still exits 0. This proves the nginx resolver picks up a new container IP.

### Slice 5: Web test harness and pure logic
- **Content:** add vitest; the router, invite, session, backoff, crawlState and liveSocket modules with their tests; `main.tsx` routes to the M1 `App` for `/` and to a placeholder `CrawlPage` for `/c/:id`.
- **Files:** `services/web/package.json`, `package-lock.json`, `vite.config.ts`, `src/router.ts`, `src/invite.ts`, `src/session.ts`, `src/backoff.ts`, `src/crawlState.ts`, `src/liveSocket.ts`, their `*.test.ts` files, `src/main.tsx`, `src/components/CrawlPage.tsx` (placeholder).
- **Acceptance check:**
  - `cd services/web && npm ci && npm test && npm run build` all pass.
  - `docker compose up -d --build web`: `curl -s -o /dev/null -w '%{http_code}' $B/c/abcdefghijkl` returns 200, and the map at `/` still loads.

### Slice 6: Start a crawl, the join flow, the invite link and the member list (web)
- **Content:** crawl functions in `api.ts`; the "Start a crawl" form on the map sidebar; the crawl page with header, invite link and Copy button, join form (including the no-invite state) and member list. Data comes from `GET`, with no live updates yet.
- **Files:** `services/web/src/api.ts`, `src/api.test.ts`, `src/App.tsx`, `src/components/StartCrawl.tsx`, `src/components/CrawlPage.tsx`, `src/components/JoinForm.tsx`, `src/styles.css`.
- **Acceptance check:**
  - `npm test && npm run build` pass.
  - `docker compose up -d --build web`.
  - Scripted: create a crawl with curl, then `curl -s $B/c/<id>` returns index.html (200).
  - Manual (verifier notes it as UNVERIFIED if no browser is available): start a crawl from the map, open the invite link in a private window, join, and see 2 members after a refresh.

### Slice 7: Candidates, voting and the live tally with reconnect (web)
- **Content:** the café picker (`/api/cafes?q=`) with Add; the candidate list with up and down buttons, counts and the rule-based note; `liveSocket` wired in with the status pill and resync on `subscribed`; events applied through `applyEvent`; on 401, clear the member session.
- **Files:** `services/web/src/components/CrawlPage.tsx`, `src/components/CandidateList.tsx`, `src/components/CafePicker.tsx`, `src/api.ts`, `src/crawlState.ts` (if needed), `src/styles.css`, plus tests for any new pure logic.
- **Acceptance check:**
  - `npm test && npm run build` pass.
  - `docker compose up -d --build`.
  - `live_check.py --base $B` and `live_check.py --base $B --restart` both exit 0. This reconfirms the whole stack through nginx.
  - Every service is healthy.
  - The browser checks for AC1 and AC2 in 4.1 are handed to the user as UNVERIFIED.

The Gate 3 whole-milestone verification also re-runs:
- `services/ingest` pytest (21 tests);
- `services/api` pytest with both test URLs set and 0 skipped;
- `services/realtime` pytest;
- `services/web` `npm test` and `npm run build`;
- a fresh `git clone` into a temp folder followed by `docker compose up --build`, with every service healthy.

---

## 7. Deployment notes

- **Environments:** local Docker Compose only in M2. Deploying is M5.
- **New services:**
  - `redis` (`redis:7-alpine`): no host port, no volume. In M2 it is pub/sub only, so losing its data is harmless. M3 decides on persistence for the budget counter (OQ-19).
  - `realtime` (built from `services/realtime`): container port 8000, no host port, reachable only through nginx at `/ws/`.
- **Startup order:** `db` (healthy) → `ingest` (completed) and `redis` (healthy) → `api` (healthy; applies `schema.sql`) and `realtime` (healthy) → `web`.
- **Env vars:**
  - `SECRET_KEY` (api). Compose uses `${SECRET_KEY:-dev-insecure-change-me}`, and `.env.example` has the same value with the comment "dev only; production must set a long random value, e.g. `openssl rand -hex 32`". Changing it invalidates every member and invite token. **M5 deploy must set a real value**, and deploy-worker must check that it isn't the default. Never log it.
  - `REDIS_URL` (api, realtime). Compose uses `${REDIS_URL:-redis://redis:6379/0}`. It is internal and normally not overridden.
  - Test-only, never in compose: `TEST_DATABASE_URL` (existing) and `TEST_REDIS_URL` (new).
- **Ports:** don't hardcode host ports. `API_PORT` and `WEB_PORT` stay as they are; the dev machine uses `API_PORT=8001` in `.env` because host port 8000 is busy. All verifier checks go through `WEB_PORT` (nginx).
- **Healthchecks:**
  - `redis`: `redis-cli ping` in compose.
  - `realtime`: a Dockerfile `HEALTHCHECK` that hits `/healthz`, which checks Redis `PING`.
  - The existing api and web checks don't change.
- **Data safety:** the migration is additive and idempotent. M2 never needs `docker compose down -v`.
- **nginx:** WebSockets need `proxy_read_timeout 3600s`. The runtime `resolver 127.0.0.11` is Docker's embedded DNS. M5's Caddy, in front of nginx, must pass WebSocket upgrades for `/ws/` too.

---

## 8. Open questions (each with a recommended default)

1. **OQ-1 Schema migration for existing volumes.** Default: the api applies `services/api/app/schema.sql` at startup (idempotent, under an advisory lock). There is no `db/init/002` file, so the DDL lives in one place. *Alternative:* `db/init/002_crawls.sql` plus the same SQL at startup, which duplicates it.
2. **OQ-2 Redis client library.** Default: `redis` (redis-py, which includes `redis.asyncio`) in the api and realtime, treated as part of the fixed "Redis 7" stack. It is technically a new Python dependency, so it needs your OK.
3. **OQ-3 How realtime and API tests reach Redis.** Default: a real `redis:7-alpine` container through `TEST_REDIS_URL`, the same pattern as `TEST_DATABASE_URL`. API tests mostly use an in-process `RecordingPublisher`, plus one real-Redis test. No fakeredis, which would be a dependency outside the stack.
4. **OQ-4 `websockets` as a realtime dev dependency** (for tests and `live_check.py`). Default: yes. It is already installed through `uvicorn[standard]`; this only declares it.
5. **OQ-5 Vitest.** Default: add `vitest` as a web dev dependency with the node environment only. No jsdom or Testing Library; components are covered by `npm run build` and the manual checks.
6. **OQ-6 Client-side routing.** Default: a hand-rolled router of about 40 lines (`parseRoute`, `pushState`, `popstate`). *Alternative:* react-router, which is a new dependency.
7. **OQ-7 Read access.** Default: `GET /api/crawls/{id}` and the WebSocket are open to anyone who has the unguessable 12-character crawl id; writes need a member token. *Alternative:* require a member or invite token on GET and on the WebSocket (as `?token=`), which adds `SECRET_KEY` to realtime.
8. **OQ-8 Invite token design.** Default: a deterministic HMAC of the crawl id, with no storage, no expiry and no revocation, carried in the URL fragment `#invite=`.
9. **OQ-9 Token expiry.** Default: none in M2. A member token is valid until `SECRET_KEY` changes.
10. **OQ-10 Host membership.** Default: the host is auto-joined on create with `is_host=true` and gets a member token in the 201 response.
11. **OQ-11 Who may add candidates.** Default: any member. Candidates can't be removed in M2.
12. **OQ-12 Clearing a vote.** Default: not possible. Values are strictly -1 or 1; voting again replaces the value. Tapping your current choice does nothing. There is no DELETE endpoint (it would be a 6th endpoint).
13. **OQ-13 Duplicate member names.** Default: 409, case-insensitive, per crawl. Someone who loses localStorage rejoins under a new name.
14. **OQ-14 The `when` column.** Default: `timestamptz NULL`, so M4 can check opening hours. *Alternative:* free text ("Saturday afternoon").
15. **OQ-15 Interest vocabulary.** Default: the api checks only the slug format (`^[a-z_]{1,32}$`, max 10 items); the web offers only the known chips from `/api/filters`. *Alternative:* the api checks against the `places` interests.
16. **OQ-16 Caps.** Default: 20 members and 50 candidates per crawl; going over returns 409. The 50 matches M3's "rerank the top 50 candidates".
17. **OQ-17 How members add candidates.** Default: a café search box on the crawl page (`GET /api/cafes?q=`). An "Add to crawl" button on the M1 map card is deferred.
18. **OQ-18 Redis image tag.** Default: `redis:7-alpine`, matching the alpine PostGIS precedent; it is still Redis 7. *Alternative:* the literal `redis:7`.
19. **OQ-19 Redis persistence.** Default: no volume in M2 (pub/sub only). M3 decides, because the Cohere budget counter needs to survive restarts.
20. **OQ-20 Publish failure.** Default: log a warning and still return the 2xx; clients resync on their next `subscribed`.
21. **OQ-21 Realtime fan-out.** Default: one Redis pub/sub connection per WebSocket. That is the simplest design and fine at demo scale. *Alternative:* one shared subscriber with in-process fan-out.
22. **OQ-22 Production SECRET_KEY guard.** Default: the api fails only when `SECRET_KEY` is empty, and warns on the dev default. M5's deploy-worker must check it's overridden. No `APP_ENV` variable in M2.
23. **OQ-23 Event versioning.** Default: every event carries `"v": 1`. Realtime forwards payloads unchanged and never parses them, except for its own `subscribed` message.
24. **OQ-24 Extra columns beyond the listed ones.** Default: add `crawl_members.id`, `is_host` and `joined_at`; `crawl_candidates.added_by` and `added_at`; and `votes.updated_at`. `votes.member_id` needs a member id to reference, and the others support the UI and ordering. No listed column is renamed or dropped.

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
