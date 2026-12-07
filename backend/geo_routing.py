"""
Free, API-keyless Geocoding (OpenStreetMap Nominatim) and Road-Network Routing (OSRM).
Provides accurate road-network kilometers and travel ETA with in-memory TTL caching
and safe Haversine fallback.
"""

from __future__ import annotations

import logging
import math
import time
import urllib.parse
import urllib.request
import json
import re
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("payent.geo_routing")

_GEOCODE_CACHE: Dict[str, Tuple[float, Optional[Tuple[float, float]]]] = {}
_ROUTE_CACHE: Dict[str, Tuple[float, Tuple[float, int, str]]] = {}

_GEOCODE_TTL_SECONDS = 3600.0  # 1 hour
_ROUTE_TTL_SECONDS = 900.0     # 15 minutes
_NOMINATIM_USER_AGENT = "PayentDeliveryApp/1.0 (routing@payent.in)"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 coordinates."""
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * (math.sin(d_lon / 2.0) ** 2)
    )
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _build_nominatim_queries(address: str, pincode: Optional[str] = None) -> list[str]:
    """Builds progressively broader search queries for Indian/international addresses.
    Prioritizes specific area/street and pincode before falling back to bare city center.
    """
    clean = re.sub(r"\(Phone:[^)]+\)", "", address or "", flags=re.IGNORECASE).strip()
    clean = re.sub(r"\bVizag\b", "Visakhapatnam", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\bAp\b", "Andhra Pradesh", clean, flags=re.IGNORECASE)
    # Common Indian/Visakhapatnam locality spelling aliases
    locality_aliases = {
        r"\bChinnamusrivada\b": "Chinnamushidiwada",
        r"\bChinnamusidivada\b": "Chinnamushidiwada",
        r"\bMadurawada\b": "Madhurawada",
        r"\bSeetammadhara\b": "Seethammadhara",
        r"\bGopalpatnam\b": "Gopalapatnam",
    }
    for pat, repl in locality_aliases.items():
        clean = re.sub(pat, repl, clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip(" ,-")

    pin_match = re.search(r"\b(\d{6})\b", clean)
    resolved_pin = (pincode or "").strip() or (pin_match.group(1) if pin_match else "")

    queries: list[str] = []
    if clean:
        queries.append(clean)
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        # Drop leading flat/house/door/person-name tokens if multi-part
        if len(parts) >= 3:
            queries.append(", ".join(parts[1:]))
        if len(parts) >= 4:
            queries.append(", ".join(parts[2:]))

    # Try pincode BEFORE bare city fallback so e.g. 530026 resolves to Gajuwaka instead of Vizag center
    if resolved_pin:
        queries.append(f"{resolved_pin}, India")

    if clean:
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        if len(parts) >= 2:
            queries.append(", ".join(parts[-2:]))

    # Deduplicate preserving order
    seen = set()
    unique: list[str] = []
    for q in queries:
        k = q.lower()
        if k and k not in seen:
            seen.add(k)
            unique.append(q)
    return unique


def geocode_address_nominatim(
    address: Optional[str],
    pincode: Optional[str] = None,
) -> Optional[Tuple[float, float]]:
    """
    Resolves a text address or pincode to (latitude, longitude) using OpenStreetMap Nominatim
    (no API key required). Cached in memory for 1 hour.
    """
    raw = (address or "").strip()
    if not raw and not pincode:
        return None
    if raw.lower() in (
        "pickup location",
        "customer location",
        "vendor location",
        "lender location",
        "renter location",
    ):
        if not pincode:
            return None

    cache_key = f"{raw.lower()}|{(pincode or '').strip()}"
    now = time.time()
    cached = _GEOCODE_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _GEOCODE_TTL_SECONDS:
        return cached[1]

    result: Optional[Tuple[float, float]] = None
    for query in _build_nominatim_queries(raw, pincode):
        try:
            encoded = urllib.parse.quote(query)
            url = f"https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q={encoded}"
            req = urllib.request.Request(url, headers={"User-Agent": _NOMINATIM_USER_AGENT})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list) and data:
                lat = float(data[0]["lat"])
                lon = float(data[0]["lon"])
                result = (lat, lon)
                break
        except Exception as exc:
            logger.debug(f"Nominatim geocode attempt failed for '{query}': {exc}")

    _GEOCODE_CACHE[cache_key] = (now, result)
    return result


def _estimate_delivery_eta_min(dist_km: float, osrm_duration_sec: Optional[float] = None) -> int:
    """
    Computes realistic urban delivery ETA (minutes) from road distance and OSRM duration.
    Accounts for city traffic, signals, and turns (~22 km/h effective urban speed).
    """
    if dist_km <= 0.05:
        return 1
    urban_speed_min = (dist_km / 22.0) * 60.0 + 2.0
    if osrm_duration_sec is not None and osrm_duration_sec > 0:
        osrm_adjusted = (osrm_duration_sec / 60.0) * 1.45 + 2.0
        return max(2, int(round(max(urban_speed_min, osrm_adjusted))))
    return max(2, int(round(urban_speed_min)))


def get_road_distance_and_eta_osrm(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> Tuple[float, int, str]:
    """
    Computes road-network driving distance (km) and ETA (minutes) via public OSRM API
    (no API key required). Falls back to Haversine * 1.25 if OSRM is unavailable.
    """
    if abs(lat1 - lat2) < 0.0001 and abs(lon1 - lon2) < 0.0001:
        return 0.0, 1, "osrm"

    key = f"{round(lat1, 4)},{round(lon1, 4)}->{round(lat2, 4)},{round(lon2, 4)}"
    now = time.time()
    cached = _ROUTE_CACHE.get(key)
    if cached and (now - cached[0]) < _ROUTE_TTL_SECONDS:
        return cached[1]

    try:
        url = (
            f"https://router.project-osrm.org/route/v1/driving/"
            f"{lon1},{lat1};{lon2},{lat2}?overview=false"
        )
        req = urllib.request.Request(url, headers={"User-Agent": _NOMINATIM_USER_AGENT})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        routes = payload.get("routes") or []
        if payload.get("code") == "Ok" and routes:
            dist_km = round(float(routes[0]["distance"]) / 1000.0, 2)
            eta_min = _estimate_delivery_eta_min(dist_km, float(routes[0]["duration"]))
            res = (dist_km, eta_min, "osrm")
            _ROUTE_CACHE[key] = (now, res)
            return res
    except Exception as exc:
        logger.debug(f"OSRM route lookup failed ({key}): {exc}")

    # Haversine fallback with 1.25x urban road factor
    road_km = round(haversine_km(lat1, lon1, lat2, lon2) * 1.25, 2)
    eta_min = _estimate_delivery_eta_min(road_km)
    res = (road_km, eta_min, "haversine")
    _ROUTE_CACHE[key] = (now, res)
    return res


def compute_delivery_distances(
    partner_lat: Optional[float],
    partner_lng: Optional[float],
    pickup_lat: Optional[float],
    pickup_lng: Optional[float],
    pickup_address: Optional[str],
    drop_lat: Optional[float],
    drop_lng: Optional[float],
    drop_address: Optional[str],
    pickup_pincode: Optional[str] = None,
    drop_pincode: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resolves missing pickup/drop coordinates via Nominatim and computes OSRM road
    distances & ETAs for (partner -> pickup), (partner -> drop), and (pickup -> drop).
    """
    p_lat, p_lng = pickup_lat, pickup_lng
    if p_lat is None or p_lng is None:
        geo_p = geocode_address_nominatim(pickup_address, pickup_pincode)
        if geo_p:
            p_lat, p_lng = geo_p

    d_lat, d_lng = drop_lat, drop_lng
    if d_lat is None or d_lng is None:
        geo_d = geocode_address_nominatim(drop_address, drop_pincode)
        if geo_d:
            d_lat, d_lng = geo_d

    pickup_dist_km: Optional[float] = None
    pickup_eta_min: Optional[int] = None
    drop_dist_km: Optional[float] = None
    drop_eta_min: Optional[int] = None
    route_dist_km: Optional[float] = None
    route_eta_min: Optional[int] = None
    sources = set()

    if partner_lat is not None and partner_lng is not None and p_lat is not None and p_lng is not None:
        pickup_dist_km, pickup_eta_min, src = get_road_distance_and_eta_osrm(
            float(partner_lat), float(partner_lng), float(p_lat), float(p_lng)
        )
        sources.add(src)

    if partner_lat is not None and partner_lng is not None and d_lat is not None and d_lng is not None:
        drop_dist_km, drop_eta_min, src = get_road_distance_and_eta_osrm(
            float(partner_lat), float(partner_lng), float(d_lat), float(d_lng)
        )
        sources.add(src)

    if p_lat is not None and p_lng is not None and d_lat is not None and d_lng is not None:
        route_dist_km, route_eta_min, src = get_road_distance_and_eta_osrm(
            float(p_lat), float(p_lng), float(d_lat), float(d_lng)
        )
        sources.add(src)

    source = "osrm" if "osrm" in sources else ("haversine" if sources else None)

    return {
        "pickupLat": p_lat,
        "pickupLng": p_lng,
        "dropLat": d_lat,
        "dropLng": d_lng,
        "pickupDistanceKm": pickup_dist_km,
        "pickupEtaMin": pickup_eta_min,
        "dropDistanceKm": drop_dist_km,
        "dropEtaMin": drop_eta_min,
        "routeDistanceKm": route_dist_km,
        "routeEtaMin": route_eta_min,
        "distanceSource": source,
    }


def _format_osrm_maneuver(step: Dict[str, Any]) -> str:
    """Formats a human-readable turn-by-turn instruction from an OSRM route step."""
    maneuver = step.get("maneuver") or {}
    m_type = str(maneuver.get("type") or "continue").replace("_", " ").strip()
    modifier = str(maneuver.get("modifier") or "").replace("_", " ").strip()
    road_name = str(step.get("name") or "").strip()

    if m_type == "depart":
        base = f"Head {modifier}".strip() if modifier else "Start"
    elif m_type == "arrive":
        base = "Arrive at destination"
    elif modifier:
        base = f"{m_type.capitalize()} {modifier}"
    else:
        base = m_type.capitalize()

    if road_name and m_type != "arrive":
        return f"{base} onto {road_name}"
    return base


def get_osrm_route_details(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> Dict[str, Any]:
    """
    Fetches full OSRM driving route geometry ([lat, lng] polyline) and turn-by-turn
    steps without any API key. Falls back to a direct 2-point line + Haversine if OSRM fails.
    """
    try:
        url = (
            f"https://router.project-osrm.org/route/v1/driving/"
            f"{lon1},{lat1};{lon2},{lat2}?overview=full&geometries=geojson&steps=true"
        )
        req = urllib.request.Request(url, headers={"User-Agent": _NOMINATIM_USER_AGENT})
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        routes = payload.get("routes") or []
        if payload.get("code") == "Ok" and routes:
            route = routes[0]
            dist_km = round(float(route["distance"]) / 1000.0, 2)
            eta_min = _estimate_delivery_eta_min(dist_km, float(route["duration"]))
            coords_raw = (route.get("geometry") or {}).get("coordinates") or []
            polyline = [[float(c[1]), float(c[0])] for c in coords_raw if len(c) >= 2]
            steps_out = []
            for leg in (route.get("legs") or []):
                for st in (leg.get("steps") or []):
                    steps_out.append({
                        "instruction": _format_osrm_maneuver(st),
                        "roadName": str(st.get("name") or ""),
                        "distanceMeters": int(round(float(st.get("distance") or 0))),
                        "durationSeconds": int(round(float(st.get("duration") or 0))),
                        "maneuverType": str((st.get("maneuver") or {}).get("type") or ""),
                        "modifier": str((st.get("maneuver") or {}).get("modifier") or ""),
                    })
            return {
                "distanceKm": dist_km,
                "etaMin": eta_min,
                "source": "osrm",
                "polyline": polyline if polyline else [[lat1, lon1], [lat2, lon2]],
                "steps": steps_out,
            }
    except Exception as exc:
        logger.debug(f"OSRM full route lookup failed: {exc}")

    road_km = round(haversine_km(lat1, lon1, lat2, lon2) * 1.25, 2)
    eta_min = _estimate_delivery_eta_min(road_km)
    return {
        "distanceKm": road_km,
        "etaMin": eta_min,
        "source": "haversine",
        "polyline": [[lat1, lon1], [lat2, lon2]],
        "steps": [
            {
                "instruction": "Proceed toward destination",
                "roadName": "",
                "distanceMeters": int(round(road_km * 1000)),
                "durationSeconds": eta_min * 60,
                "maneuverType": "depart",
                "modifier": "",
            }
        ],
    }
