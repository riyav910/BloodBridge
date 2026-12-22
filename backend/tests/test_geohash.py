"""Tests for geohash encoding, neighbor cell expansion, and Haversine distances."""

from app.common.geohash import cells_within_radius, decode, encode, haversine_km


def test_geohash_roundtrip_gorakhpur() -> None:
    lat, lon = 26.7588, 83.3697
    gh = encode(lat, lon, precision=5)
    assert len(gh) == 5
    d_lat, d_lon = decode(gh)
    assert abs(d_lat - lat) < 0.05
    assert abs(d_lon - lon) < 0.05


def test_cells_within_radius_includes_center() -> None:
    lat, lon = 26.7588, 83.3697
    center = encode(lat, lon, precision=5)
    cells = cells_within_radius(lat, lon, radius_km=10.0, precision=5)
    assert center in cells
    assert len(cells) >= 9


def test_haversine_distance_reasonable() -> None:
    # District Hospital to BRD Medical College, Gorakhpur (~6.5 km)
    dist = haversine_km(26.7588, 83.3697, 26.8126, 83.3948)
    assert 5.0 <= dist <= 8.0
