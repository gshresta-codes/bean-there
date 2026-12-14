"""Download café and activity places for a city from Overture Maps.

Overture publishes its places theme as GeoParquet on a public S3 bucket under
CDLA-Permissive-2.0 (https://docs.overturemaps.org/attribution/). Reading only
the row groups whose bounding box overlaps the city keeps a refresh to seconds.
"""

from __future__ import annotations

import gzip
import json
import os
import struct
from pathlib import Path

from .enrich import ACTIVITY_CATEGORIES, CAFE_CATEGORIES

BUCKET = "overturemaps-us-west-2"
DEFAULT_RELEASE = "2026-11-18.0"
MIN_CONFIDENCE = 0.5

# lon_min, lat_min, lon_max, lat_max
CITIES = {"toronto": (-79.64, 43.58, -79.11, 43.86)}

COLUMNS = [
    "id",
    "geometry",
    "confidence",
    "websites",
    "addresses",
    "names",
    "operating_status",
    "basic_category",
    "taxonomy",
    "brand",
]


def _point(wkb: bytes) -> tuple[float, float]:
    """Decode a little- or big-endian WKB point to (lon, lat)."""
    order = "<" if wkb[0] == 1 else ">"
    (geom_type,) = struct.unpack(order + "I", wkb[1:5])
    if geom_type != 1:
        raise ValueError(f"expected a WKB point, got type {geom_type}")
    return struct.unpack(order + "dd", wkb[5:21])


def to_record(row: dict) -> dict | None:
    category = row.get("basic_category")
    if category not in CAFE_CATEGORIES | ACTIVITY_CATEGORIES:
        return None
    if (row.get("confidence") or 0) < MIN_CONFIDENCE:
        return None
    if "closed" in (row.get("operating_status") or ""):
        return None
    name = (row.get("names") or {}).get("primary")
    if not name:
        return None
    lon, lat = _point(row["geometry"])
    address = (row.get("addresses") or [{}])[0] or {}
    taxonomy = row.get("taxonomy") or {}
    brand = ((row.get("brand") or {}).get("names") or {}).get("primary")
    return {
        "id": row["id"],
        "name": name,
        "lon": round(lon, 6),
        "lat": round(lat, 6),
        "address": address.get("freeform"),
        "locality": address.get("locality"),
        "category": category,
        "taxonomy": taxonomy.get("primary"),
        "alternates": taxonomy.get("alternates") or [],
        "website": (row.get("websites") or [None])[0],
        "brand": brand,
        "confidence": round(row.get("confidence") or 0, 3),
    }


def fetch(city: str = "toronto", release: str = DEFAULT_RELEASE) -> list[dict]:
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.fs as fs

    xmin, ymin, xmax, ymax = CITIES[city]
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=proxy)
    dataset = ds.dataset(
        f"{BUCKET}/release/{release}/theme=places/type=place/", filesystem=s3, format="parquet"
    )
    in_city = (
        (pc.field("bbox", "xmin") >= xmin)
        & (pc.field("bbox", "xmax") <= xmax)
        & (pc.field("bbox", "ymin") >= ymin)
        & (pc.field("bbox", "ymax") <= ymax)
    )
    table = dataset.to_table(filter=in_city, columns=COLUMNS)
    records = [r for r in map(to_record, table.to_pylist()) if r]
    records.sort(key=lambda r: r["id"])
    return records


def write_snapshot(records: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # mtime=0 keeps the gzip bytes identical across runs with the same data.
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        for record in records:
            gz.write((json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode())


def read_snapshot(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
