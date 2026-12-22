"""Pure-Python Geohash encoding/decoding, neighbor discovery, and Haversine distance.

Used for DynamoDB GSI1 cell-based geospatial discovery without exposing exact donor
coordinates to requesters.
"""

import math

_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_DECODE_MAP = {ch: idx for idx, ch in enumerate(_BASE32)}

# Approximate half-width of a geohash cell in km per precision level
_CELL_RADIUS_KM = {
    1: 2500.0,
    2: 630.0,
    3: 78.0,
    4: 20.0,
    5: 2.5,
    6: 0.61,
    7: 0.076,
}


def encode(lat: float, lon: float, precision: int = 5) -> str:
    """Encode latitude/longitude into a base32 geohash string."""
    lat_interval = [-90.0, 90.0]
    lon_interval = [-180.0, 180.0]
    geohash: list[str] = []
    bits = [16, 8, 4, 2, 1]
    bit = 0
    ch = 0
    even = True

    while len(geohash) < precision:
        if even:
            mid = (lon_interval[0] + lon_interval[1]) / 2
            if lon >= mid:
                ch |= bits[bit]
                lon_interval[0] = mid
            else:
                lon_interval[1] = mid
        else:
            mid = (lat_interval[0] + lat_interval[1]) / 2
            if lat >= mid:
                ch |= bits[bit]
                lat_interval[0] = mid
            else:
                lat_interval[1] = mid
        even = not even
        if bit < 4:
            bit += 1
        else:
            geohash.append(_BASE32[ch])
            bit = 0
            ch = 0

    return "".join(geohash)


def decode_bounds(geohash: str) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) for a geohash cell."""
    lat_interval = [-90.0, 90.0]
    lon_interval = [-180.0, 180.0]
    even = True

    for char in geohash.lower():
        cd = _DECODE_MAP[char]
        for mask in (16, 8, 4, 2, 1):
            if even:
                mid = (lon_interval[0] + lon_interval[1]) / 2
                if cd & mask:
                    lon_interval[0] = mid
                else:
                    lon_interval[1] = mid
            else:
                mid = (lat_interval[0] + lat_interval[1]) / 2
                if cd & mask:
                    lat_interval[0] = mid
                else:
                    lat_interval[1] = mid
            even = not even

    return lat_interval[0], lat_interval[1], lon_interval[0], lon_interval[1]


def decode(geohash: str) -> tuple[float, float]:
    """Return the center (lat, lon) of a geohash cell."""
    min_lat, max_lat, min_lon, max_lon = decode_bounds(geohash)
    return (min_lat + max_lat) / 2.0, (min_lon + max_lon) / 2.0


def cells_within_radius(lat: float, lon: float, radius_km: float, precision: int = 5) -> list[str]:
    """Return unique geohash cells covering a circular search area around (lat, lon)."""
    min_lat, max_lat, min_lon, max_lon = decode_bounds(encode(lat, lon, precision))
    lat_step = max_lat - min_lat
    lon_step = max_lon - min_lon

    lat_deg_span = radius_km / 111.0
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    lon_deg_span = radius_km / (111.0 * cos_lat)

    lat_steps = max(1, math.ceil(lat_deg_span / lat_step))
    lon_steps = max(1, math.ceil(lon_deg_span / lon_step))

    # Bound cell grid to avoid runaway fan-out in extreme radii
    lat_steps = min(lat_steps, 10)
    lon_steps = min(lon_steps, 10)

    cells: set[str] = set()
    for d_lat in range(-lat_steps, lat_steps + 1):
        sample_lat = max(-89.9, min(89.9, lat + d_lat * lat_step))
        for d_lon in range(-lon_steps, lon_steps + 1):
            sample_lon = ((lon + d_lon * lon_step + 180.0) % 360.0) - 180.0
            cells.add(encode(sample_lat, sample_lon, precision))

    return sorted(cells)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS-84 coordinates in kilometres."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def approximate_cell_center(lat: float, lon: float, precision: int = 5) -> tuple[float, float]:
    """Coarsen exact coordinates to cell center for privacy-preserving map clusters."""
    cell_lat, cell_lon = decode(encode(lat, lon, precision))
    return round(cell_lat, 4), round(cell_lon, 4)


def estimated_travel_minutes(distance_km: float) -> int:
    """Rough urban/semi-urban travel ETA estimate in minutes (non-routing fallback)."""
    avg_speed_kmh = 26.0
    return max(5, round((distance_km / avg_speed_kmh) * 60 + 5))
