"""Geospatial intelligence router: verified institutions, privacy-coarsened donor clusters, radius search."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.common.config import get_settings
from app.common.db import TableStore, get_store
from app.common.enums import BloodGroup, VerificationStatus
from app.common.geohash import approximate_cell_center, estimated_travel_minutes, haversine_km
from app.institutions.router import compute_freshness

router = APIRouter(prefix="/geospatial", tags=["Geospatial Intelligence"])


@router.get("/overview")
def get_geospatial_overview(
    lat: float = Query(default=26.7588, ge=-90, le=90),
    lon: float = Query(default=83.3697, ge=-180, le=180),
    radiusKm: float = Query(default=25.0, ge=1, le=100),
    bloodGroup: BloodGroup | None = None,
    store: TableStore = Depends(get_store),
) -> dict:
    """Return map layers distinguishing verified blood banks from anonymised donor clusters."""
    settings = get_settings()

    # Layer 1: Verified institutions with freshness-aware stock summary
    inst_items = store.query_gsi(
        "GSI3", "GSI3PK", f"INSTITUTION#{VerificationStatus.APPROVED.value}"
    )
    institutions = []
    for inst in inst_items:
        dist = haversine_km(lat, lon, inst["lat"], inst["lon"])
        if dist > radiusKm:
            continue
        inv = store.query_pk(f"INSTITUTION#{inst['institutionId']}", sk_prefix="STOCK#")
        total_units = sum(int(i.get("availableUnits", 0)) for i in inv)
        latest_update = max((i["updatedAt"] for i in inv), default=inst["updatedAt"])
        institutions.append(
            {
                "institutionId": inst["institutionId"],
                "name": inst["name"],
                "type": inst["type"],
                "lat": inst["lat"],
                "lon": inst["lon"],
                "distanceKm": dist,
                "estimatedTravelMinutes": estimated_travel_minutes(dist),
                "totalUnits": total_units,
                "freshness": compute_freshness(latest_update),
                "hours": inst.get("hours", "24×7"),
                "verified": True,
            }
        )
    institutions.sort(key=lambda x: x["distanceKm"])

    # Layer 2: Privacy-preserving donor clusters coarsened to geohash cell centres
    donor_items = store.scan_entity("DonorProfile", limit=500)
    clusters: dict[str, dict] = {}
    for d in donor_items:
        if not d.get("availability", False):
            continue
        if bloodGroup and d.get("bloodGroup") != bloodGroup.value:
            continue
        dist = haversine_km(lat, lon, float(d["lat"]), float(d["lon"]))
        if dist > radiusKm:
            continue
        cell = d["locationCell"]
        c_lat, c_lon = approximate_cell_center(float(d["lat"]), float(d["lon"]), settings.geohash_precision)
        if cell not in clusters:
            clusters[cell] = {
                "locationCell": cell,
                "centerLat": c_lat,
                "centerLon": c_lon,
                "availableDonorCount": 0,
                "bloodGroups": {},
                "approxDistanceKm": haversine_km(lat, lon, c_lat, c_lon),
            }
        clusters[cell]["availableDonorCount"] += 1
        bg = d["bloodGroup"]
        clusters[cell]["bloodGroups"][bg] = clusters[cell]["bloodGroups"].get(bg, 0) + 1

    return {
        "origin": {"lat": lat, "lon": lon},
        "radiusKm": radiusKm,
        "provider": "amazon-location-ready (geohash fallback active locally)",
        "institutions": institutions,
        "donorClusters": sorted(clusters.values(), key=lambda c: c["approxDistanceKm"]),
        "privacyNotice": (
            "Donor pins are aggregated to ~5 km geohash cell centres. Exact residential "
            "locations are never exposed on maps."
        ),
    }
