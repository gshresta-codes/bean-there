"""Ingest CLI.

    python -m ingest                 # load data/toronto.jsonl.gz into Postgres
    python -m ingest --refresh       # re-download from Overture first, then load
    python -m ingest --refresh --no-load   # only rewrite the snapshot file
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path

from . import overture

log = logging.getLogger("ingest")


def connect(url: str, attempts: int = 30):
    import psycopg

    for i in range(attempts):
        try:
            return psycopg.connect(url)
        except psycopg.OperationalError:
            if i == attempts - 1:
                raise
            log.info("waiting for database (%d/%d)", i + 1, attempts)
            time.sleep(2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingest")
    parser.add_argument("--city", default="toronto", choices=sorted(overture.CITIES))
    parser.add_argument("--snapshot", type=Path, help="snapshot path (default: $DATA_DIR/<city>.jsonl.gz)")
    parser.add_argument("--refresh", action="store_true", help="download fresh data from Overture")
    parser.add_argument("--release", default=overture.DEFAULT_RELEASE)
    parser.add_argument("--no-load", action="store_true", help="skip loading into Postgres")
    parser.add_argument("--force", action="store_true", help="reload even if this snapshot is loaded")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    snapshot = args.snapshot or Path(os.environ.get("DATA_DIR", "data")) / f"{args.city}.jsonl.gz"

    if args.refresh:
        log.info("fetching %s from Overture release %s", args.city, args.release)
        records = overture.fetch(args.city, args.release)
        overture.write_snapshot(records, snapshot)
        log.info("wrote %d places to %s", len(records), snapshot)

    if args.no_load:
        return 0

    from .load import load, sha256

    records = overture.read_snapshot(snapshot)
    with connect(os.environ["DATABASE_URL"]) as conn:
        result = load(conn, records, sha256(snapshot), force=args.force)
    log.info("cafes=%(cafes)d activities=%(activities)d skipped=%(skipped)s", result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
