"""Local SQLite cache for blocked IPs and geolocation responses.

Database location: $IPSTORAGE_DB or ./ipstorage/ipstorage.db (created on
first use). Caching keeps repeated renders free of geolocation API calls
and their per-minute rate limits.
"""

import json
import os
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional


def default_db_path() -> str:
    """Return the database path ($IPSTORAGE_DB or ipstorage/ipstorage.db)."""
    return os.environ.get("IPSTORAGE_DB", "ipstorage/ipstorage.db")


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS blocked_ips (
            ip         TEXT PRIMARY KEY,
            source     TEXT NOT NULL,
            first_seen TEXT,
            count      INTEGER NOT NULL DEFAULT 1,
            added_at   TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS geo_cache (
            ip         TEXT PRIMARY KEY,
            country    TEXT,
            city       TEXT,
            lat        REAL,
            lon        REAL,
            provider   TEXT NOT NULL,
            raw_json   TEXT,
            fetched_at TEXT NOT NULL
        );
        """
    )
    conn.commit()


def connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Open (and initialize) the cache database."""
    path = db_path or default_db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path)
    _ensure_schema(conn)
    return conn


def upsert_blocked_ips(
    conn: sqlite3.Connection,
    ips: List[str],
    source: str,
    first_seen: Optional[Dict[str, datetime]] = None,
    count: int = 1,
) -> int:
    """Record blocked IPs (keeps the earliest first_seen per IP)."""
    now = datetime.now().isoformat(timespec="seconds")
    rows = []
    for ip in ips:
        seen = None
        if first_seen and ip in first_seen:
            seen = first_seen[ip].isoformat(timespec="seconds")
        rows.append((ip, source, seen, count, now))
    conn.executemany(
        """
        INSERT INTO blocked_ips (ip, source, first_seen, count, added_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(ip) DO UPDATE SET
            first_seen = MIN(blocked_ips.first_seen, excluded.first_seen),
            count      = MAX(blocked_ips.count, excluded.count)
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def cached_geo(conn: sqlite3.Connection, ips: List[str]) -> Dict[str, Dict]:
    """Return cached geolocation for the given IPs (lat/lon required)."""
    if not ips:
        return {}
    placeholders = ",".join("?" * len(ips))
    rows = conn.execute(
        f"SELECT ip, country, city, lat, lon, provider "
        f"FROM geo_cache WHERE ip IN ({placeholders})",
        list(ips),
    ).fetchall()
    out: Dict[str, Dict] = {}
    for ip, country, city, lat, lon, provider in rows:
        if lat is None or lon is None:
            continue
        d: Dict = {"lat": lat, "lon": lon, "provider": provider}
        if country:
            d["country"] = country
        if city:
            d["city"] = city
        out[ip] = d
    return out


def cache_geo_responses(
    conn: sqlite3.Connection,
    responses: List[Dict],
    provider: str = "ip-api.com",
) -> int:
    """Store geolocation API responses (only successful, located entries)."""
    now = datetime.now().isoformat(timespec="seconds")
    rows = []
    for r in responses:
        ip = r.get("query")
        if not ip or r.get("status") != "success" or r.get("lat") is None:
            continue
        rows.append(
            (
                ip,
                r.get("country"),
                r.get("city"),
                r["lat"],
                r["lon"],
                provider,
                json.dumps(r),
                now,
            )
        )
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT INTO geo_cache
            (ip, country, city, lat, lon, provider, raw_json, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(ip) DO UPDATE SET
            country    = excluded.country,
            city       = excluded.city,
            lat        = excluded.lat,
            lon        = excluded.lon,
            provider   = excluded.provider,
            raw_json   = excluded.raw_json,
            fetched_at = excluded.fetched_at
        """,
        rows,
    )
    conn.commit()
    return len(rows)
