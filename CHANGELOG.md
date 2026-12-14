# Changelog

All notable changes to this project are documented here.

## 2026-12-13

### Added

- `install.sh`: self-contained installer — builds a working directory
  (default `./ipview-home`, gitignored) with a virtualenv containing
  ipview + all dependencies (geoip2, numpy, matplotlib, cartopy) and a
  root/cron-safe `bin/ipview` launcher that pins the interpreter's
  shared-library dir (works with cluster/module Pythons for any user,
  incl. root). Re-runnable (upgrades in place).
- Scheduled regeneration: root cron job `/etc/cron.d/ipview` re-renders
  the `--hosts` pages every 20 min via the installed launcher (root reads
  the 0600 iptables_*_last files directly — no copy step). New `state`
  KV table in ipstorage + fingerprint skip guard (input mtime+size +
  date): unchanged inputs skip re-rendering, at most one re-render/day
  on unchanged inputs (keeps the 6-month TTL refresh alive).
- Period (start–end) filter at the top of the index left column:
  Today / Last week / This month / custom Date range. Applied to the shown
  page via `?from=&to=`: map pages keep only in-range markers (per-IP
  first-seen date embedded as `IP_TS`), table pages hide out-of-range rows
  (`data-ts` per row) with a "showing n of N" note.
- 6-month cache lifetime: `storage.CACHE_TTL_DAYS` — cached geo and org
  entries older than ~6 months are treated as misses and refreshed on the
  next run; the DB stays append-only (new runs add new blocked IPs, nothing
  is deleted, young rows are never overwritten).
- Overview views in `--hosts` mode: **All Attacks** (all.html map +
  all-table.html list — every blocked IP, with a **Node(s)** column naming
  every node that blocked it) and **Cross Attacks** (cross.html +
  cross-table.html — only IPs blocked by 2+ nodes). Both sit at the top of
  the index node list; All Attacks is the default view in the right pane.
- Per-host blocked-IP detail tables (`<host>-table.html`): IP, country,
  city, organisation (street address column removed — not provided by the
  free geolocation sources). Organisation names are fetched with
  one ip-api.com batch (the free tier returns `org`) and cached in the new
  `ip_orgs` ipstorage table (`geoapi.fetch_orgs()`).
- `index.html` reworked into two columns: a narrow left column listing the
  overviews and the nodes (per host: blocked-IP map + IP-table links, with
  IP counts), and a right pane showing the selected page — All Attacks by
  default.
- Per-host map pages: `--hosts` mode (new `ipview/hosts.py`) renders one
  page per `iptables_<host>_last` file into `--web-out` (default
  `/var/www/html/pub/ipview`) plus an `index.html`; every IP marker is
  tagged with ALL hostnames that blocked it (`Hosts:` popup line), and the
  associations are persisted in the new `blocked_ip_hosts` ipstorage table.
  `create_interactive_map` gained a generic `ip_tags` parameter.
- `--hosts-dir` (default `/home/admin/ipTBlogs`) and `--web-out`
  (default `/var/www/html/pub/ipview`) options.
- Local basemap tile cache: `tiles` table in `ipstorage/ipstorage.db`;
  generation-time probe tiles are saved there; new `ipview/tiles.py` local
  tile cache server (`--serve-tiles`, `--tiles-port`, default 8765)
  serves tiles from the DB and stores every tile it fetches — every
  displayed tile is saved locally and repeated viewings don't re-hit the
  remote tile servers. Pages try the local cache first, then the probed
  direct providers.

### Fixed

- MaxMind records with null coordinates (e.g. 207.90.244.21, a SHODAN
  probe IP) leaked `lat/lon = None` into the map data and crashed page
  generation; `GeoIPLookup.get_location` now rejects null-coordinate
  records so such IPs fall through to ip-api.com.
- "Access blocked" basemap error in the interactive maps: OSM serves its
  block placeholder with HTTP 200 (no `tileerror` fires) and CARTO basemaps
  now require an API key (both verified by probing from this network).
  Providers are now probed at generation time — OpenTopoMap serves real
  tiles here and is embedded first (non-commercial, CC-BY-SA, per the OSM
  tile usage policy), OSM kept as a runtime fallback for networks where it
  works; if none work the page degrades to markers-only with a note.
- Tracked map pages re-rendered with the working basemap.

### Added

- `--log` (default `./log/ipview.log`) and `--loglevel` (default `info`)
  CLI options; at `info` level all ip-api.com requests/responses (incl.
  X-Rl/X-Ttl rate-limit headers) and all cache requests/responses are
  logged. Geolocation now resolves: `ipstorage` cache -> MaxMind (if a DB
  is available, e.g. `/usr/share/GeoIP/GeoLite2-City.mmdb`) -> ip-api.com
  fallback (new `ipview/geoapi.py`; responses cached). `ipview/geo.py`
  gains `resolve_locations()`; `storage.py` gains `store_geo_results()`
  plus cache request/response logging.
- OSM tile usage policy compliance for the interactive maps (fixes the
  "App is not following the tile usage policy" tile error): app
  identification + contact in the attribution, descriptive meta tag, and
  a CARTO basemap fallback when OSM tiles are refused.
- Tracked map pages re-rendered with the tile-policy fix (40 markers).
- `ipview/storage.py`: SQLite cache under `ipstorage/ipstorage.db`
  (gitignored, `IPSTORAGE_DB` env override) with `blocked_ips` and
  `geo_cache` tables; renders now read cached geolocation first and only
  query ip-api.com for missing IPs (honoring the X-Rl/X-Ttl rate-limit
  response headers).
- `ipstorage/` folder added (`README.md` tracked, `.db` gitignored).
- Tracked map pages (`ip_map.html`, `ipt-example-map.html`) re-rendered
  from `inputdata/` samples: 40 markers, 40/40 geolocated, provenance
  comment added.
- `inputdata/` folder added to the project as the committed input-data
  location (replaces the former `logdir` symlink, which was removed):
  - `iptables.orig` — base firewall config (no blocked IPs)
  - `iptables_bkp` — backup config incl. a real blocked-IPs DROP block
    (40 entries, kept per the exception rule)
- `.gitignore`: `inputdata/*` ignored except the two committed samples.
- README: `inputdata/` usage examples and an "Input data" section.

### Changed

- `inputdata/*` anonymized per the commit rules: internal CIDRs →
  placeholder ranges (10.100–10.105.x), institution/host names and
  interface names generalized (eth0/eth1/eth2/bond0), counters reset to
  `[0:0]`, host name removed from the backup filename; required
  `ANONYMIZED` comment added to each file; real blocked-IPs kept.
- `system_shield.sh`: leftover "metis" comment generalized.
- CLAUDE.md: project structure updated for `inputdata/`; `logdir`
  references replaced.
- `ipview/collector.py`: docstring example `logdir/*` → `inputdata/*`.
- CLAUDE.md commit rules: **exception added** — real blocked-IP addresses
  (intruder IPs from DROP entries) are **not** anonymized; they stay as-is
  in committed logs, samples and maps.
- CLAUDE.md commit rules: anonymization is now required for **all committed
  files** (real logins, usernames, names, e-mails, phone numbers, real IPs,
  host-specific paths/accounts → neutral placeholders), and every anonymized
  file must carry a comment explaining what was changed.
- `system_shield.sh`: added the required `ANONYMIZED` comment documenting
  the e-mail placeholders (default `EMAIL` and the author contact line).

### Changed (earlier today)

- `system_shield.sh` anonymized and committed: default `EMAIL` is now the
  placeholder `admin@example.com` (override with `-e` / `EMAIL` on live
  systems) and the author e-mail was removed from the header. Removed the
  temporary `.gitignore` exclusion. README and CLAUDE.md notes updated to
  reflect the committed (anonymized) status.

### Added

- `system_shield.sh`: command-line options for the previously hardcoded
  settings — `-d IPBKPDIR` (backup directory), `-e EMAIL`,
  `-t THRESHOLD`, `-i IPTABLES_FILE`, `-h` (help). Environment variables
  `IPBKPDIR`, `EMAIL`, `ATTEMPT_THRH`, `IPTABLES` are honored when the
  matching flag is not given (flag > environment > default).
  Added threshold validation and a root check. Script remains
  **uncommitted** (contains host-specific PII — see CLAUDE.md).
- `.gitignore`: `system_shield.sh` is ignored to enforce the never-commit
  rule (host-specific PII).
- README.md: new `system_shield.sh` section — workflow, usage, options
  table, environment overrides, OS/package/tool dependencies.
- CLAUDE.md: `system_shield.sh` documented in the project structure and in a
  new "Companion script" section (options, dependencies, never-commit rule).
- This `CHANGELOG.md` and `TOKEN_LOG.md` (required by project rules).

### Fixed

- CLAUDE.md: stale project-structure reference `ipt.log` → `ipt-example.log`;
  added `logdir` symlink entry.
