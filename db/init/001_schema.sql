-- Runs once, when the Postgres volume is first created.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS places (
    id          text PRIMARY KEY,
    kind        text NOT NULL CHECK (kind IN ('cafe', 'activity')),
    name        text NOT NULL,
    category    text NOT NULL,
    address     text,
    locality    text,
    website     text,
    brand       text,
    confidence  real NOT NULL,
    -- café attributes (NULL / empty for activities)
    style       text,
    price_tier  smallint CHECK (price_tier BETWEEN 1 AND 3),
    vibes       text[] NOT NULL DEFAULT '{}',
    -- activity attributes (empty for cafés)
    interests   text[] NOT NULL DEFAULT '{}',
    attr_source text NOT NULL DEFAULT 'rules',
    geom        geography(Point, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS places_geom_idx ON places USING gist (geom);
CREATE INDEX IF NOT EXISTS places_kind_idx ON places (kind);
CREATE INDEX IF NOT EXISTS places_vibes_idx ON places USING gin (vibes);
CREATE INDEX IF NOT EXISTS places_interests_idx ON places USING gin (interests);

-- Which data snapshot is loaded; the ingest job skips work when it already matches.
CREATE TABLE IF NOT EXISTS ingest_runs (
    snapshot_sha256 text PRIMARY KEY,
    loaded_at       timestamptz NOT NULL DEFAULT now(),
    cafes           integer NOT NULL,
    activities      integer NOT NULL
);
