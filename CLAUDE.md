# ipview

Analyze firewall logs and visualize blocked IP addresses on a world map.

## Features

- Parse firewall logs (iptables, syslog format)
- Extract IPs from DROP entries
- Geolocate IPs using MaxMind GeoIP
- Generate PNG maps with cartopy
- Create interactive HTML maps with Leaflet.js

## Installation

```bash
pip3 install -e .
```

## Usage

```bash
# Basic usage
python3 -m ipview

# With verbose output
python3 -m ipview --verbose

# Generate HTML map
python3 -m ipview --html -o map.html
```

## Project Structure

```
ipview/
├── ipview/            # Python package
│   ├── __init__.py
│   ├── collector.py   # Parse DROP entries from log files
│   ├── geo.py         # Geolocation: cache -> MaxMind -> ip-api.com
│   ├── geoapi.py      # ip-api.com provider (rate-limit backoff, logging)
│   ├── map.py         # Generate PNG/HTML maps + basemap tile probing
│   ├── storage.py     # ipstorage SQLite cache (IPs, geo responses, tiles, host tags)
│   ├── hosts.py       # All/Cross-attack + per-host map/table pages from iptables_<host>_last
│   ├── tiles.py       # Local tile cache server (serves/fills the DB)
│   └── main.py        # CLI entry point
├── ipt-example.log    # Sample iptables config (not actual log data)
├── system_shield.sh   # Operational iptables intruder blocker (committed anonymized)
├── inputdata/         # Committed input samples (anonymized, real blocked-IPs kept)
│   ├── iptables.orig  # Base firewall config (no blocked IPs)
│   └── iptables_bkp   # Backup config incl. real blocked-IPs DROP block
├── ipstorage/         # Local SQLite cache (db gitignored; see its README)
│   └── ipstorage.db   # blocked_ips + geo_cache tables (regeneratable)
├── requirements.txt   # Python dependencies
└── pyproject.toml     # Package configuration
```

## Companion script: system_shield.sh

Operational bash script (DenyHosts wrapper): extracts SSH intruders from
`/etc/hosts.deny` and adds iptables DROP rules for them, with backup +
`iptables-restore --test` validation before applying.

- **Committed in anonymized form** — see the `ANONYMIZED` comment at the top
  of the file, which documents exactly what was replaced. Do not
  re-introduce real e-mails, logins, names or other sensitive values into the
  committed version; local working copies may carry site-specific values.
- Options: `-d IPBKPDIR` (backup dir, default `/home/admin/ipTBlogs`),
  `-e EMAIL`, `-t THRESHOLD` (default 500), `-i IPTABLES_FILE`, `-h`.
  Env vars `IPBKPDIR`, `EMAIL`, `ATTEMPT_THRH`, `IPTABLES` are honored when
  the matching flag is not given.
- Dependencies: bash, coreutils, grep/awk/sed/sort/uniq, `iptables`
  (`iptables-restore --test`), `mailx`, `service iptables` (RHEL/CentOS),
  root privileges, DenyHosts-populated `/etc/hosts.deny`, and a base config
  `/etc/sysconfig/iptables.<host>.orig` containing the `default-acesss-rules`
  signature.
- ipview consumes the results: configs are copied into `inputdata/`
  (anonymized) and mapped with `python3 -m ipview -i "inputdata/*"`.

## Key Architecture

## Commands

### Command-line options

`python3 -m ipview`: `-i/--input` (glob, default `*.log`), `-o/--output`,
`--html`, `--heatmap`, `--geo-db`, `--verbose/-v`, `--start-date` /
`--end-date` (MM-DD-YYYY), `--min-freq` (default 100), `--log` (default
`./log/ipview.log`), `--loglevel` (default `info`;
debug|info|warning|error), `--serve-tiles`, `--tiles-port` (default 8765),
`--hosts`, `--hosts-dir` (default `/home/admin/ipTBlogs`), `--web-out`
(default `/var/www/html/pub/ipview`). `--hosts` renders overview pages
(All Attacks = all blocked IPs; Cross Attacks = blocked by 2+ nodes — each
a map + a list with a Node(s) column) and one map page + one IP detail
table (IP/country/city/org) per `iptables_<host>_last` file; every IP
marker is tagged with ALL hosts that blocked it (persisted in the
`blocked_ip_hosts` ipstorage table); org names cached in `ip_orgs`
(fetched via `geoapi.fetch_orgs()`, one ip-api.com batch). `index.html`
is two-column: overviews + node list (map + list links) on the left,
selected page on the right (All Attacks by default); a Period dropdown at
the top of the left column (today / last week / month / date range)
filters the shown page via ?from=&to= (map markers + table rows by
first-seen date). Cache lifetime: geo/org entries expire after
`storage.CACHE_TTL_DAYS` (~6 months) and are refreshed on the next run;
the DB is append-only (new runs add new blocked IPs, nothing deleted,
young rows never overwritten). A `state` KV table holds the hosts-render
fingerprint (input mtime+size + date) — runs with an unchanged fingerprint
skip re-rendering (cron-safe; at most one re-render/day on unchanged
inputs). `install.sh` builds a self-contained working dir
(default `./ipview-home`, gitignored): venv with all deps + a root/cron-safe
`bin/ipview` launcher (pins the interpreter's LIBDIR for cluster/module
Pythons). A root cron job in `/etc/cron.d/ipview` re-renders the
`--hosts` pages every 20 min (root can read the 0600 iptables_*_last files
directly). Note:
`/home/admin/ipTBlogs` and `/var/www/html` are root-owned — read via a
local copy / sudo, and writing to the web dir needs the pre-created
serguei-owned `ipview` subdirectory (or sudo). At `info` level the log records all ip-api.com
and cache requests/responses. Geolocation order: `ipstorage` cache ->
MaxMind (if a DB is available) -> ip-api.com fallback (responses cached).
Map tiles: providers are probed at generation time (OSM serves its
"Access blocked" placeholder with HTTP 200, so client-side tileerror
fallbacks alone are insufficient); only providers that allow this usage
per the OSM tile usage policy are embedded (OpenTopoMap, then OSM), with
attribution + app contact, and a runtime fallback chain.

## Configuration

## Log filenames

All gitignored / **never committed** — except the committed samples in
`inputdata/` (`iptables.orig`, `iptables_bkp`), which are anonymized per the
Development Rules (real blocked-IPs kept per the exception). Any other raw
firewall files dropped into `inputdata/` must be anonymized before commit.

## Important

- **Do not commit test folders**
- **Do not commit log folders**

## Development Rules

- Document all notable changes and git commits in `CHANGELOG.md`
- **Anonymize all sensitive information in ALL committed files** — never
  commit real logins, usernames, real names, e-mails, phone numbers, or
  host-specific paths/accounts. Replace them with neutral placeholders
  (e.g. `admin@example.com`, `admin`).
  **Exception: do NOT anonymize real blocked-IP addresses** (intruder IPs
  from blocked/DROP entries) — they are the core data of this project and
  stay as-is in committed logs, samples and maps.
- **Every anonymized file must carry a comment** explaining what was changed:
  which values were replaced with placeholders and why (reference this rule)
- **Do not deploy**. Deployment is the user's action; only do it when the user explicitly instructs it for a specific change

## Testing

- Test outputs / reports are committed only after anonymization per the
  Development Rules above (the required per-file comment included)

## Working with Claude Code

- Don't pester the user. Never ask for confirmation on technical actions. The user provides the specifications and expects a result.
- Creating files, running tests, making commits, refactoring, choosing an approach—all of these are your decisions. Deploying to production is not (see Development Rules).
- Commit incrementally: generator/fix commits separately from fresh pipeline renders of the tracked output pages.

## Token & Activity Tracking
- After completing any major task, append a timestamped entry to `TOKEN_LOG.md` summarizing the model used, files modified, approximate prompt/output size, and remaining follow-up steps
- Note: Do not fabricate exact API token counts unless reading them from CLI JSON output or `/cost`.