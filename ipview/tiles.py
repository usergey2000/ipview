"""Local basemap tile cache server backed by the ipstorage SQLite database.

Serves /tiles/{z}/{x}/{y}.png from the local DB. On a miss it fetches the
tile from the configured basemap provider (in preference order) and stores
it, so that EVERY tile the map displays is saved in the local database and
repeated viewings never re-hit the remote tile servers (OSM tile usage
policy friendly).

Run with: python3 -m ipview ... --serve-tiles [--tiles-port 8765]
"""

import logging
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.request import urlopen

from . import storage
from .map import TILE_CANDIDATES

log = logging.getLogger("ipview.tiles")

TILE_PATH_RE = re.compile(r"^/tiles/(\d+)/(\d+)/(\d+)\.png$")
MIN_REAL_TILE = 1000  # placeholder/error images are larger; real tiles vary


def _fetch_from_provider(z: int, x: int, y: int):
    """Fetch a real tile from the first working provider.

    Returns (png_bytes, provider_name, url) or (None, None, None).
    """
    for cand in TILE_CANDIDATES:
        url = (
            cand["url"]
            .replace("{s}", "a")
            .replace("{z}", str(z))
            .replace("{x}", str(x))
            .replace("{y}", str(y))
        )
        try:
            with urlopen(url, timeout=10) as r:
                data = r.read()
            if data[:4] == b"\x89PNG" and len(data) > MIN_REAL_TILE:
                log.info("tile fetched from %s: %s", cand["name"], url)
                return data, cand["name"], url
            log.info("tile from %s rejected (placeholder/short)", cand["name"])
        except Exception as e:
            log.info("tile fetch from %s failed: %s", cand["name"], e)
    return None, None, None


class TileHandler(BaseHTTPRequestHandler):
    server_version = "ipview-tiles/1.0"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        m = TILE_PATH_RE.match(self.path)
        if not m:
            self._send(404, b"not found", "text/plain")
            return
        z, x, y = (int(g) for g in m.groups())

        conn = storage.connect()
        try:
            png = None
            for cand in TILE_CANDIDATES:
                png = storage.get_tile(conn, cand["name"], z, x, y)
                if png is not None:
                    break
            if png is None:
                fetched, provider_name, url = _fetch_from_provider(z, x, y)
                if fetched is None:
                    log.warning("all tile providers failed for %d/%d/%d", z, x, y)
                    self._send(502, b"all tile providers failed", "text/plain")
                    return
                storage.save_tile(conn, provider_name, z, x, y, fetched, url)
                png = fetched
            self._send(200, png, "image/png")
        finally:
            conn.close()

    def log_message(self, fmt: str, *args) -> None:  # route to the ipview logger
        log.debug("http: " + fmt, *args)


def serve(port: int = 8765, host: str = "127.0.0.1") -> None:
    """Run the tile cache server until interrupted."""
    httpd = ThreadingHTTPServer((host, port), TileHandler)
    log.info("tile cache server on http://%s:%d (Ctrl-C to stop)", host, port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("tile cache server stopped")
    finally:
        httpd.server_close()
