#!/usr/bin/env python3
"""Main entry point for ipview."""

import argparse
import logging
import os
import sys
from typing import List

from . import storage
from .collector import collect_dropped_ips_with_stats, filter_timestamps_by_date, filter_by_frequency
from .geo import resolve_locations
from .map import create_world_map, create_heatmap, create_interactive_map

log = logging.getLogger("ipview.main")


def main(args: List[str] = None) -> int:
    """Run the ipview tool."""
    parser = argparse.ArgumentParser(
        description='Analyze firewall logs and visualize blocked IPs on a world map'
    )
    parser.add_argument(
        '-i', '--input',
        default='*.log',
        help='Glob pattern for log files (default: *.log)'
    )
    parser.add_argument(
        '-o', '--output',
        default='ip_map.png',
        help='Output path for the world map (default: ip_map.png)'
    )
    parser.add_argument(
        '--heatmap',
        action='store_true',
        help='Generate a density heatmap instead of point map'
    )
    parser.add_argument(
        '--html',
        action='store_true',
        help='Generate an interactive HTML map with zoom/pan capability'
    )
    parser.add_argument(
        '--geo-db',
        help='Path to GeoLite2 City database'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose output'
    )
    parser.add_argument(
        '--start-date',
        help='Start date in MM-DD-YYYY format (inclusive)'
    )
    parser.add_argument(
        '--end-date',
        help='End date in MM-DD-YYYY format (inclusive)'
    )
    parser.add_argument(
        '--min-freq',
        type=int,
        default=100,
        help='Minimum IP appearance frequency to include (default: 100)'
    )
    parser.add_argument(
        '--log',
        default='./log/ipview.log',
        help='Log file path (default: ./log/ipview.log)'
    )
    parser.add_argument(
        '--loglevel',
        default='info',
        choices=['debug', 'info', 'warning', 'error'],
        help='Log level (default: info)'
    )
    parser.add_argument(
        '--hosts',
        action='store_true',
        help='Generate one map page per host from iptables_<host>_last files, tagged with all hosts that blocked each IP'
    )
    parser.add_argument(
        '--hosts-dir',
        default='/home/admin/ipTBlogs',
        help='Directory with iptables_<host>_last files (default: /home/admin/ipTBlogs)'
    )
    parser.add_argument(
        '--web-out',
        default='/var/www/html/pub/ipview',
        help='Output directory for the per-host pages (default: /var/www/html/pub/ipview)'
    )
    parser.add_argument(
        '--serve-tiles',
        action='store_true',
        help='Run the local tile cache server (ipstorage DB) after generating the map'
    )
    parser.add_argument(
        '--tiles-port',
        type=int,
        default=8765,
        help='Port for the local tile cache server (default: 8765)'
    )

    parsed = parser.parse_args(args)

    log_dir = os.path.dirname(parsed.log)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
    handler = logging.FileHandler(parsed.log)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger("ipview")
    root.setLevel(getattr(logging, parsed.loglevel.upper()))
    root.addHandler(handler)
    log.info("logging to %s at level %s", parsed.log, parsed.loglevel)

    if parsed.hosts:
        from .hosts import render_host_pages

        pages = render_host_pages(
            parsed.hosts_dir, parsed.web_out,
            database_path=parsed.geo_db, tiles_port=parsed.tiles_port,
        )
        if not pages:
            log.error("no per-host pages generated")
            print("No per-host pages generated.", file=sys.stderr)
            return 1
        for page in pages:
            log.info("page saved to: %s", page)
            print(f"Page saved to: {page}")
        if parsed.serve_tiles:
            from .tiles import serve

            print(f"Tile cache server: http://127.0.0.1:{parsed.tiles_port}  (Ctrl-C to stop)")
            serve(parsed.tiles_port)
        return 0

    # Collect IPs from logs
    if parsed.verbose:
        print(f"Scanning for log files matching: {parsed.input}")

    ip_timestamps = None

    # Collect IPs and get timestamps from file modification time
    log.info("input pattern: %s", parsed.input)
    ip_timestamps, ip_frequencies = collect_dropped_ips_with_stats(parsed.input)
    log.info("collected %d unique IP(s) with DROP entries", len(ip_timestamps))

    # Filter by date range if specified
    ip_timestamps = filter_timestamps_by_date(
        ip_timestamps,
        parsed.start_date,
        parsed.end_date
    )
    # Also filter frequencies to match
    if ip_frequencies:
        ip_frequencies = {ip: count for ip, count in ip_frequencies.items() if ip in ip_timestamps}

    # Filter by minimum frequency threshold
    if ip_frequencies and parsed.min_freq > 1:
        ip_frequencies = filter_by_frequency(ip_frequencies, min_count=parsed.min_freq)
        ip_timestamps = {ip: ts for ip, ts in ip_timestamps.items() if ip in ip_frequencies}

    ips = set(ip_timestamps.keys()) if ip_timestamps else set()

    if not ips:
        log.error("no IPs with DROP entries found")
        print("No IPs with DROP entries found.", file=sys.stderr)
        return 1

    log.info("after date/frequency filters: %d IP(s)", len(ips))

    # Record blocked IPs in the local cache
    _conn = storage.connect()
    storage.upsert_blocked_ips(
        _conn, sorted(ips), source=parsed.input, first_seen=ip_timestamps
    )
    _conn.close()

    if parsed.verbose:
        print(f"Found {len(ips)} unique IP(s) with DROP entries")
        print("Timestamps from file modification times:")
        print(f"Frequency range: {min(ip_frequencies.values()) if ip_frequencies else 0} - {max(ip_frequencies.values()) if ip_frequencies else 0}")
        for ip, ts in sorted(ip_timestamps.items())[:5]:
            print(f"  {ip}: {ts}")
        if len(ip_timestamps) > 5:
            print(f"  ... and {len(ip_timestamps) - 5} more")

    # Geolocate IPs (local cache -> MaxMind if available -> ip-api.com)
    if parsed.verbose:
        print("Looking up geographic locations...")

    locations = resolve_locations(list(ips), database_path=parsed.geo_db)

    # Filter out IPs that couldn't be geolocated (None lat/lon)
    valid_locations = {ip: loc for ip, loc in locations.items() if loc.get('lat') is not None}

    if not valid_locations:
        log.error("no geographic locations found for any IPs")
        print("No geographic locations found for any IPs.", file=sys.stderr)
        return 1

    if parsed.verbose:
        if len(valid_locations) < len(locations):
            print(f"Filtered {len(locations) - len(valid_locations)} IP(s) without valid location")

    if parsed.verbose:
        print(f"Geolocated {len(valid_locations)} IP(s)")
        for ip, loc in valid_locations.items():
            city = loc.get('city')
            city_str = f", {city}" if city else ""
            lat = loc.get('lat', 0)
            lon = loc.get('lon', 0)
            print(f"  {ip}: {loc['country']}{city_str} ({lat:.4f}, {lon:.4f})")

    # Generate map
    output_path = parsed.output
    if parsed.heatmap:
        output_path = create_heatmap(valid_locations, output_path)
    elif parsed.html:
        output_path = create_interactive_map(
            valid_locations, output_path,
            ip_timestamps=ip_timestamps, ip_frequencies=ip_frequencies,
            tiles_port=parsed.tiles_port,
        )
    else:
        output_path = create_world_map(valid_locations, output_path)

    log.info("map saved to: %s", output_path)
    print(f"Map saved to: {output_path}")

    if parsed.serve_tiles:
        from .tiles import serve

        print(f"Tile cache server: http://127.0.0.1:{parsed.tiles_port}  (Ctrl-C to stop)")
        serve(parsed.tiles_port)

    return 0


if __name__ == '__main__':
    sys.exit(main())
