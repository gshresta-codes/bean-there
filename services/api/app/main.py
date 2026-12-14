"""Coffee Crawl Planner API: café search, filters and nearby activities."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from . import queries
from .models import Activity, Cafe, CafeDetail, Filters

WALK_METRES_PER_MIN = 80  # straight-line estimate until the routing service lands


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = AsyncConnectionPool(
        os.environ["DATABASE_URL"], min_size=1, max_size=10, open=False, kwargs={"row_factory": dict_row}
    )
    await pool.open(wait=True, timeout=30)
    app.state.pool = pool
    yield
    await pool.close()


app = FastAPI(title="Coffee Crawl Planner API", version="0.1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
router = APIRouter(prefix="/api")


async def conn():
    async with app.state.pool.connection() as c:
        yield c


Conn = Annotated[object, Depends(conn)]


def csv(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def parse_bbox(bbox: str | None) -> tuple[float, float, float, float] | None:
    if not bbox:
        return None
    try:
        west, south, east, north = (float(v) for v in bbox.split(","))
    except ValueError:
        raise HTTPException(422, "bbox must be west,south,east,north")
    if not (west < east and south < north):
        raise HTTPException(422, "bbox must be west,south,east,north with west<east and south<north")
    return west, south, east, north


@router.get("/healthz")
async def healthz(c: Conn) -> dict:
    row = await (await c.execute(queries.HEALTH)).fetchone()
    return {"status": "ok", "places": row["places"]}


@router.get("/filters", response_model=Filters)
async def filters(c: Conn) -> Filters:
    rows = await (await c.execute(queries.FILTER_COUNTS)).fetchall()
    out: dict[str, dict[str, int]] = {"style": {}, "vibe": {}, "price": {}, "interest": {}}
    for r in rows:
        out[r["facet"]][r["value"]] = r["n"]
    return Filters(styles=out["style"], vibes=out["vibe"], prices=out["price"], interests=out["interest"])


@router.get("/cafes", response_model=list[Cafe])
async def cafes(
    c: Conn,
    bbox: Annotated[str | None, Query(description="west,south,east,north")] = None,
    style: Annotated[str | None, Query(description="comma-separated styles (any of)")] = None,
    vibe: Annotated[str | None, Query(description="comma-separated vibes (all of)")] = None,
    price_max: Annotated[int | None, Query(ge=1, le=3)] = None,
    hide_chains: bool = False,
    q: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 800,
) -> list[dict]:
    box = parse_bbox(bbox)
    params = {
        "has_bbox": box is not None,
        "west": box[0] if box else 0,
        "south": box[1] if box else 0,
        "east": box[2] if box else 0,
        "north": box[3] if box else 0,
        "styles": csv(style),
        "vibes": csv(vibe),
        "price_max": price_max,
        "hide_chains": hide_chains,
        "q": f"%{q}%" if q else None,
        "limit": limit,
    }
    return await (await c.execute(queries.SEARCH_CAFES, params)).fetchall()


@router.get("/cafes/{cafe_id}", response_model=CafeDetail)
async def cafe(c: Conn, cafe_id: str) -> dict:
    row = await (await c.execute(queries.GET_CAFE, {"id": cafe_id})).fetchone()
    if not row:
        raise HTTPException(404, "café not found")
    return row


@router.get("/cafes/{cafe_id}/nearby", response_model=list[Activity])
async def nearby(
    c: Conn,
    cafe_id: str,
    interests: Annotated[str | None, Query(description="comma-separated interests (any of)")] = None,
    radius_m: Annotated[int, Query(ge=100, le=3000)] = 1000,
    limit: Annotated[int, Query(ge=1, le=50)] = 12,
    order: Literal["closest", "variety"] = "variety",
) -> list[dict]:
    exists = await (await c.execute(queries.GET_CAFE, {"id": cafe_id})).fetchone()
    if not exists:
        raise HTTPException(404, "café not found")
    params = {"id": cafe_id, "interests": csv(interests), "radius": radius_m, "limit": limit}
    rows = await (await c.execute(queries.NEARBY_ACTIVITIES, params)).fetchall()
    for r in rows:
        r["walk_min"] = max(1, round(r["distance_m"] / WALK_METRES_PER_MIN))
    if order == "variety":
        rows = interleave_by_interest(rows)
    return rows[:limit]


def interleave_by_interest(rows: list[dict]) -> list[dict]:
    """Round-robin across each place's first interest so one category doesn't fill the list."""
    buckets: dict[str, list[dict]] = {}
    for r in rows:
        buckets.setdefault(r["interests"][0] if r["interests"] else "", []).append(r)
    out: list[dict] = []
    while any(buckets.values()):
        for key in list(buckets):
            if buckets[key]:
                out.append(buckets[key].pop(0))
    return out


app.include_router(router)
