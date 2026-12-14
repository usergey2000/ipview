# ipstorage

Local cache (SQLite) for ipview runs.

- `ipstorage.db` — the database (gitignored, regeneratable):
  - `blocked_ips` — blocked IPs seen in input files (source, first seen,
    count)
  - `blocked_ip_hosts` — which hosts blocked which IP (ip, host pair),
    filled in `--hosts` mode; the page "Hosts" tags show ALL hosts that
    blocked an IP
  - `state` — small KV store; holds the hosts-render fingerprint
    (input files' mtime+size + date) so frequent cron runs skip
    unchanged inputs
  - `geo_cache` — geolocation responses keyed by IP (provider, raw JSON,
    fetch time)
  - `ip_orgs` — organisation/AS name per IP (ip-api.com `org` field;
    fetched in one batch call in `--hosts` mode)
  - `tiles` — basemap tile images (provider, z/x/y, PNG blob, source URL,
    fetch time); filled by the generation-time probe and by the local
    tile cache server (`ipview/tiles.py`, `--serve-tiles`)

The cache makes repeated renders free of geolocation API calls (and their
per-minute rate limits). Delete the `.db` file to start fresh; override the
location with the `IPSTORAGE_DB` environment variable.

Lifetime: `geo_cache`/`ip_orgs` rows older than ~6 months
(`storage.CACHE_TTL_DAYS`) are treated as misses and refreshed on the next
run. The DB is append-only — new runs add newly blocked IPs; nothing is
deleted and young rows are never overwritten.
