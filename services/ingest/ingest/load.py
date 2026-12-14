"""Load enriched places into PostGIS in one transaction."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import psycopg

from .enrich import enrich

log = logging.getLogger(__name__)

COPY_COLUMNS = (
    "id, kind, name, category, address, locality, website, brand, confidence, "
    "style, price_tier, vibes, interests, attr_source, lon, lat"
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(records: list[dict]):
    for r in records:
        e = enrich(r)
        if e is None:
            continue
        yield (
            r["id"], e.kind, r["name"], r["category"], r.get("address"), r.get("locality"),
            r.get("website"), r.get("brand"), r["confidence"], e.style, e.price_tier,
            e.vibes, e.interests, e.attr_source, r["lon"], r["lat"],
        )


def load(conn: psycopg.Connection, records: list[dict], snapshot_sha: str, force: bool = False) -> dict:
    with conn.transaction():
        done = conn.execute(
            "SELECT cafes, activities FROM ingest_runs WHERE snapshot_sha256 = %s", (snapshot_sha,)
        ).fetchone()
        if done and not force:
            log.info("snapshot %s already loaded, skipping", snapshot_sha[:12])
            return {"cafes": done[0], "activities": done[1], "skipped": True}

        conn.execute(
            "CREATE TEMP TABLE staging (id text, kind text, name text, category text, address text, "
            "locality text, website text, brand text, confidence real, style text, price_tier smallint, "
            "vibes text[], interests text[], attr_source text, lon float8, lat float8) ON COMMIT DROP"
        )
        with conn.cursor().copy(f"COPY staging ({COPY_COLUMNS}) FROM STDIN") as copy:
            for row in rows(records):
                copy.write_row(row)

        conn.execute("DELETE FROM places")
        conn.execute(
            "INSERT INTO places (id, kind, name, category, address, locality, website, brand, "
            "confidence, style, price_tier, vibes, interests, attr_source, geom) "
            "SELECT DISTINCT ON (id) id, kind, name, category, address, locality, website, brand, "
            "confidence, style, price_tier, vibes, interests, attr_source, "
            "ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography FROM staging ORDER BY id"
        )
        counts = dict(conn.execute("SELECT kind, count(*) FROM places GROUP BY kind").fetchall())
        conn.execute("DELETE FROM ingest_runs")
        conn.execute(
            "INSERT INTO ingest_runs (snapshot_sha256, cafes, activities) VALUES (%s, %s, %s)",
            (snapshot_sha, counts.get("cafe", 0), counts.get("activity", 0)),
        )
    return {"cafes": counts.get("cafe", 0), "activities": counts.get("activity", 0), "skipped": False}
