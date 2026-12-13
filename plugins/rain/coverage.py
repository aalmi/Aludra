"""Where the precipitation radar of the Deutscher Wetterdienst sees: around its 17 radars.

The grid of the radar product is a rectangle far larger than what the radars cover, and a pixel
nobody measures reads 0 like a dry one. Whether a place is covered therefore cannot be told
from an answer. It is decided here from the sites of the radars (README.md, "Coverage").
"""

from __future__ import annotations

import math

# Latitude and longitude (WGS 84) of the radars: "Metadaten zu den Radaren des Radarverbunds
# des DWD", as of 25 April 2018.
RADAR_SITES: tuple[tuple[float, float], ...] = (
    (53.564011, 6.748292),  # ASR Borkum
    (54.004381, 10.046899),  # Boostedt
    (51.124639, 13.768639),  # Dresden
    (49.540667, 12.402788),  # Eisberg
    (51.405649, 6.967111),  # Essen
    (47.873611, 8.003611),  # Feldberg
    (51.311197, 8.801998),  # Flechtdorf
    (52.460083, 9.694533),  # Hannover
    (48.174705, 12.101779),  # Isen
    (48.042145, 10.219222),  # Memmingen
    (50.500114, 11.135034),  # Neuhaus
    (50.109656, 6.548328),  # Neuheilenbach
    (49.984745, 8.712933),  # Offenthal
    (52.648667, 13.858212),  # Prötzel
    (54.175660, 12.058076),  # Rostock
    (48.585379, 9.782675),  # Türkheim
    (52.160096, 11.176091),  # Ummendorf
)
# A place counts as covered up to this distance from a radar. Chosen with a margin: further
# out the beam is high above the ground and a single radar out of service leaves a gap.
RANGE_KM = 130.0
EARTH_RADIUS_KM = 6371.0


def distance_km(lat: float, lon: float, other_lat: float, other_lon: float) -> float:
    """Return the distance between two points on the globe along a great circle."""
    lat_a, lat_b = math.radians(lat), math.radians(other_lat)
    half_lat = (lat_b - lat_a) / 2
    half_lon = math.radians(other_lon - lon) / 2
    chord = math.sin(half_lat) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lon) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(chord))


def has_radar(lat: float, lon: float) -> bool:
    """Tell whether a place lies within the range of one of the radars."""
    return any(distance_km(lat, lon, *site) <= RANGE_KM for site in RADAR_SITES)
