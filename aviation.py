"""Flight and weather data retrieval helpers (OpenSky Network, AviationWeather.gov, and demo data)."""

import random
import requests
import pandas as pd

OPENSKY_URL = "https://opensky-network.org/api/states/all"
METAR_URL = "https://aviationweather.gov/api/data/metar"

AIRCRAFT_COLUMNS = [
    "icao24",
    "callsign",
    "origin_country",
    "longitude",
    "latitude",
    "altitude_m",
    "on_ground",
    "speed_kmh",
    "heading",
    "last_contact",
    "source",
]


def _clean_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def fetch_aircraft(limit=200):
    """Fetch current aircraft states from OpenSky. API access/rate limits may vary."""
    response = requests.get(
        OPENSKY_URL,
        timeout=15,
        headers={"User-Agent": "AviationIntelligenceEducationalDemo/1.0"},
    )
    response.raise_for_status()
    payload = response.json() or {}
    states = payload.get("states") or []
    rows = []
    for s in states[:limit]:
        # OpenSky state vector fields: [0]=icao24, [1]=callsign, [2]=origin_country,
        # [4]=last_contact, [5]=longitude, [6]=latitude, [7]=baro_altitude (m),
        # [8]=on_ground, [9]=velocity (m/s), [10]=true_track (degrees clockwise from north).
        icao24 = _clean_text(s[0] if len(s) > 0 else None)
        callsign = _clean_text(s[1] if len(s) > 1 else None)
        velocity = s[9] if len(s) > 9 else None
        rows.append(
            {
                "icao24": icao24.lower() if icao24 else None,
                "callsign": callsign,
                "origin_country": s[2] if len(s) > 2 else None,
                "longitude": s[5] if len(s) > 5 else None,
                "latitude": s[6] if len(s) > 6 else None,
                "altitude_m": s[7] if len(s) > 7 else None,
                "on_ground": s[8] if len(s) > 8 else None,
                "speed_kmh": round(velocity * 3.6, 1) if velocity is not None else None,
                "heading": s[10] if len(s) > 10 else None,
                "last_contact": s[4] if len(s) > 4 else None,
                "source": "OpenSky",
            }
        )
    return pd.DataFrame(rows, columns=AIRCRAFT_COLUMNS)


def fetch_metar(airport_code):
    """Fetch latest METAR report for an ICAO station code."""
    response = requests.get(
        METAR_URL,
        params={"ids": airport_code, "format": "json", "taf": "false", "hours": 3},
        timeout=15,
        headers={"User-Agent": "AviationIntelligenceEducationalDemo/1.0"},
    )
    response.raise_for_status()
    if not response.text.strip():  # API returns an empty body (HTTP 204) when no report exists
        return []
    data = response.json()
    if not data:
        return []
    row = data[0]
    return [
        {
            "station": row.get("icaoId", airport_code),
            "temp_c": row.get("temp"),
            "wind_kt": row.get("wspd"),
            # AviationWeather.gov reports visibility in statute miles (e.g. 6 or "10+").
            "visibility_sm": row.get("visib"),
            "clouds": ", ".join(
                f"{c.get('cover', '')} {c.get('base', '')}".strip()
                for c in (row.get("clouds") or [])
            )
            or "Not reported",
            "raw": row.get("rawOb", "No raw METAR"),
            "observed": row.get("obsTime"),
        }
    ]


def sample_aircraft(limit=200):
    """Generate clearly labeled simulated records across India and global hubs for offline/demo mode."""
    rng = random.Random(42)  # local generator: does not disturb global random state
    hubs = [
        # India hubs (ensures India View is populated and visually clear in Demo mode)
        (28.56, 77.10, "India"),       # Delhi
        (19.09, 72.87, "India"),       # Mumbai
        (13.20, 77.70, "India"),       # Bengaluru
        (22.65, 88.45, "India"),       # Kolkata
        (12.99, 80.17, "India"),       # Chennai
        (17.24, 78.43, "India"),       # Hyderabad
        (26.82, 75.81, "India"),       # Jaipur
        # Global hubs
        (25.25, 55.36, "United Arab Emirates"),
        (51.47, -0.45, "United Kingdom"),
        (50.03, 8.56, "Germany"),
        (40.64, -73.78, "United States"),
        (33.94, -118.41, "United States"),
        (1.36, 103.99, "Singapore"),
        (35.55, 139.78, "Japan"),
        (-33.94, 151.18, "Australia"),
        (-23.43, -46.47, "Brazil"),
    ]
    count = min(max(int(limit), 0), 100)
    rows = []
    for i in range(count):
        lat, lon, country = hubs[i % len(hubs)]
        rows.append(
            {
                "icao24": f"sim{i + 1:03x}",
                "callsign": f"DEMO{i + 1:03d}",
                "origin_country": country,
                "latitude": round(lat + rng.uniform(-2.2, 2.2), 4),
                "longitude": round(lon + rng.uniform(-2.2, 2.2), 4),
                "altitude_m": rng.randint(1800, 12200),
                "on_ground": False,
                "speed_kmh": rng.randint(360, 920),
                "heading": rng.randint(0, 359),
                "last_contact": None,
                "source": "SIMULATED DEMO",
            }
        )
    return pd.DataFrame(rows, columns=AIRCRAFT_COLUMNS)


def sample_metar(airport_code):
    """Return clearly labeled simulated METAR data when live weather API is unavailable."""
    return {
        "station": airport_code,
        "temp_c": 28,
        "wind_kt": 8,
        "visibility_sm": 6,
        "clouds": "Demo: FEW 2500",
        "raw": "DEMO DATA ONLY — not an actual METAR report",
        "observed": None,
    }
