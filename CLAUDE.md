# Bean There

A Toronto café + activity crawl planner. Docker Compose, one service per folder in `services/`.

## Stack
- Python 3.13 + uv + FastAPI + psycopg 3 (api, ingest, agent)
- React 19 + TypeScript + Vite + MapLibre (web)
- Postgres 17 + PostGIS + pgvector; Redis 7

## AI
- The running app uses **Cohere only** (Embed, Rerank, Command via the v2 SDK). Claude Code is the build tool, not part of the product.
- All Cohere calls go through `services/api/app/cohere_client.py`, with caching, a monthly budget in Redis, and a rule-based fallback when `COHERE_ENABLED=false`.

## Rules
- Never commit secrets. Read keys from env. Update `.env.example` when adding a variable.
- Every change ships with tests. Python: pytest. Web: vitest for logic, and `npm run build` must pass. Run the tests for the service you touched before saying you are done.
- Keep `docker compose up --build` working from a fresh clone. Add a healthcheck to every long-running service.
- Small commits with clear messages. Don't push or open PRs unless I ask.

## Commands
- `docker compose up --build`: the whole stack at http://localhost:8080
- `cd services/<svc> && uv run pytest`
- `cd services/web && npm run build`
