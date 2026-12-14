# Token & Activity Log

Timestamped entries for major tasks. Sizes are rough estimates, not from
CLI JSON output or `/cost`.

## 2026-12-13 13:45 — system_shield.sh options + docs

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: inspect `system_shield.sh`; add options to specify `IPBKPDIR`
  (plus `-e`, `-t`, `-i`, `-h`, env-var overrides, validation, root check);
  analyze dependencies; update README.md and CLAUDE.md.
- **Files modified**: `system_shield.sh` (untracked), `README.md`,
  `CLAUDE.md`
- **Files created**: `CHANGELOG.md`, `TOKEN_LOG.md`
- **Approx. size**: ~10k input tokens (script, docs, env checks read),
  ~7k output tokens (rewritten script + docs). Estimates only.
- **Follow-ups**: none blocking. Optional: consider committing an
  anonymized copy of the script; consider a systemd timer unit for
  scheduled runs; `service iptables` → `systemctl` note for newer RHEL.

## 2026-12-13 14:10 — anonymize + commit system_shield.sh

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: anonymize e-mail lines in `system_shield.sh` (default `EMAIL`
  → `admin@example.com`, author e-mail removed) and commit the script.
- **Files modified**: `system_shield.sh`, `.gitignore` (exclusion
  removed), `README.md`, `CLAUDE.md`, `CHANGELOG.md`, this file.
- **Approx. size**: ~4k input tokens, ~3k output tokens. Estimates only.
- **Follow-ups**: live deployments must pass `-e` / `EMAIL` with the real
  recipient since the committed default is a placeholder.

## 2026-12-13 14:35 — anonymization commit rules + per-file comment

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: extend CLAUDE.md commit rules (anonymize all sensitive info in
  ALL committed files; every anonymized file must carry a comment
  explaining the change); added the required comment to
  `system_shield.sh`.
- **Files modified**: `CLAUDE.md`, `system_shield.sh`, `CHANGELOG.md`,
  this file.
- **Approx. size**: ~3k input tokens, ~3k output tokens. Estimates only.
- **Follow-ups**: none — real blocked-IPs are kept per the exception added
  to the commit rules the same day (see entry below).

## 2026-12-13 15:05 — commit-rule exception for blocked-IPs

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: add exception to CLAUDE.md commit rules — do not anonymize real
  blocked-IP addresses.
- **Files modified**: `CLAUDE.md`, `CHANGELOG.md`, this file.
- **Approx. size**: ~2k input tokens, ~1.5k output tokens. Estimates only.
- **Follow-ups**: none.

## 2026-12-13 14:40 — add inputdata/, anonymize its samples

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: add the `inputdata/` folder to the project (replacing the
  deleted `logdir` symlink) and anonymize `inputdata/*` per the commit
  rules (placeholder CIDRs 10.100–10.105.x, generic interface/network
  names, counters [0:0], host name out of the filename; real blocked-IPs
  kept; ANONYMIZED comment per file). Docs, .gitignore and a docstring
  example updated.
- **Files modified**: `inputdata/iptables.orig`, `inputdata/iptables_bkp`
  (renamed from iptables_metis_bkp), `README.md`, `CLAUDE.md`,
  `.gitignore`, `ipview/collector.py`, `system_shield.sh`,
  `CHANGELOG.md`, this file; removed tracked `logdir` symlink.
- **Verification**: collector parses exactly the 40 blocked IPs from
  `inputdata/*`, no placeholder leakage; PII grep clean.
- **Approx. size**: ~20k input tokens, ~10k output tokens. Estimates only.
- **Follow-ups**: (done next) re-render tracked map pages.

## 2026-12-13 15:25 — re-render tracked maps + ipstorage cache

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: re-render tracked map pages from `inputdata/*` as a separate
  commit; cache blocked IPs + ip-api.com responses in a local SQLite
  database under `ipstorage/`; respect ip-api.com rate limits via
  X-Rl/X-Ttl response headers.
- **Files modified**: `ipview/storage.py` (new), `ipstorage/README.md`
  (new), `.gitignore`, `CLAUDE.md`, `ip_map.html` +
  `ipt-example-map.html` (re-rendered, 40 markers), `CHANGELOG.md`,
  this file.
- **Verification**: render #1 → 40/40 geolocated with one batched API
  call (X-Rl=14, X-Ttl=60); render #2 → 40 cache hits, 0 API calls; DB
  holds 40 `blocked_ips` + 40 `geo_cache` rows; both pages identical.
- **Approx. size**: ~15k input tokens, ~8k output tokens. Estimates only.
- **Follow-ups**: (done next) folded the ip-api fallback + cache into the
  CLI, plus logging options and the OSM tile-policy fix.

## 2026-12-13 15:35 — --log/--loglevel, CLI geolocation chain, OSM tile policy

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: add `--log` (default `./log/ipview.log`) and `--loglevel`
  (default `info`); at `info` log all ip-api.com and cache
  requests/responses; test; fix the "App is not following the tile usage
  policy" error in the output HTML per
  https://operations.osmfoundation.org/policies/tiles/; re-render tracked
  pages.
- **Files modified**: `ipview/main.py`, `ipview/geo.py`,
  `ipview/geoapi.py` (new), `ipview/storage.py`, `ipview/map.py`,
  `.gitignore` (`log/`), `README.md`, `CLAUDE.md`, `ip_map.html` +
  `ipt-example-map.html` (re-rendered), `CHANGELOG.md`, this file.
- **Verification**: info log shows cache + ip-api REQUEST/RESPONSE lines
  (X-Rl=14/X-Ttl=60); `--loglevel warning` -> 0 lines; custom `--log` +
  `debug` -> raw data logged; `--loglevel error` logs failures; tile
  policy JS verified in rendered HTML (40 markers, OSM primary + CARTO
  fallback, no leaked braces); MaxMind DB found at
  `/usr/share/GeoIP/GeoLite2-City.mmdb` (cache -> MaxMind -> ip-api).
- **Approx. size**: ~25k input tokens, ~12k output tokens. Estimates only.
- **Follow-ups**: none. Optional: pass a real contact to
  `create_interactive_map` for pages shared with others (placeholder
  `admin@example.com` used per the anonymization rules).

## 2026-12-13 15:40 — fix "Access blocked" basemap (probe-based tile selection)

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: fix the "Access blocked" tile error still visible in
  ipt-example-map.html, per the OSM tile usage policy.
- **Root cause**: OSM delivers its block placeholder image with HTTP 200
  (no tileerror fires, so the previous fallback never triggered) and the
  CARTO fallback now requires an API key — both confirmed by downloading
  and viewing the tile images from this network.
- **Fix**: `ipview/map.py` probes tile candidates at generation time
  (PNG check + min-tile-size heuristic, 10KB); only working providers are
  embedded (OpenTopoMap works here and leads; OSM as runtime fallback),
  attribution + app contact kept, markers-only degradation if none work.
  Probe results logged. Tracked pages re-rendered (40 markers).
- **Files modified**: `ipview/map.py`, `README.md`, `CLAUDE.md`,
  `ip_map.html` + `ipt-example-map.html`, `CHANGELOG.md`, this file.
- **Approx. size**: ~15k input tokens, ~8k output tokens. Estimates only.
- **Follow-ups**: none.

## 2026-12-13 15:55 — save all accessed tiles in the local DB

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: save all accessed basemap tiles in the ipstorage local
  database.
- **Implementation**: `tiles` table (provider, z/x/y, PNG blob, source,
  fetched_at) + `save_tile()`/`get_tile()` in `ipview/storage.py`; probe
  tiles saved at generation (`ipview/map.py`); new `ipview/tiles.py`
  local tile cache server (`--serve-tiles`, `--tiles-port`, 8765) serves
  from the DB and stores fetches; pages try the local cache first, then
  probed direct providers.
- **Files modified**: `ipview/storage.py`, `ipview/map.py`,
  `ipview/tiles.py` (new), `ipview/main.py`, `ipstorage/README.md`,
  `README.md`, `CLAUDE.md`; tracked pages re-rendered.
- **Verification**: probe tile saved (OpenTopoMap 2/1/1, 37755 B);
  server: cached tile 200 from DB; miss tile fetched+stored (43031 B)
  then served from DB; bogus path 404; DB rows match.
- **Approx. size**: ~15k input tokens, ~8k output tokens. Estimates only.
- **Follow-ups**: none.

## 2026-12-13 18:05 — per-host pages with all-hosts tagging

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: test using /home/admin/ipTBlogs/iptables_<host>_last files;
  create one output HTML page per hostname under
  /var/www/html/pub/ipview; tag blocked cached IPs with the hostnames,
  using ALL hosts that blocked them.
- **Implementation**: `ipview/hosts.py` (discover hosts, extract blocked
  IPs, ip->all-hosts tags, per-host pages + index, provenance comments);
  `blocked_ip_hosts` ipstorage table + `tag_blocked_hosts()` /
  `hosts_for_ips()`; `ip_tags` popup parameter in
  `create_interactive_map`; `--hosts/--hosts-dir/--web-out` in main.py.
  Input files are root-owned (0600) — copied via sudo to a working dir
  (removed afterwards); web dir is the pre-created serguei-owned
  /var/www/html/pub/ipview.
- **Verification**: metis.html 38 markers (40 DROP lines - 2 icmp),
  vm01.html 18 (19 IPs - 161.248.189.76 not geolocated, logged); 3 IPs
  shared by both hosts tagged "Hosts: metis, vm01" on BOTH pages;
  metis-only 35 tagged "metis", vm01-only 15 tagged "vm01"; DB
  blocked_ip_hosts = 57 pairs (38+19, 3 IPs x2 hosts); index.html lists
  both hosts.
- **Files modified**: `ipview/hosts.py` (new), `ipview/storage.py`,
  `ipview/map.py`, `ipview/main.py`, `README.md`, `CLAUDE.md`,
  `CHANGELOG.md`, this file; pages deployed to
  /var/www/html/pub/ipview (outside the repo).
- **Approx. size**: ~20k input tokens, ~10k output tokens. Estimates only.
- **Follow-ups**: none. Optional: automate re-generation (cron) and
  publish under a stable URL; consider a combined all-hosts page.

## 2026-12-13 23:40 — two-column index + per-host IP tables

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: arrange /var/www/html/pub/ipview/index.html in two columns —
  narrow left with the node list (links to blocked-IP maps and IP tables:
  ip, country, city, street address, organisation), right showing the map
  (metis by default).
- **Implementation**: `ipview/hosts.py` — per-host `<host>-table.html`
  detail tables + two-column index (left node list with map/table links,
  right iframe viewer, first node's map by default); `ipview/geoapi.py` —
  `fetch_orgs()` (one ip-api.com batch, free tier returns `org`) and
  status-less restricted-field response handling; `ipview/storage.py` —
  `ip_orgs` table + get/save. Street address is not provided by any free
  source (ip-api.com free tier, GeoLite2-City) — column shows —.
- **Verification**: index two-column layout, iframe src=metis.html, node
  links switch the viewer; metis-table 35 rows / vm01-table 12 rows with
  country/city/org (37/44 orgs fetched, 7 genuinely unknown → —); note the
  live iptables_*_last files were rewritten by system_shield.sh at 23:00
  (counts 35/12 vs 38/18 earlier).
- **Files modified**: `ipview/hosts.py`, `ipview/geoapi.py`,
  `ipview/storage.py`, `README.md`, `CLAUDE.md`, `CHANGELOG.md`,
  `ipstorage/README.md`, this file; pages redeployed to
  /var/www/html/pub/ipview (outside the repo).
- **Approx. size**: ~25k input tokens, ~12k output tokens. Estimates only.
- **Follow-ups**: none. Street/org could be enriched via ip-api.com
  premium if ever needed.

## 2026-12-13 23:55 — All/Cross Attacks views, street column removed

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: remove the "street address" table column (not available from
  free sources); add two entries at the top of the index: "All Attacks"
  (all blocked IPs in map + list, Node(s) column added to the list,
  default view) and "Cross Attacks" (IPs blocked by 2+ nodes, same list).
- **Implementation**: `ipview/hosts.py` — `render_table_page()` generic
  table renderer (street column dropped, optional Node(s) column); new
  all.html/all-table.html and cross.html/cross-table.html overview pages
  (marker frequency = number of blocking nodes); index nav split into
  "Attacks" + "Nodes" sections, default view = all.html.
- **Verification**: index shows All Attacks (active, viewer src=all.html)
  + Cross Attacks, then metis/vm01; all-table 43 rows with Node(s) column
  (34 metis + 12 vm01 - 3 shared = 43); cross pages: 3 IPs
  (154.125.161.99, 195.226.92.4, 211.251.245.88) tagged "metis, vm01";
  street column gone from all tables.
- **Files modified**: `ipview/hosts.py`, `README.md`, `CLAUDE.md`,
  `CHANGELOG.md`, this file; pages redeployed to
  /var/www/html/pub/ipview (outside the repo).
- **Approx. size**: ~20k input tokens, ~8k output tokens. Estimates only.
- **Follow-ups**: none.

## 2026-12-14 01:00 — 6-month cache TTL + period filter

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: don't overwrite local IP DB entries until 6 months old; add
  every new blocked IP with new runs; add start-end drop-menu filter
  (today, last week, month, date range) in the left column at the top.
- **Implementation**: `storage.py` — `CACHE_TTL_DAYS=183`, `cached_geo()`
  and `get_orgs()` now treat >6-month-old rows as misses (append-only,
  refresh-on-expiry); `map.py` — markers registered in `ipMarkers` with
  per-IP `IP_TS` dates, `?from=&to=` filter removes out-of-range markers;
  `hosts.py` — `data-ts` per table row + client-side row filter, index
  Period dropdown (All time / Today / Last week / This month / Date range
  with date pickers) driving `show()` navigation; `geo.py` — reject
  MaxMind records with null coordinates.
- **Verification**: DB append-only (geo_cache 58→71, ip_orgs 37→40);
  ttl=183d logged in lookups; 10 newly blocked IPs added by the run, incl.
  207.90.244.21 (SHODAN, US — was MaxMind null-coord, crashed gen, now
  fixed and geolocated via ip-api); 42 data-ts rows in all-table; JS in
  index/all/all-table passes node syntax check.
- **Files modified**: `ipview/storage.py`, `ipview/map.py`,
  `ipview/hosts.py`, `ipview/geo.py`, `README.md`, `CLAUDE.md`,
  `CHANGELOG.md`, this file; pages redeployed to
  /var/www/html/pub/ipview (outside the repo).
- **Approx. size**: ~30k input tokens, ~12k output tokens. Estimates only.
- **Follow-ups**: none.

## 2026-12-14 03:20 — install.sh + root cron every 20 min

- **Model**: qwen3.8:27b (Claude Code session)
- **Task**: create a root cron job running every 20 min; (mid-turn)
  create an install script that installs ipview + all dependencies
  (geoip2 etc.) into a specific working directory.
- **Context/problem**: root cron needs the pipeline as root (0600
  iptables_*_last files), but root's default python3 is el8's 3.6
  (ipview uses 3.10+ syntax) and geoip2 lives in serguei's user
  site-packages; the metis module python 3.13 needs its lib dir on
  LD_LIBRARY_PATH — none of which work in a bare root/cron environment.
- **Implementation**: `install.sh` (new) — builds a working dir
  (default ./ipview-home): venv + requirements.txt (geoip2, numpy,
  matplotlib, cartopy) + editable ipview + `bin/ipview` launcher that
  pins the interpreter's LIBDIR; re-runnable. `storage.py` — `state`
  KV table + get/set; `hosts.py` — fingerprint skip guard (input
  mtime+size + date; unchanged inputs skip the render, one re-render/
  day max so the 6-month TTL refresh still runs). `/etc/cron.d/ipview`
  (root, */20) re-renders --hosts pages into /var/www/html/pub/ipview.
- **Verification**: wrapper runs as root in a clean env (env -i);
  full hosts pipeline as root rendered all 9 pages; second run skipped
  via fingerprint ("No per-host pages generated."); page/DB ownership
  stayed serguei (in-place overwrite by root); crond active.
- **Files modified**: `install.sh` (new), `ipview/storage.py`,
  `ipview/hosts.py`, `README.md`, `CLAUDE.md`, `ipstorage/README.md`,
  `CHANGELOG.md`, `.gitignore`, this file; system: /etc/cron.d/ipview.
- **Approx. size**: ~25k input tokens, ~10k output tokens. Estimates only.
- **Follow-ups**: none. Check log/cron.log + pages after the next
  20-min cron tick.
