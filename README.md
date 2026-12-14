# ipview

Analyze firewall logs and visualize blocked IP addresses on a world map.

## Installation

```bash
pip3 install -e .
```

Or self-contained (recommended for servers/cluster): `install.sh` builds a
working directory with a virtualenv holding ipview and **all**
dependencies (geoip2, numpy, matplotlib, cartopy) plus a launcher that
works for any user (e.g. root from cron), even with module/cluster
Pythons whose shared libraries are off the default ld path:

```bash
./install.sh [TARGET_DIR] [PYTHON]   # default TARGET_DIR: ./ipview-home
./ipview-home/bin/ipview --hosts ...
```

Re-running `install.sh` upgrades the install in place. The generated tree
(`ipview-home/`) is gitignored; create one per machine.

Or install dependencies manually:

```bash
pip3 install -r requirements.txt
```

## Usage

```bash
# Basic usage (scans ipt-example.log, outputs ip_map.png)
python3 -m ipview -i ipt-example.log

# Generate an interactive HTML map from ipt-example.log
python3 -m ipview -i ipt-example.log --html -o ip_map.html

# Scan the committed input samples in inputdata/
python3 -m ipview -i "inputdata/*" -o map.png

# Generate an interactive HTML map with zoom/pan (uses file modification time as timestamp)
python3 -m ipview -i "inputdata/*" --html -o map.html

# Generate a density heatmap
python3 -m ipview -i "inputdata/*" --heatmap -o heatmap.png

# Verbose mode
python3 -m ipview -i "inputdata/*" -v

# Filter by minimum IP appearance frequency (default: 100)
python3 -m ipview -i "inputdata/*" --min-freq 10

# Point ipview at any other directory of firewall files
python3 -m ipview -i "/path/to/your/firewall/files"

# Logging (defaults: --log ./log/ipview.log, --loglevel info)
python3 -m ipview -i "inputdata/*" --min-freq 1 --html -o map.html --loglevel debug
python3 -m ipview -i "inputdata/*" --min-freq 1 --html -o map.html --log /tmp/ipview.log

# Local basemap tile cache (every displayed tile is saved in ipstorage.db)
python3 -m ipview -i "inputdata/*" --min-freq 1 --html -o map.html --serve-tiles
python3 -m ipview -i "inputdata/*" --min-freq 1 --html -o map.html --serve-tiles --tiles-port 9000

# Per-host pages from iptables_<host>_last files (one page per host, each IP
# tagged with ALL hosts that blocked it), plus an index.html
python3 -m ipview --hosts
python3 -m ipview --hosts --hosts-dir /home/admin/ipTBlogs --web-out /var/www/html/pub/ipview
```

## Input data

`inputdata/` holds the committed input samples (iptables configs):

- `iptables.orig` — base firewall configuration (no blocked IPs)
- `iptables_bkp` — backup configuration including a real blocked-IPs DROP block

Both files are anonymized per the project commit rules (see the `ANONYMIZED`
comment at the top of each file); real blocked-IP addresses are kept as-is per
the stated exception. Other raw firewall files must be anonymized before
being committed.

## IP Frequency Threshold

The `--min-freq` option filters IPs by their appearance frequency in log files. Only IPs appearing at least `min-freq` times will be included in the map. This helps focus on recurring threats rather than one-off attempts.

## Timestamps

When analyzing log directories, timestamps are extracted from the file modification time of each log file, allowing you to track when IPs were first seen over time.

## Per-host pages (`--hosts`)

`--hosts` reads the per-host firewall backups `iptables_<host>_last`
(written by `system_shield.sh`) from `--hosts-dir` (default
`/home/admin/ipTBlogs`) and writes one interactive map page per host into
`--web-out` (default `/var/www/html/pub/ipview`), plus an `index.html`.

Every marker popup carries a **Hosts** tag — the list of ALL hostnames that
blocked that IP, so an IP blocked on several hosts shows every one of them
on every page. These host tags are also persisted in the `blocked_ip_hosts`
table of the ipstorage database.

Each host also gets a detail table (`<host>-table.html`) with columns
**IP, Country, City, Organisation**. Organisation is the AS/organisation
name from ip-api.com (free tier returns `org`; fetched in one batch call,
cached in the `ip_orgs` ipstorage table).

## Period filter (start–end)

At the top of the index left column is a **Period** dropdown: **All time**
(default), **Today**, **Last week**, **This month**, or a custom **Date
range** (start/end date pickers). Selecting a period re-shows the current
page with a `?from=YYYY-MM-DD&to=YYYY-MM-DD` filter: map pages keep only
the markers whose first-seen date is in range (title shows "n of N in
range"), and table pages hide the out-of-range rows (footer shows
"showing n of N IP(s)"). The first-seen date per IP is the earliest input
file mtime among the nodes that blocked it.

## Cache lifetime

Cached geolocation and organisation entries are valid for **6 months**
(`storage.CACHE_TTL_DAYS`); older entries are treated as cache misses and
re-fetched on the next run (then the row is refreshed). The database is
append-only: every new run ADDS newly blocked IPs; nothing is ever deleted,
and rows younger than 6 months are never overwritten.

## Overview views

Two overview views sit above the node list:

- **All Attacks** (the default view) — every blocked IP on one map and in
  one list; the list has an extra **Node(s)** column naming every node
  that blocked the IP.
- **Cross Attacks** — only the IPs blocked by at least two nodes, on one
  map and in one list (same **Node(s)** column).

`index.html` is a two-column page: the narrow left column lists the
overviews (Attacks) and the nodes (per host: blocked-IP map + IP table
link, with blocked-IP counts); the right column shows the selected page —
All Attacks by default.

Notes: DROP entries without an IP (e.g. icmp drops) are ignored; IPs without
a geolocation are reported in the log and skipped from map pages; the input
files may be root-owned 0600 — run as root (see install.sh) or copy them to
a readable directory and point `--hosts-dir` there.

## Scheduled regeneration (cron)

For frequent runs a skip guard avoids useless re-renders: the fingerprint
(input files' mtime+size, plus the current date) is stored in the ipstorage
`state` table, and a run whose fingerprint is unchanged exits without
rendering — so the ~6-month geo/org cache refresh still happens (at most one
re-render per day on unchanged inputs) while new/changed inputs re-render
immediately. Installed example (root, every 20 min, `/etc/cron.d/ipview`):

```
*/20 * * * * root cd <repo> && <repo>/ipview-home/bin/ipview --hosts --hosts-dir /home/admin/ipTBlogs --web-out /var/www/html/pub/ipview >> <repo>/log/cron.log 2>&1
```

## Geolocation

Lookups resolve in this order:

1. **Local cache** — `ipstorage/ipstorage.db` (see `ipstorage/README.md`)
2. **MaxMind GeoLite2 City** — if a database is available. Set the path
   via `--geo-db` or `GEOIP_DB_PATH` (e.g.
   `/usr/share/GeoIP/GeoLite2-City.mmdb`); download from
   https://dev.maxmind.com/geoip/geolite2-free-geolocation-data
3. **ip-api.com** — free batch fallback (45 requests/min; a batch of up
   to 100 IPs counts as one request; X-Rl/X-Ttl headers honored).
   Responses are cached locally.

### Logging

`--log` (default `./log/ipview.log`) and `--loglevel`
(`debug|info|warning|error`, default `info`). At the `info` level the log
records **all ip-api.com requests/responses** (including the X-Rl/X-Ttl
rate-limit headers) and **all cache requests/responses**.

### Map tiles

Basemap providers are **probed at page-generation time** and only the ones
that actually serve real tiles from the current network are embedded —
needed because OSM serves its "Access blocked" placeholder image with
HTTP 200, which triggers no client-side error. Per the
[OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/),
only providers that allow this usage are used, with proper attribution and
an identifiable app (with contact) in the attribution bar. Current
candidates: **OpenTopoMap** (non-commercial, CC-BY-SA; works on this
cluster) and **OpenStreetMap** standard tiles (work on many home
networks; refused on this cluster). If a provider fails at runtime the
next one is tried; if none are reachable the page still shows all
markers/popups without a basemap. The attribution contact defaults to the
`admin@example.com` placeholder (per the project anonymization rules);
pass your own contact when generating pages for others.

**Local tile cache:** pages load tiles through the local ipview tile cache
server first (`--serve-tiles` runs it after generating the map; default
port 8765, `--tiles-port` to change). The server serves tiles from the
`tiles` table in `ipstorage/ipstorage.db` and stores any tile it has to
fetch — so **every displayed tile is saved in the local database** and
repeated viewings don't re-hit the remote tile servers. Probe tiles are
saved the same way at generation time. If the server isn't running, the
page falls back to the direct providers.

## system_shield.sh — iptables intruder blocker

A companion operational script that works with DenyHosts: it reads the SSH
intruders DenyHosts has listed in `/etc/hosts.deny` and adds `iptables` DROP
rules for them. ipview can then map the resulting blocked IPs: copy the
config into `inputdata/` (anonymized — see the Input data section) and run
`python3 -m ipview -i "inputdata/*"`.

> The committed copy is **anonymized**: the default alert e-mail is
> `admin@example.com` and the author e-mail is omitted. On a live system, pass
> the real recipient with `-e ADDR` (or the `EMAIL` environment variable).
> Do not re-introduce real e-mails into the committed version.

### How it works

1. Backs up the current iptables config to `$IPBKPDIR`
   (`iptables_<host>_bkp`, `iptables_<host>_last`).
2. Extracts intruder IPs from the `sshd:` / `Deny` lines of `/etc/hosts.deny`.
3. Splices `-A RH-Firewall-1-INPUT -s <ip> -j DROP` rules into the base config
   (`/etc/sysconfig/iptables.<host>.orig`) right before the
   `default-acesss-rules` signature line.
4. Validates the result with `iptables-restore --test` **before** applying.
5. Restarts the `iptables` service; on failure the previous config is kept
   and a critical e-mail is sent.
6. E-mails the admin when the number of blocked attackers reaches the
   threshold.

### Usage

```bash
# defaults: backups in /home/admin/ipTBlogs
sudo ./system_shield.sh

# custom backup directory (IPBKPDIR)
sudo ./system_shield.sh -d /path/to/backups

# all options
sudo ./system_shield.sh -d /var/lib/ipt-bkp -e admin@example.com -t 500 -i /etc/sysconfig/iptables

# help
sudo ./system_shield.sh -h
```

| Option | Sets | Default |
|--------|------|---------|
| `-d DIR` | `IPBKPDIR` — where iptables backups are stored | `/home/admin/ipTBlogs` |
| `-e ADDR` | `EMAIL` — alert recipient | `admin@example.com` (placeholder) |
| `-t NUM` | `ATTEMPT_THRH` — alert threshold (new attackers) | `500` |
| `-i FILE` | `IPTABLES` — config file to update | `/etc/sysconfig/iptables` |
| `-h` | show help | |

Environment variables `IPBKPDIR`, `EMAIL`, `ATTEMPT_THRH` and `IPTABLES` are
honored when the matching flag is not given (flag > environment > default).

### Requirements / dependencies

- **OS**: RHEL/CentOS — uses `/etc/sysconfig/iptables` and `service iptables`
  (on systemd hosts, replace `service iptables restart` with
  `systemctl restart iptables`)
- **Runs as**: root (modifies the firewall)
- **Packages**: `iptables` (provides `iptables-restore --test`), `mailx`
  (alert e-mails)
- **Tools**: bash, coreutils, grep, awk, sed, sort, uniq, wc, head, tail
- **Input**:
  - `/etc/hosts.deny` with `sshd: <ip>` entries written by DenyHosts
  - `/etc/sysconfig/iptables.<host>.orig` base config containing the
    `default-acesss-rules` signature line
