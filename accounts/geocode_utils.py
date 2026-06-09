"""Reverse geocoding helpers (OpenStreetMap Nominatim)."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "NeelgundHRMS/1.0 (employee attendance location display)"

_geocode_cache = {}
_last_geocode_at = 0.0


def _valid_coords(lat, lng):
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return None
    if lat_f == 0.0 and lng_f == 0.0:
        return None
    return round(lat_f, 5), round(lng_f, 5)


def _format_address_payload(data, lat, lng):
    display = (data.get("display_name") or "").strip()
    if display:
        return display

    addr = data.get("address") or {}
    parts = []
    for key in (
        "house_number",
        "road",
        "suburb",
        "neighbourhood",
        "village",
        "town",
        "city",
        "county",
        "state",
        "postcode",
        "country",
    ):
        value = (addr.get(key) or "").strip()
        if value and value not in parts:
            parts.append(value)
    if parts:
        return ", ".join(parts)
    return f"{lat}, {lng}"


def reverse_geocode(lat, lng):
    """Return a readable address for coordinates, with in-memory caching."""
    global _last_geocode_at

    coords = _valid_coords(lat, lng)
    if not coords:
        return "-"

    cache_key = coords
    if cache_key in _geocode_cache:
        return _geocode_cache[cache_key]

    elapsed = time.time() - _last_geocode_at
    if _last_geocode_at and elapsed < 1.1:
        time.sleep(1.1 - elapsed)

    lat_r, lng_r = coords
    params = urllib.parse.urlencode(
        {
            "format": "json",
            "lat": lat_r,
            "lon": lng_r,
            "zoom": 18,
            "addressdetails": 1,
        }
    )
    request = urllib.request.Request(
        f"{NOMINATIM_URL}?{params}",
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en"},
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        address = _format_address_payload(data, lat_r, lng_r)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        address = f"{lat_r}, {lng_r}"

    _geocode_cache[cache_key] = address
    _last_geocode_at = time.time()
    return address


def enrich_location_points(points):
    """Add an `address` field to each location point dict."""
    shared = {}
    enriched = []
    for point in points or []:
        item = dict(point)
        lat = item.get("lat")
        lng = item.get("lng")
        coords = _valid_coords(lat, lng)
        if not coords:
            item["address"] = "-"
        else:
            if coords not in shared:
                shared[coords] = reverse_geocode(lat, lng)
            item["address"] = shared[coords]
        enriched.append(item)
    return enriched
