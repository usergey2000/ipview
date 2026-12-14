"""Local SQLite cache for blocked IPs and geolocation responses.

Database location: $IPSTORAGE_DB or ./ipstorage/ipstorage.db (created on
first use). Caching keeps repeated runs free of geolocation API calls
and their per-minute rate limits. All cache requests and responses are
logged at INFO level.

Lifetime: cached entries (geo, org) are valid for 6 months
(CACHE_TTL_DAYS); older entries are treated as misses and re-fetched on
the next run (the stored row is then refreshed). The database is
append-only: every new run ADDS newly blocked IPs, and no run deletes
or overwrites rows younger than the TTL.
"""

import json
import logging
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional

log = logging.getLogger("ipview.storage")

CACHE_TTL_DAYS = 183  # ~6 months: entries older than this are refreshed


def _ttl_cutoff() -> str:
    """ISO timestamp marking the start of the valid (non-stale) window."""
    return (datetime.now() - timedelta(days=CACHE_TTL_DAYS)).isoformat(timespec="seconds")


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
        CREATE TABLE IF NOT EXISTS ip_orgs (
            ip         TEXT PRIMARY KEY,
            org        TEXT NOT NULL,
            fetched_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS blocked_ip_hosts (
            ip   TEXT NOT NULL,
            host TEXT NOT NULL,
            PRIMARY KEY (ip, host)
        );
        CREATE TABLE IF NOT EXISTS state (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tiles (
            provider   TEXT NOT NULL,
            z          INTEGER NOT NULL,
            x          INTEGER NOT NULL,
            y          INTEGER NOT NULL,
            png        BLOB NOT NULL,
            source     TEXT,
            fetched_at TEXT NOT NULL,
            PRIMARY KEY (provider, z, x, y)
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
    log.info("cache REQUEST: upsert %d blocked IP(s) [source=%s]", len(ips), source)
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
    log.info("cache RESPONSE: stored %d blocked IP(s)", len(rows))
    return len(rows)


def cached_geo(conn: sqlite3.Connection, ips: List[str]) -> Dict[str, Dict]:
    """Return cached geolocation for the given IPs (lat/lon required).

    Entries older than CACHE_TTL_DAYS (~6 months) are treated as misses
    and refreshed on the next lookup.
    """
    ip_list = list(ips)
    log.info("cache REQUEST: geo lookup for %d IP(s) [ttl=%dd]", len(ip_list), CACHE_TTL_DAYS)
    if not ip_list:
        log.info("cache RESPONSE: 0 IP(s) to look up")
        return {}
    placeholders = ",".join("?" * len(ip_list))
    rows = conn.execute(
        f"SELECT ip, country, city, lat, lon, provider "
        f"FROM geo_cache WHERE ip IN ({placeholders}) AND fetched_at >= ?",
        [*ip_list, _ttl_cutoff()],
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
    log.info("cache RESPONSE: %d cached, %d missing", len(out), len(ip_list) - len(out))
    log.debug("  cached: %s", sorted(out))
    log.debug("  missing: %s", sorted(set(ip_list) - set(out)))
    return out


def store_geo_results(
    conn: sqlite3.Connection,
    entries: List[Dict],
    provider: str,
) -> int:
    """Store normalized geolocation results.

    entries: list of dicts with ip, lat, lon and optional country, city,
    raw (the full provider response, stored as JSON).
    """
    log.info("cache REQUEST: store %d geolocation result(s) [provider=%s]", len(entries), provider)
    now = datetime.now().isoformat(timespec="seconds")
    rows = []
    for e in entries:
        ip = e.get("ip")
        if not ip or e.get("lat") is None or e.get("lon") is None:
            continue
        rows.append(
            (
                ip,
                e.get("country"),
                e.get("city"),
                e["lat"],
                e["lon"],
                provider,
                json.dumps(e.get("raw") or e),
                now,
            )
        )
    if not rows:
        log.info("cache RESPONSE: stored 0 geolocation result(s)")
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
    log.info("cache RESPONSE: stored %d geolocation result(s)", len(rows))
    return len(rows)


def get_orgs(conn: sqlite3.Connection, ips: List[str]) -> Dict[str, str]:
    """Return cached org/AS names for the given IPs (ip -> org).

    Entries older than CACHE_TTL_DAYS (~6 months) are treated as misses
    and refreshed on the next lookup.
    """
    ip_list = list(ips)
    log.info("cache REQUEST: org lookup for %d IP(s) [ttl=%dd]", len(ip_list), CACHE_TTL_DAYS)
    if not ip_list:
        return {}
    placeholders = ",".join("?" * len(ip_list))
    rows = conn.execute(
        f"SELECT ip, org FROM ip_orgs WHERE ip IN ({placeholders}) AND fetched_at >= ?",
        [*ip_list, _ttl_cutoff()],
    ).fetchall()
    out = {ip: org for ip, org in rows if org}
    log.info("cache RESPONSE: orgs for %d IP(s), %d missing", len(out), len(ip_list) - len(out))
    return out


def save_orgs(conn: sqlite3.Connection, mapping: Dict[str, str]) -> int:
    """Store org/AS names per IP."""
    log.info("cache REQUEST: store orgs for %d IP(s)", len(mapping))
    now = datetime.now().isoformat(timespec="seconds")
    conn.executemany(
        """
        INSERT INTO ip_orgs (ip, org, fetched_at) VALUES (?, ?, ?)
        ON CONFLICT(ip) DO UPDATE SET
            org        = excluded.org,
            fetched_at = excluded.fetched_at
        """,
        [(ip, org, now) for ip, org in mapping.items() if org],
    )
    conn.commit()
    log.info("cache RESPONSE: stored orgs for %d IP(s)", len(mapping))
    return len(mapping)


def tag_blocked_hosts(
    conn: sqlite3.Connection,
    mapping: Dict[str, List[str]],
) -> int:
    """Persist IP -> host associations (every host that blocked the IP)."""
    pairs = [(ip, host) for ip, hosts in mapping.items() for host in hosts]
    log.info("cache REQUEST: tag %d IP(s) with hostnames (%d pairs)", len(mapping), len(pairs))
    conn.executemany(
        "INSERT OR IGNORE INTO blocked_ip_hosts (ip, host) VALUES (?, ?)",
        pairs,
    )
    conn.commit()
    log.info("cache RESPONSE: tagged %d IP(s)", len(mapping))
    return len(pairs)


def hosts_for_ips(conn: sqlite3.Connection, ips: List[str]) -> Dict[str, List[str]]:
    """Return the stored hostnames for the given IPs."""
    ip_list = list(ips)
    log.info("cache REQUEST: hosts for %d IP(s)", len(ip_list))
    if not ip_list:
        return {}
    placeholders = ",".join("?" * len(ip_list))
    rows = conn.execute(
        f"SELECT ip, host FROM blocked_ip_hosts WHERE ip IN ({placeholders}) ORDER BY ip, host",
        ip_list,
    ).fetchall()
    out: Dict[str, List[str]] = {}
    for ip, host in rows:
        out.setdefault(ip, []).append(host)
    log.info("cache RESPONSE: hosts for %d IP(s)", len(out))
    return out


def get_state(conn: sqlite3.Connection, key: str) -> Optional[str]:
    """Return a stored state value (KV store), or None if absent."""
    log.info("cache REQUEST: state[%s]", key)
    row = conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
    log.info("cache RESPONSE: state[%s] %s", key, "hit" if row else "miss")
    return row[0] if row else None


def set_state(conn: sqlite3.Connection, key: str, value: str) -> None:
    """Store a state value (KV store)."""
    log.info("cache REQUEST: set state[%s] (%d chars)", key, len(value))
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO state (key, value, updated_at) VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value      = excluded.value,
            updated_at = excluded.updated_at
        """,
        (key, value, now),
    )
    conn.commit()
    log.info("cache RESPONSE: state[%s] stored", key)


def save_tile(
    conn: sqlite3.Connection,
    provider: str,
    z: int,
    x: int,
    y: int,
    png: bytes,
    source: str,
) -> bool:
    """Store a basemap tile (PNG bytes) in the local cache."""
    log.info(
        "cache REQUEST: store tile %d/%d/%d (%d bytes) [provider=%s]",
        z, x, y, len(png), provider,
    )
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO tiles (provider, z, x, y, png, source, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(provider, z, x, y) DO UPDATE SET
            png        = excluded.png,
            source     = excluded.source,
            fetched_at = excluded.fetched_at
        """,
        (provider, z, x, y, png, source, now),
    )
    conn.commit()
    log.info("cache RESPONSE: stored tile %d/%d/%d [provider=%s]", z, x, y, provider)
    return True


def get_tile(
    conn: sqlite3.Connection,
    provider: str,
    z: int,
    x: int,
    y: int,
) -> bytes | None:
    """Return a cached basemap tile (PNG bytes), or None on a miss."""
    log.info("cache REQUEST: tile %d/%d/%d [provider=%s]", z, x, y, provider)
    row = conn.execute(
        "SELECT png FROM tiles WHERE provider = ? AND z = ? AND x = ? AND y = ?",
        (provider, z, x, y),
    ).fetchone()
    if row is None:
        log.info("cache RESPONSE: tile %d/%d/%d miss [provider=%s]", z, x, y, provider)
        return None
    log.info("cache RESPONSE: tile %d/%d/%d hit (%d bytes) [provider=%s]", z, x, y, len(row[0]), provider)
    return row[0]


def cache_geo_responses(
    conn: sqlite3.Connection,
    responses: List[Dict],
    provider: str = "ip-api.com",
) -> int:
    """Store ip-api.com responses (only successful, located entries)."""
    entries = []
    for r in responses:
        ip = r.get("query")
        if not ip or r.get("status") != "success" or r.get("lat") is None:
            continue
        entries.append(
            {
                "ip": ip,
                "country": r.get("country"),
                "city": r.get("city"),
                "lat": r["lat"],
                "lon": r["lon"],
                "raw": r,
            }
        )
    return store_geo_results(conn, entries, provider)
