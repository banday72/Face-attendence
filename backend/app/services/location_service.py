from __future__ import annotations

import math
from dataclasses import dataclass

from app.core.errors import AppError
from app.models import AttendanceSession

EARTH_RADIUS_METERS = 6_371_000.0
SESSION_LOCATION_RADIUS_METERS = 55.0


@dataclass(frozen=True)
class LocationResult:
    status: str
    distance_meters: float | None
    radius_meters: float | None


def haversine_distance(latitude1: float, longitude1: float, latitude2: float, longitude2: float) -> float:
    phi1, phi2 = math.radians(latitude1), math.radians(latitude2)
    delta_phi = math.radians(latitude2 - latitude1)
    delta_lambda = math.radians(longitude2 - longitude1)
    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_METERS * math.asin(math.sqrt(a))


def effective_radius(session: AttendanceSession) -> float:
    if session.location_radius_meters is not None:
        return float(session.location_radius_meters)
    return SESSION_LOCATION_RADIUS_METERS


def verify_location(
    session: AttendanceSession,
    latitude: float | None,
    longitude: float | None,
    accuracy: float | None,
) -> LocationResult:
    if not session.require_location and not session.require_face:
        return LocationResult("not_required", None, None)

    radius = effective_radius(session)
    if latitude is None or longitude is None:
        raise AppError(
            422,
            "validation_error",
            "Location coordinates are required for this session",
            {"location_status": "unavailable"},
        )
    if accuracy is not None and accuracy > radius:
        raise AppError(
            422,
            "validation_error",
            "GPS accuracy is too low to verify session location",
            {"location_status": "unavailable", "accuracy": accuracy},
        )

    if session.start_latitude is not None and session.start_longitude is not None:
        center_latitude = float(session.start_latitude)
        center_longitude = float(session.start_longitude)
    elif session.classroom is not None:
        center_latitude = float(session.classroom.latitude)
        center_longitude = float(session.classroom.longitude)
    else:
        raise AppError(422, "validation_error", "Session location is not configured")
    distance = haversine_distance(latitude, longitude, center_latitude, center_longitude)
    if distance > radius:
        raise AppError(
            403,
            "location_out_of_range",
            "You are outside the 55-meter session radius",
            {
                "location_status": "out_of_range",
                "distance_meters": round(distance, 2),
                "radius_meters": radius,
            },
        )
    return LocationResult("verified", round(distance, 2), radius)
