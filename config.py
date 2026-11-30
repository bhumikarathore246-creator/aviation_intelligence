"""Configuration constants for the Aviation Intelligence Platform."""

DEFAULT_AIRPORTS = {
    "VIDP — Delhi": "VIDP",
    "VABB — Mumbai": "VABB",
    "VOBL — Bengaluru": "VOBL",
    "VECC — Kolkata": "VECC",
    "VOMM — Chennai": "VOMM",
    "VIJP — Jaipur": "VIJP",
}

DARK_MAP_STYLE = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"

MAP_REGIONS = {
    "World": {
        "label": "World View",
        "latitude": 20.0,
        "longitude": 10.0,
        "zoom": 1.6,
        "min_zoom": 1.0,
        "max_zoom": 14.0,
    },
    "India": {
        "label": "India View",
        "latitude": 22.0,
        "longitude": 79.0,
        "zoom": 4.2,
        "min_zoom": 3.0,
        "max_zoom": 14.0,
        "bounds": {
            "lat_min": 5.5,
            "lat_max": 37.5,
            "lon_min": 67.0,
            "lon_max": 98.5,
        },
    },
}
