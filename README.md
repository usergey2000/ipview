# ipview

Analyze firewall logs and visualize blocked IP addresses on a world map.

## Installation

```bash
pip3 install -e .
```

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

# Create a symlink to analyze a log directory
ln -sfn /path/to/logs logdir
python3 -m ipview

# Specify input pattern and output file
python3 -m ipview -i "logdir/*" -o map.png

# Generate an interactive HTML map with zoom/pan (uses file modification time as timestamp)
python3 -m ipview -i "logdir/*" --html -o map.html

# Generate a density heatmap
python3 -m ipview -i "logdir/*" --heatmap -o heatmap.png

# Verbose mode
python3 -m ipview -i "logdir/*" -v

# Filter by minimum IP appearance frequency (default: 100)
python3 -m ipview -i "logdir/*" --min-freq 10
```

## IP Frequency Threshold

The `--min-freq` option filters IPs by their appearance frequency in log files. Only IPs appearing at least `min-freq` times will be included in the map. This helps focus on recurring threats rather than one-off attempts.

## Timestamps

When analyzing log directories, timestamps are extracted from the file modification time of each log file, allowing you to track when IPs were first seen over time.

## GeoIP Database

This tool requires the MaxMind GeoLite2 City database. Download it from:
https://dev.maxmind.com/geoip/geolite2-free-geolocation-data

Set the path via environment variable or command line:

```bash
export GEOIP_DB_PATH=/path/to/GeoLite2-City.mmdb
python3 -m ipview --geo-db /path/to/GeoLite2-City.mmdb
```

## system_shield.sh — iptables intruder blocker

A companion operational script that works with DenyHosts: it reads the SSH
intruders DenyHosts has listed in `/etc/hosts.deny` and adds `iptables` DROP
rules for them. ipview can then map the resulting blocked IPs (see the `logdir`
symlink → `/etc/sysconfig/iptables_bkp`).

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
