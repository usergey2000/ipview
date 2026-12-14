"""Geolocate IP addresses: local cache -> MaxMind GeoIP -> ip-api.com fallback."""

import logging
import os
from typing import Dict, List, Tuple

from geoip2 import database
from geoip2.errors import AddressNotFoundError

from . import geoapi, storage

log = logging.getLogger("ipview.geo")


class GeoIPLookup:
    """Wrapper for GeoIP database lookups."""

    def __init__(self, database_path: str = None):
        """Initialize the GeoIP database reader.

        Args:
            database_path: Path to MaxMind GeoLite2 City database.
                          Uses environment variable or default location.
        """
        if database_path is None:
            database_path = os.environ.get('GEOIP_DB_PATH', '/usr/share/GeoIP/GeoLite2-City.mmdb')

        self.reader = None
        if os.path.exists(database_path):
            try:
                self.reader = database.Reader(database_path)
            except Exception:
                pass

    def get_location(self, ip: str) -> Dict[str, float] | None:
        """Get location coordinates for an IP address.

        Args:
            ip: IP address to look up

        Returns:
            Dict with 'lat' and 'lon' keys, or None if not found
        """
        if self.reader is None:
            return None

        try:
            response = self.reader.city(ip)
            loc = response.location if response else None
            # some records have null coordinates — unusable for the map
            if loc and loc.latitude is not None and loc.longitude is not None:
                return {
                    'lat': loc.latitude,
                    'lon': loc.longitude,
                    'country': response.country.name if response.country else None,
                    'city': response.city.name if response.city else None,
                }
        except AddressNotFoundError:
            pass
        except Exception:
            pass

        return None

    def batch_lookup(self, ips: List[str]) -> Dict[str, Dict[str, float]]:
        """Look up locations for multiple IPs.

        Args:
            ips: List of IP addresses

        Returns:
            Dict mapping IPs to location dicts
        """
        results = {}
        for ip in ips:
            loc = self.get_location(ip)
            if loc:
                results[ip] = loc
        return results

    def close(self):
        """Close the database reader."""
        if self.reader:
            self.reader.close()


def get_geo_locations(ips: List[str]) -> Dict[str, Tuple[float, float]]:
    """Convenience function to get latitude/longitude for IPs.

    Args:
        ips: List of IP addresses

    Returns:
        Dict mapping IPs to (lat, lon) tuples
    """
    geo = GeoIPLookup()
    try:
        results = geo.batch_lookup(ips)
        return {ip: (loc['lat'], loc['lon']) for ip, loc in results.items()}
    finally:
        geo.close()


def resolve_locations(
    ips: List[str],
    database_path: str = None,
    db_path: str = None,
    use_api: bool = True,
) -> Dict[str, Dict]:
    """Resolve geolocation for IPs: local cache -> MaxMind (if a DB is
    available) -> ip-api.com fallback. All cache and ip-api.com requests
    and responses are logged at INFO level.

    Args:
        ips: List of IP addresses
        database_path: MaxMind GeoLite2 City database path (optional)
        db_path: cache database path (default: ipstorage/ipstorage.db)
        use_api: allow the ip-api.com fallback for uncached IPs

    Returns:
        Dict mapping IPs to {lat, lon, country?, city?, provider?}
    """
    ip_list = list(dict.fromkeys(ips))
    results: Dict[str, Dict] = {}
    conn = storage.connect(db_path)
    try:
        results.update(storage.cached_geo(conn, ip_list))
        missing = [ip for ip in ip_list if ip not in results]

        if missing:
            reader = GeoIPLookup(database_path)
            try:
                mm_found: Dict[str, Dict] = {}
                for ip in missing:
                    loc = reader.get_location(ip)
                    if loc:
                        mm_found[ip] = loc
            finally:
                reader.close()
            if mm_found:
                log.info("geo: MaxMind resolved %d / %d missing IP(s)", len(mm_found), len(missing))
                storage.store_geo_results(
                    conn,
                    [
                        {
                            "ip": ip,
                            "country": loc.get("country"),
                            "city": loc.get("city"),
                            "lat": loc["lat"],
                            "lon": loc["lon"],
                            "raw": loc,
                        }
                        for ip, loc in mm_found.items()
                    ],
                    provider="GeoLite2",
                )
                results.update(mm_found)
                missing = [ip for ip in missing if ip not in results]

        if missing and use_api:
            try:
                responses = geoapi.api_lookup(missing)
            except Exception as e:
                log.warning("geo: ip-api.com fallback failed: %s", e)
                responses = []
            storage.cache_geo_responses(conn, responses)
            for r in responses:
                ip = r.get("query")
                if not ip or r.get("status") != "success" or r.get("lat") is None:
                    continue
                d: Dict = {"lat": r["lat"], "lon": r["lon"]}
                if r.get("country"):
                    d["country"] = r["country"]
                if r.get("city"):
                    d["city"] = r["city"]
                results[ip] = d
    finally:
        conn.close()

    log.info("geo: resolved %d / %d IP(s)", len(results), len(ip_list))
    return results
