"""Integration tests run against a real PostGIS database.

Set TEST_DATABASE_URL to an empty database you don't mind being wiped, e.g.
    docker run -d -p 5433:5432 -e POSTGRES_PASSWORD=test postgis/postgis:17-3.5-alpine
    TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres uv run pytest
"""

import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

SCHEMA = Path(__file__).resolve().parents[3] / "db" / "init" / "001_schema.sql"

# Two cafés near King & Spadina, one far away in Scarborough, plus nearby activities.
PLACES = [
    # id, kind, name, category, style, price, vibes, interests, lon, lat
    ("c-indie", "cafe", "Fixture Indie Cafe", "coffee_shop", "independent", 2, ["cozy", "study_friendly"], [], -79.3957, 43.6455),
    ("c-chain", "cafe", "Fixture Tim Hortons", "coffee_shop", "chain", 1, ["quick_grab"], [], -79.3950, 43.6450),
    ("c-far", "cafe", "Fixture Roasters", "coffee_shop", "roastery", 3, ["specialty"], [], -79.2300, 43.7800),
    ("a-gallery", "activity", "Fixture Gallery", "art_gallery", None, None, [], ["art"], -79.3965, 43.6460),
    ("a-books", "activity", "Fixture Books", "books_music_and_video_store", None, None, [], ["books", "music"], -79.3940, 43.6445),
    ("a-park", "activity", "Fixture Park", "park", None, None, [], ["nature"], -79.3990, 43.6470),
    ("a-far-park", "activity", "Far Park", "park", None, None, [], ["nature"], -79.2310, 43.7810),
]


@pytest.fixture(scope="session")
def database_url():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS places, ingest_runs")
        conn.execute(SCHEMA.read_text())
        for p in PLACES:
            conn.execute(
                "INSERT INTO places (id, kind, name, category, style, price_tier, vibes, interests, confidence, geom) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0.9, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)",
                p,
            )
    return url


@pytest.fixture(scope="session")
def client(database_url):
    os.environ["DATABASE_URL"] = database_url
    from app.main import app

    with TestClient(app) as c:
        yield c
