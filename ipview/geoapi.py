"""ip-api.com geolocation provider (batch) with rate-limit backoff.

Free tier: 45 requests/minute, 10k/day. A batch call (<=100 IPs) counts
as ONE request. The X-Rl (requests remaining) and X-Ttl (seconds until
reset) response headers are logged and honored on rejections.
"""

import json
import logging
import time
import urllib.request
from typing import Dict, List, Tuple

log = logging.getLogger("ipview.geoapi")

BATCH_URL = "http://ip-api.com/batch?fields=query,status,message,country,city,lat,lon"
ORG_BATCH_URL = "http://ip-api.com/batch?fields=query,org"
MAX_RETRIES = 2


def _api_batch(url: str, ips: List[str]) -> Tuple[List[Dict], Dict[str, str]]:
    log.info(
        "ip-api.com REQUEST: POST %s (%d IP(s): %s)",
        url, len(ips), ", ".join(ips),
    )
    body = json.dumps(ips).encode()
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            headers = {k.lower(): v for k, v in r.headers.items()}
            data = json.load(r)
    except Exception as e:
        hdr = getattr(e, "headers", None)
        ttl = hdr.get("X-Ttl") if hdr else None
        log.warning("ip-api.com RESPONSE: error %s (X-Ttl=%s)", e, ttl)
        raise

    rl = headers.get("x-rl")
    ttl = headers.get("x-ttl")
    # restricted-field batches (e.g. query,org) carry no status field:
    # an entry "succeeds" when it has the requested field
    if all("status" not in d for d in data):
        ok = [d for d in data if d.get("org")]
    else:
        ok = [d for d in data if d.get("status") == "success"]
    log.info(
        "ip-api.com RESPONSE: %d/%d success; X-Rl=%s; X-Ttl=%s",
        len(ok), len(data), rl, ttl,
    )
    for d in data:
        if d.get("status") == "success":
            if "lat" in d and "lon" in d:
                log.info(
                    "  %s -> %s, %s (%.4f, %.4f)",
                    d.get("query"), d.get("country"), d.get("city"),
                    d["lat"], d["lon"],
                )
            else:
                log.info("  %s -> %s", d.get("query"), d.get("org"))
        elif "status" in d:
            log.info("  %s -> failure: %s", d.get("query"), d.get("message"))
        elif d.get("org"):
            log.info("  %s -> %s", d.get("query"), d.get("org"))
        else:
            log.info("  %s -> no %s", d.get("query"), "org")
    log.debug("ip-api.com raw response: %s", json.dumps(data))
    return data, headers


def _post_batch(url: str, ips: List[str], max_retries: int = MAX_RETRIES) -> List[Dict]:
    """POST a batch request, backing off per X-Ttl on rejections."""
    for attempt in range(max_retries + 1):
        try:
            data, headers = _api_batch(url, ips)
        except Exception as e:
            if attempt >= max_retries:
                log.error("ip-api.com failed after %d attempt(s): %s", attempt + 1, e)
                raise
            hdr = getattr(e, "headers", None)
            ttl = hdr.get("X-Ttl") if hdr else None
            wait = int(ttl or 65) + 2
            log.info("ip-api.com backing off %ss until reset (X-Ttl=%s)", wait, ttl)
            time.sleep(wait)
            continue

        ok = [d for d in data if d.get("status") == "success"]
        if not ok and any("limit" in (d.get("message") or "").lower() for d in data):
            if attempt >= max_retries:
                log.error("ip-api.com rate limit exceeded after %d attempt(s)", attempt + 1)
                raise RuntimeError("ip-api.com rate limit exceeded")
            wait = int(headers.get("x-ttl") or 65) + 2
            log.info("ip-api.com rate-limited; backing off %ss until reset", wait)
            time.sleep(wait)
            continue
        return data
    raise RuntimeError("unreachable")


def api_lookup(ips: List[str], max_retries: int = MAX_RETRIES) -> List[Dict]:
    """Geolocate IPs via ip-api.com, backing off per X-Ttl on rejections."""
    return _post_batch(BATCH_URL, ips, max_retries)


def fetch_orgs(ips: List[str], max_retries: int = MAX_RETRIES) -> Dict[str, str]:
    """Fetch the org/AS name per IP (ip-api.com free tier returns 'org').

    One request per up to 100 IPs; returns ip -> org ('' on failures).
    """
    if not ips:
        return {}
    data = _post_batch(ORG_BATCH_URL, ips, max_retries)
    orgs: Dict[str, str] = {}
    for d in data:
        if d.get("org"):
            orgs[d["query"]] = d["org"]
    return orgs
