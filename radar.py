"""Flight radar map preparation, icon atlas generation, search, filtering, and PyDeck construction."""

import base64
import io
import math
from functools import lru_cache
import pandas as pd
import pydeck as pdk
from PIL import Image, ImageDraw
from config import DARK_MAP_STYLE, MAP_REGIONS

ICON_SIZE = 128


def _draw_aircraft_sprite(draw, x_offset, fill_rgba, outline_rgba, accent_rgba):
    """Draw a crisp top-down commercial jet pointing North (0 deg) inside a 128x128 tile."""
    ox = x_offset
    # Sleek jet silhouette (fuselage, swept wings, horizontal stabilizer)
    jet_poly = [
        (ox + 64, 8),     # nose
        (ox + 72, 24),    # forward fuselage right
        (ox + 73, 46),    # wing root leading right
        (ox + 118, 76),   # right wingtip leading
        (ox + 118, 88),   # right wingtip trailing
        (ox + 73, 73),    # wing root trailing right
        (ox + 71, 98),    # aft fuselage right
        (ox + 92, 114),   # right tailplane leading
        (ox + 92, 122),   # right tailplane trailing
        (ox + 68, 114),   # tailcone right
        (ox + 64, 121),   # exhaust tip
        (ox + 60, 114),   # tailcone left
        (ox + 36, 122),   # left tailplane trailing
        (ox + 36, 114),   # left tailplane leading
        (ox + 57, 98),    # aft fuselage left
        (ox + 55, 73),    # wing root trailing left
        (ox + 10, 88),    # left wingtip trailing
        (ox + 10, 76),    # left wingtip leading
        (ox + 55, 46),    # wing root leading left
        (ox + 56, 24),    # forward fuselage left
    ]
    draw.polygon(jet_poly, fill=fill_rgba, outline=outline_rgba, width=4)

    # Cockpit windshield & fuselage spine highlight
    cockpit = [(ox + 64, 16), (ox + 68, 25), (ox + 64, 29), (ox + 60, 25)]
    draw.polygon(cockpit, fill=accent_rgba)
    draw.line([(ox + 64, 34), (ox + 64, 108)], fill=accent_rgba, width=2)


@lru_cache(maxsize=1)
def build_aircraft_icon_atlas():
    """Create a PNG sprite sheet and Deck.GL icon_mapping for live, demo, and selected aircraft."""
    atlas = Image.new("RGBA", (ICON_SIZE * 3, ICON_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(atlas)

    # 0: Live aircraft — Aviation radar gold (#FACC15)
    _draw_aircraft_sprite(
        draw,
        x_offset=0,
        fill_rgba=(250, 204, 21, 255),
        outline_rgba=(15, 23, 42, 255),
        accent_rgba=(254, 249, 195, 230),
    )
    # 1: Demo aircraft — Sky cyan (#38BDF8)
    _draw_aircraft_sprite(
        draw,
        x_offset=ICON_SIZE,
        fill_rgba=(56, 189, 248, 255),
        outline_rgba=(15, 23, 42, 255),
        accent_rgba=(224, 242, 254, 230),
    )
    # 2: Selected / searched aircraft — High-contrast radar coral-orange (#FF6B35)
    _draw_aircraft_sprite(
        draw,
        x_offset=ICON_SIZE * 2,
        fill_rgba=(255, 107, 53, 255),
        outline_rgba=(255, 255, 255, 255),
        accent_rgba=(255, 247, 237, 245),
    )

    buffer = io.BytesIO()
    atlas.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    atlas_uri = f"data:image/png;base64,{encoded}"

    icon_mapping = {
        "live": {
            "x": 0,
            "y": 0,
            "width": ICON_SIZE,
            "height": ICON_SIZE,
            "anchorX": ICON_SIZE // 2,
            "anchorY": ICON_SIZE // 2,
            "mask": False,
        },
        "demo": {
            "x": ICON_SIZE,
            "y": 0,
            "width": ICON_SIZE,
            "height": ICON_SIZE,
            "anchorX": ICON_SIZE // 2,
            "anchorY": ICON_SIZE // 2,
            "mask": False,
        },
        "selected": {
            "x": ICON_SIZE * 2,
            "y": 0,
            "width": ICON_SIZE,
            "height": ICON_SIZE,
            "anchorX": ICON_SIZE // 2,
            "anchorY": ICON_SIZE // 2,
            "mask": False,
        },
    }
    return atlas_uri, icon_mapping


def _safe_float(val):
    if val is None or pd.isna(val):
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _safe_str(val, fallback="N/A"):
    if val is None or (isinstance(val, float) and math.isnan(val)) or pd.isna(val):
        return fallback
    text = str(val).strip()
    return text if text and text.lower() != "nan" else fallback


def format_heading_compass(heading):
    """Format numeric degrees as compass bearing without inventing missing values."""
    num = _safe_float(heading)
    if num is None:
        return "N/A"
    deg = num % 360.0
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    cardinal = dirs[int((deg + 22.5) // 45) % 8]
    return f"{deg:05.1f}° ({cardinal})"


def valid_coordinate_rows(df):
    """Return copy of df with finite, in-bounds numeric latitude and longitude."""
    if df is None or df.empty:
        return pd.DataFrame(columns=df.columns if df is not None else [])
    out = df.copy()
    out["latitude"] = pd.to_numeric(out.get("latitude"), errors="coerce")
    out["longitude"] = pd.to_numeric(out.get("longitude"), errors="coerce")
    finite_mask = (
        out["latitude"].notna()
        & out["longitude"].notna()
        & out["latitude"].between(-90.0, 90.0)
        & out["longitude"].between(-180.0, 180.0)
    )
    return out.loc[finite_mask].copy()


def filter_by_region(df, region="World"):
    """Filter aircraft with valid coordinates to the requested radar coverage region."""
    valid_df = valid_coordinate_rows(df)
    if valid_df.empty or region not in MAP_REGIONS:
        return valid_df
    bounds = MAP_REGIONS[region].get("bounds")
    if not bounds:
        return valid_df
    mask = (
        valid_df["latitude"].between(bounds["lat_min"], bounds["lat_max"])
        & valid_df["longitude"].between(bounds["lon_min"], bounds["lon_max"])
    )
    return valid_df.loc[mask].copy()


def search_aircraft(df, query):
    """Search aircraft by callsign or ICAO24 identifier (case-insensitive substring)."""
    if df is None or df.empty:
        return pd.DataFrame(columns=df.columns if df is not None else [])
    needle = (query or "").strip().casefold()
    if not needle:
        return df.iloc[0:0].copy()
    callsign_col = (
        df["callsign"].fillna("").astype(str).str.casefold()
        if "callsign" in df
        else pd.Series("", index=df.index)
    )
    icao_col = (
        df["icao24"].fillna("").astype(str).str.casefold()
        if "icao24" in df
        else pd.Series("", index=df.index)
    )
    mask = callsign_col.str.contains(needle, regex=False) | icao_col.str.contains(needle, regex=False)
    return df.loc[mask].copy()


def build_aircraft_uid(row, fallback_idx):
    """Build a deterministic identifier for selecting and highlighting an aircraft."""
    icao = _safe_str(row.get("icao24"), fallback="")
    callsign = _safe_str(row.get("callsign"), fallback="")
    lat = _safe_float(row.get("latitude"))
    lon = _safe_float(row.get("longitude"))
    coord_tag = f"{lat:.3f},{lon:.3f}" if lat is not None and lon is not None else str(fallback_idx)
    if icao:
        return f"{icao.lower()}::{coord_tag}"
    if callsign:
        return f"{callsign}::{coord_tag}"
    return f"row::{fallback_idx}"


def prepare_radar_dataframe(df, region="World", search_query="", selected_uid=None):
    """Prepare clean, JSON-safe aircraft records and metadata for PyDeck IconLayer."""
    region_df = filter_by_region(df, region=region)
    if region_df.empty:
        return region_df

    work = region_df.copy()
    for col in ["altitude_m", "speed_kmh", "heading"]:
        work[col] = pd.to_numeric(work.get(col), errors="coerce")

    work["aircraft_uid"] = [
        build_aircraft_uid(row, idx) for idx, row in work.iterrows()
    ]

    matched_uids = set()
    if (search_query or "").strip():
        matches = search_aircraft(work, search_query)
        matched_uids = {
            build_aircraft_uid(row, idx) for idx, row in matches.iterrows()
        }

    # Deck.GL IconLayer getAngle rotates counter-clockwise in degrees.
    # Our sprite points North (0 deg), so clockwise heading h maps to (360 - h) % 360.
    icon_types = []
    icon_angles = []
    icon_sizes = []
    tooltips = []
    is_selected_flags = []

    for _, row in work.iterrows():
        uid = row["aircraft_uid"]
        is_selected = (selected_uid is not None and uid == selected_uid) or (uid in matched_uids)
        is_demo = "DEMO" in _safe_str(row.get("source"), "").upper()
        if is_selected:
            icon_types.append("selected")
            icon_sizes.append(36)
        elif is_demo:
            icon_types.append("demo")
            icon_sizes.append(25)
        else:
            icon_types.append("live")
            icon_sizes.append(26)

        hdg = _safe_float(row.get("heading"))
        icon_angles.append(round((360.0 - (hdg % 360.0)) % 360.0, 2) if hdg is not None else 0.0)
        is_selected_flags.append(bool(is_selected))

        cs = _safe_str(row.get("callsign"), "N/A")
        icao = _safe_str(row.get("icao24"), "N/A")
        country = _safe_str(row.get("origin_country"), "N/A")
        alt = _safe_float(row.get("altitude_m"))
        spd = _safe_float(row.get("speed_kmh"))
        src = _safe_str(row.get("source"), "Unknown")
        alt_txt = f"{alt:,.0f} m" if alt is not None else "N/A"
        spd_txt = f"{spd:,.0f} km/h" if spd is not None else "N/A"
        hdg_txt = format_heading_compass(hdg)
        tooltips.append(
            f"Callsign: {cs} | ICAO24: {icao}\n"
            f"Country: {country}\n"
            f"Altitude: {alt_txt} | Speed: {spd_txt}\n"
            f"Heading: {hdg_txt}\n"
            f"Source: {src}"
        )

    work["icon_type"] = icon_types
    work["icon_angle"] = icon_angles
    work["icon_size"] = icon_sizes
    work["is_selected"] = is_selected_flags
    work["tooltip_text"] = tooltips
    return work


def dataframe_to_deck_records(df):
    """Convert DataFrame to a list of JSON-safe Python dicts (no NaN/inf/numpy scalars)."""
    if df is None or df.empty:
        return []
    records = []
    for _, row in df.iterrows():
        clean = {}
        for col, val in row.items():
            if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
                clean[col] = None
            elif pd.isna(val):
                clean[col] = None
            elif hasattr(val, "item"):
                py_val = val.item()
                if isinstance(py_val, float) and (math.isnan(py_val) or math.isinf(py_val)):
                    py_val = None
                clean[col] = py_val
            else:
                clean[col] = val
        records.append(clean)
    return records


def compute_radar_metrics(display_df, all_df, region="World"):
    """Compute summary card values safely from real dataset values."""
    region_df = filter_by_region(all_df, region=region)
    total_displayed = int(len(display_df)) if display_df is not None else 0

    avg_speed = None
    avg_altitude = None
    if display_df is not None and not display_df.empty:
        spd_series = pd.to_numeric(display_df.get("speed_kmh"), errors="coerce").dropna()
        alt_series = pd.to_numeric(display_df.get("altitude_m"), errors="coerce").dropna()
        if not spd_series.empty:
            avg_speed = float(spd_series.mean())
        if not alt_series.empty:
            avg_altitude = float(alt_series.mean())

    return {
        "total_displayed": total_displayed,
        "avg_speed_kmh": avg_speed,
        "avg_altitude_m": avg_altitude,
        "region_count": int(len(region_df)),
    }


def format_aircraft_details(row):
    """Return display-ready flight details dictionary without fabricating missing fields."""
    if row is None:
        return None
    lat = _safe_float(row.get("latitude"))
    lon = _safe_float(row.get("longitude"))
    alt = _safe_float(row.get("altitude_m"))
    spd = _safe_float(row.get("speed_kmh"))
    hdg = _safe_float(row.get("heading"))
    source = _safe_str(row.get("source"), "Unknown")
    is_demo = "DEMO" in source.upper()

    return {
        "uid": _safe_str(row.get("aircraft_uid"), ""),
        "callsign": _safe_str(row.get("callsign"), "N/A"),
        "icao24": _safe_str(row.get("icao24"), "N/A"),
        "origin_country": _safe_str(row.get("origin_country"), "N/A"),
        "latitude": f"{lat:.4f}°" if lat is not None else "N/A",
        "longitude": f"{lon:.4f}°" if lon is not None else "N/A",
        "altitude": f"{alt:,.0f} m ({alt * 3.28084:,.0f} ft)" if alt is not None else "N/A",
        "speed": f"{spd:,.1f} km/h ({spd * 0.539957:,.0f} kt)" if spd is not None else "N/A",
        "heading": format_heading_compass(hdg),
        "source": source,
        "is_demo": is_demo,
    }


def build_radar_deck(radar_df, latitude, longitude, zoom, map_style=DARK_MAP_STYLE):
    """Build a valid PyDeck Deck object with rotated PNG aircraft icons and safe JSON serialization."""
    atlas_uri, icon_mapping = build_aircraft_icon_atlas()
    records = dataframe_to_deck_records(radar_df)
    selected_records = [r for r in records if r.get("is_selected")]

    layers = []
    if selected_records:
        ring_layer = pdk.Layer(
            "ScatterplotLayer",
            id="selected_aircraft_ring",
            data=selected_records,
            get_position="[longitude, latitude]",
            get_radius=45000,
            radius_min_pixels=22,
            radius_max_pixels=36,
            filled=False,
            stroked=True,
            get_line_color=[255, 107, 53, 235],
            line_width_min_pixels=3,
            pickable=False,
        )
        layers.append(ring_layer)

    aircraft_layer = pdk.Layer(
        "IconLayer",
        id="aircraft_radar_layer",
        data=records,
        # IMPORTANT: Wrap data URI with pdk.types.String(..., quote_type="") so PyDeck
        # does not prepend "@@=", which otherwise causes DeckGLJsonChart "Unexpected ':' at character 4".
        icon_atlas=pdk.types.String(atlas_uri, quote_type=""),
        icon_mapping=icon_mapping,
        get_icon="icon_type",
        get_position="[longitude, latitude]",
        get_angle="icon_angle",
        get_size="icon_size",
        size_scale=1,
        size_min_pixels=18,
        size_max_pixels=40,
        billboard=True,
        pickable=True,
        auto_highlight=True,
        highlight_color=[255, 255, 255, 90],
    )
    layers.append(aircraft_layer)

    view_state = pdk.ViewState(
        latitude=float(latitude),
        longitude=float(longitude),
        zoom=float(zoom),
        pitch=0,
        bearing=0,
    )

    return pdk.Deck(
        layers=layers,
        initial_view_state=view_state,
        views=[pdk.View("MapView", controller=True)],
        map_style=map_style,
        tooltip={
            "text": "{tooltip_text}",
            "style": {
                "backgroundColor": "#0F172A",
                "color": "#F8FAFC",
                "border": "1px solid #38BDF8",
                "fontSize": "12px",
                "borderRadius": "6px",
            },
        },
    )
