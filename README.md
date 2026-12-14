# ☕ Coffee Crawl Planner

Find a café in Toronto that fits your vibe, budget and coffee style, then see fun things to do nearby based on your hobbies. Milestone 1 of a multi-service, containerized app.

## Run it

```bash
cp .env.example .env   # optional, defaults work
docker compose up --build
# open http://localhost:8080  (API docs: http://localhost:8080/api/docs)
```

## Services

| Container | What it does |
|---|---|
| `db` | Postgres 17 + PostGIS. Schema in `db/init/`. |
| `ingest` | One-shot job. Loads `data/toronto.jsonl.gz`, tags cafés with style, price and vibe, and tags activities with interests. Skips if that snapshot is already loaded. |
| `api` | FastAPI: `/api/cafes`, `/api/cafes/{id}/nearby`, `/api/filters`, `/api/healthz`. |
| `web` | React + MapLibre, built by Vite and served by nginx, which also proxies `/api`. |

## Data

Places come from [Overture Maps](https://overturemaps.org) (places theme, CDLA-Permissive-2.0). Refresh the snapshot with:

```bash
cd services/ingest && uv run python -m ingest --refresh --no-load --snapshot ../../data/toronto.jsonl.gz
```

Price and vibe are rule-based estimates for now (`attr_source = "rules"`), and the UI says so.

## Tests

```bash
cd services/ingest && uv run pytest
docker run -d -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine
cd services/api && TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres uv run pytest
cd services/web && npm ci && npm run build
```

Map tiles: [OpenFreeMap](https://openfreemap.org). Map data © OpenStreetMap contributors.
