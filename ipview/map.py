"""Generate world map visualization from IP geolocation data."""

import logging
import os
from typing import Dict, List
from collections import defaultdict
import json
import urllib.request
from datetime import datetime

from . import storage

log = logging.getLogger("ipview.map")

try:
    import cartopy.crs as ccrs
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    import numpy as np
except ImportError:
    ccrs = None
    plt = None
    np = None


# Basemap tile candidates, in preference order. Per the OSM tile usage
# policy (https://operations.osmfoundation.org/policies/tiles/) we only use
# providers that allow this usage, with proper attribution. Candidates are
# probed at page-generation time and only the working ones are embedded
# (OSM, e.g., serves its "Access blocked" placeholder with HTTP 200, so a
# client-side tileerror fallback alone is not enough).
TILE_CANDIDATES: List[Dict] = [
    {
        "name": "OpenTopoMap",
        "url": "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
        "probe": "https://a.tile.opentopomap.org/2/1/1.png",
        "attribution": (
            '&copy; <a href="https://www.opentopomap.org">OpenTopoMap</a> (CC-BY-SA) | '
            'data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        ),
        "maxZoom": 17,
    },
    {
        "name": "OpenStreetMap",
        "url": "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        "probe": "https://a.tile.openstreetmap.org/2/1/1.png",
        "attribution": (
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        ),
        "maxZoom": 19,
    },
]

# Minimum plausible size for a real map tile (placeholder/block images are
# much smaller), used to validate probe responses.
TILE_MIN_SIZE = 10_000


def working_tile_providers(timeout: float = 10.0) -> List[Dict]:
    """Return tile candidates that serve real tiles from the current network.

    Successful probe tiles are saved in the local ipstorage database
    (tiles table) so they are available offline thereafter.
    """
    out: List[Dict] = []
    conn = storage.connect()
    try:
        for cand in TILE_CANDIDATES:
            try:
                with urllib.request.urlopen(cand["probe"], timeout=timeout) as r:
                    chunk = r.read()
                if chunk[:4] == b"\x89PNG" and len(chunk) > TILE_MIN_SIZE:
                    out.append(cand)
                    # probe tile coords (all candidates probe the same tile)
                    storage.save_tile(conn, cand["name"], 2, 1, 1, chunk, cand["probe"])
                else:
                    log.info("tile probe: %s rejected (placeholder/short tile)", cand["name"])
            except Exception as e:
                log.info("tile probe: %s failed (%s)", cand["name"], e)
    finally:
        conn.close()
    return out


TILES_RUNTIME_JS = """
        var tileIdx = 0;
        function addTiles(i) {
            if (i >= TILES.length) { return; }
            var t = L.tileLayer(TILES[i].url, {
                attribution: TILES[i].attribution,
                maxZoom: TILES[i].maxZoom,
                noWrap: false
            }).addTo(map);
            t.on('tileerror', function () {
                if (map.hasLayer(t) && tileIdx === i) {
                    t.remove();
                    tileIdx = i + 1;
                    addTiles(tileIdx);
                }
            });
        }
        if (TILES.length === 0) {
            document.getElementById('map').style.background = '#eef3f8';
            var note = document.createElement('div');
            note.style.cssText = 'position:fixed;top:8px;left:8px;z-index:1000;background:#fff;padding:6px 10px;font:12px Arial,sans-serif;border:1px solid #999;max-width:340px';
            note.textContent = 'No basemap available (tile servers unreachable at generation time). IP markers and popups still work.';
            document.body.appendChild(note);
        }
        addTiles(0);
"""


def create_world_map(
    ip_locations: Dict[str, Dict[str, float]],
    output_path: str = 'ip_map.png',
    title: str = 'Blocked IP Locations'
) -> str:
    """Create a world map with points at IP locations.

    Args:
        ip_locations: Dict mapping IPs to location info (lat, lon, country, city)
        output_path: Path to save the output image
        title: Map title

    Returns:
        Path to the saved image
    """
    if plt is None or ccrs is None:
        raise RuntimeError("matplotlib and cartopy are required for map generation")

    # Separate coordinates
    lats = [loc['lat'] for loc in ip_locations.values()]
    lons = [loc['lon'] for loc in ip_locations.values()]

    # Create the map with PlateCarree projection (lat/lon)
    plt.figure(figsize=(14, 8))
    ax = plt.axes(projection=ccrs.PlateCarree())

    # Add coastlines and borders
    ax.coastlines(linewidth=0.5, color='gray')
    ax.stock_img()

    # Plot IP locations
    ax.scatter(
        lons, lats,
        c='red',
        s=30,
        alpha=0.7,
        transform=ccrs.PlateCarree(),
        edgecolors='darkred',
        linewidths=0.5
    )

    ax.set_global()
    ax.set_title(title, fontsize=14, pad=20)

    # Save the figure
    plt.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()

    return output_path


def create_heatmap(
    ip_locations: Dict[str, Dict[str, float]],
    output_path: str = 'ip_heatmap.png',
    title: str = 'IP Density Heatmap'
) -> str:
    """Create a density heatmap of IP locations.

    Args:
        ip_locations: Dict mapping IPs to location info
        output_path: Path to save the output image
        title: Map title

    Returns:
        Path to the saved image
    """
    if plt is None or ccrs is None:
        raise RuntimeError("matplotlib and cartopy are required for map generation")

    lats = [loc['lat'] for loc in ip_locations.values()]
    lons = [loc['lon'] for loc in ip_locations.values()]

    # Create 2D histogram data
    heatmap_data, xedges, yedges = np.histogram2d(
        lons, lats,
        bins=[72, 36],
        range=[[-180, 180], [-90, 90]]
    )

    # Create custom colormap
    colors = [(0, 0, 1, 0), (0, 1, 1, 0.5), (0, 1, 0, 0.7), (1, 0, 0, 1)]
    cmap = LinearSegmentedColormap.from_list('heat', colors)

    # Create the map with PlateCarree projection
    plt.figure(figsize=(14, 8))
    ax = plt.axes(projection=ccrs.PlateCarree())

    # Add coastlines
    ax.coastlines(linewidth=0.5, color='white')
    ax.stock_img()

    # Plot heatmap
    img = ax.imshow(
        heatmap_data.T,
        extent=[-180, 180, -90, 90],
        origin='lower',
        transform=ccrs.PlateCarree(),
        cmap=cmap,
        alpha=0.6
    )

    ax.set_global()
    ax.set_title(title, fontsize=14, pad=20)

    plt.colorbar(img, label='Blocked IP Count', pad=0.02, ax=ax)

    plt.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()

    return output_path


def create_interactive_map(
    ip_locations: Dict[str, Dict[str, float]],
    output_path: str = 'ip_map.html',
    title: str = 'Blocked IP Locations',
    ip_timestamps: Dict[str, datetime] | None = None,
    ip_frequencies: Dict[str, int] | None = None,
    ip_tags: Dict[str, str] | None = None,
    contact: str = 'admin@example.com',
    tiles_port: int = 8765
) -> str:
    """Create an interactive HTML map with zoomable IP locations using Leaflet.js.

    Args:
        ip_locations: Dict mapping IPs to location info (lat, lon, country, city)
        output_path: Path to save the HTML output
        title: Map title
        ip_timestamps: Optional dict mapping IPs to their timestamps
        ip_frequencies: Optional dict mapping IPs to their occurrence counts

    Returns:
        Path to the saved HTML file
    """
    # Separate coordinates and build IP data
    lats = [loc.get('lat', 0) for loc in ip_locations.values()]
    lons = [loc.get('lon', 0) for loc in ip_locations.values()]

    # Calculate map center (average lat/lon)
    center_lat = sum(lats) / len(lats)
    center_lon = sum(lons) / len(lons)

    # Build marker HTML
    markers = []
    for ip, loc in ip_locations.items():
        country = loc.get('country', 'Unknown')
        city = loc.get('city', 'Unknown')
        lat = loc.get('lat', 0)
        lon = loc.get('lon', 0)

        # Include timestamp if available
        timestamp_info = ""
        if ip_timestamps and ip in ip_timestamps:
            ts = ip_timestamps[ip]
            timestamp_info = f"<br><b>Timestamp:</b> {ts.strftime('%Y-%m-%d %H:%M:%S')}"

        # Include frequency if available
        frequency_info = ""
        if ip_frequencies and ip in ip_frequencies:
            count = ip_frequencies[ip]
            frequency_info = f"<br><b>Count:</b> {count} occurrence{'s' if count > 1 else ''}"

        tags_info = ""
        if ip_tags and ip in ip_tags:
            tags_info = f"<br><b>Hosts:</b> {ip_tags[ip]}"

        marker_html = f"""        var m = L.marker([{lat}, {lon}])
            .bindPopup("<b>{ip}</b><br>{country}{', ' + city if city else ''}{timestamp_info}{frequency_info}{tags_info}");
        ipMarkers["{ip}"] = m; m.addTo(map);"""
        markers.append(marker_html)

    markers_html = "\n".join(markers)
    ts_json = {
        ip: ip_timestamps[ip].strftime("%Y-%m-%d")
        for ip in ip_locations if ip_timestamps and ip in ip_timestamps
    }

    providers = working_tile_providers()
    log.info(
        "tile providers (probed at generation): %s",
        [p["name"] for p in providers] or "none (offline generation - markers only)",
    )
    app_note = f" | ipview - local firewall analysis (contact: {contact})"
    # [0] = local ipview tile cache server (serves/fills the ipstorage DB);
    # the rest are the direct providers probed above, as runtime fallbacks.
    local_entry = {
        "url": f"http://127.0.0.1:{tiles_port}/tiles/{{z}}/{{x}}/{{y}}.png",
        "attribution": (
            providers[0]["attribution"] if providers else "local tile cache (ipstorage)"
        ) + app_note,
        "maxZoom": providers[0]["maxZoom"] if providers else 17,
    }
    tiles_arr = [local_entry] + [
        {
            "url": p["url"],
            "attribution": p["attribution"] + app_note,
            "maxZoom": p["maxZoom"],
        }
        for p in providers
    ]
    tiles_js = f"        var TILES = {json.dumps(tiles_arr)};" + TILES_RUNTIME_JS

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="description" content="ipview - blocked IP locations (static analysis page; no data is sent to map tile servers)">
    <title>{title}</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
          integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
          crossorigin=""/>
    <style>
        body {{
            margin: 0;
            padding: 0;
            font-family: Arial, sans-serif;
        }}
        #map {{
            height: 100vh;
            width: 100%;
        }}
        .leaflet-popup-content {{
            margin: 0;
            line-height: 1.5;
        }}
        .leaflet-popup-content-wrapper {{
            background-color: #fff;
            color: #333;
        }}
    </style>
</head>
<body>
    <div id="map"></div>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
            integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
            crossorigin=""></script>
    <script>
        // Basemap tiles: probed at generation time, so only providers that
        // actually serve real tiles from this network are embedded (OSM
        // serves its "Access blocked" placeholder with HTTP 200, which
        // fires no tileerror). Per the OSM tile usage policy
        // (https://operations.osmfoundation.org/policies/tiles/) only
        // providers that allow this usage are used, with attribution and
        // app contact always visible; the next provider is tried if one
        // fails at runtime.
        // Initialize map centered on the IP locations
        var map = L.map('map').setView([{center_lat}, {center_lon}], 2);
{tiles_js}

        // Add markers for each IP location (kept in ipMarkers so the
        // date-range filter from index.html can include/exclude them)
        var ipMarkers = {{}};
        var IP_TS = {json.dumps(ts_json)};
{markers_html}

        // Optional date-range filter (?from=YYYY-MM-DD&to=YYYY-MM-DD)
        (function () {{
            var p = new URLSearchParams(location.search);
            var from = p.get("from"), to = p.get("to");
            if (!from && !to) return;
            var total = Object.keys(ipMarkers).length, n = 0;
            for (var ip in ipMarkers) {{
                var ts = IP_TS[ip] || "";
                var ok = (!from || ts >= from) && (!to || ts <= to);
                if (ok) {{ ipMarkers[ip].addTo(map); n++; }}
                else {{ map.removeLayer(ipMarkers[ip]); }}
            }}
            document.title += " — " + n + " of " + total + " in range";
        }})();
    </script>
</body>
</html>"""

    with open(output_path, 'w') as f:
        f.write(html_content)

    return output_path
