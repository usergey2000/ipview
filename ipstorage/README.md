# ipstorage

Local cache (SQLite) for ipview runs.

- `ipstorage.db` — the database (gitignored, regeneratable):
  - `blocked_ips` — blocked IPs seen in input files (source, first seen,
    count)
  - `geo_cache` — geolocation responses keyed by IP (provider, raw JSON,
    fetch time)

The cache makes repeated renders free of geolocation API calls (and their
per-minute rate limits). Delete the `.db` file to start fresh; override the
location with the `IPSTORAGE_DB` environment variable.
