"""Aviation Intelligence Platform — Streamlit Dashboard with Professional Flight Radar."""

import inspect
from datetime import datetime
import plotly.express as px
import streamlit as st

from analytics import (
    airport_summary,
    enrich_flights,
    load_history,
    save_snapshot,
    simple_delay_risk,
)
from aviation import fetch_aircraft, fetch_metar, sample_aircraft, sample_metar
from config import DARK_MAP_STYLE, DEFAULT_AIRPORTS, MAP_REGIONS
from radar import (
    build_radar_deck,
    compute_radar_metrics,
    filter_by_region,
    format_aircraft_details,
    prepare_radar_dataframe,
    search_aircraft,
    valid_coordinate_rows,
)


def _stretch_kwargs(fn):
    """Return full-width kwargs compatible with both older and newer Streamlit versions."""
    try:
        params = inspect.signature(fn).parameters
        if "width" in params:
            return {"width": "stretch"}
        if "use_container_width" in params:
            return {"use_container_width": True}
    except Exception:
        pass
    return {}


def _supports_pydeck_selection():
    try:
        params = inspect.signature(st.pydeck_chart).parameters
        return "on_select" in params and "selection_mode" in params
    except Exception:
        return False


def _format_visibility(weather_dict):
    """Format METAR visibility without assuming wrong units."""
    if not weather_dict:
        return "N/A"
    if weather_dict.get("visibility_sm") is not None:
        return f"{weather_dict['visibility_sm']} SM"
    if weather_dict.get("visibility_m") is not None:
        return f"{weather_dict['visibility_m']} m"
    if weather_dict.get("visibility") is not None:
        return str(weather_dict["visibility"])
    return "N/A"


def _extract_clicked_uid(chart_state):
    """Read selected aircraft_uid from Streamlit PydeckState safely."""
    if not chart_state:
        return None
    try:
        selection = chart_state.get("selection") if isinstance(chart_state, dict) else getattr(chart_state, "selection", None)
        if not selection:
            return None
        objects = selection.get("objects") if isinstance(selection, dict) else getattr(selection, "objects", None)
        if not objects:
            return None
        layer_objs = objects.get("aircraft_radar_layer") or []
        if layer_objs and isinstance(layer_objs[0], dict):
            return layer_objs[0].get("aircraft_uid")
    except Exception:
        return None
    return None


st.set_page_config(
    page_title="Aviation Intelligence Platform",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.1rem;
        padding-bottom: 1.5rem;
        max-width: 100%;
    }
    .radar-header-bar {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 0.75rem;
        padding: 0.75rem 1rem;
        margin-bottom: 0.75rem;
        background: linear-gradient(135deg, #0B1324 0%, #0F172A 100%);
        border: 1px solid #1E293B;
        border-radius: 10px;
    }
    .radar-title {
        font-size: 1.45rem;
        font-weight: 700;
        color: #F8FAFC;
        letter-spacing: 0.01em;
        margin: 0;
    }
    .radar-subtitle {
        font-size: 0.85rem;
        color: #94A3B8;
        margin: 0.15rem 0 0 0;
    }
    .status-pill {
        display: inline-block;
        padding: 0.28rem 0.7rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.04em;
        text-transform: uppercase;
    }
    .pill-live {
        background: rgba(16, 185, 129, 0.16);
        color: #34D399;
        border: 1px solid rgba(52, 211, 153, 0.35);
    }
    .pill-demo {
        background: rgba(56, 189, 248, 0.16);
        color: #38BDF8;
        border: 1px solid rgba(56, 189, 248, 0.35);
    }
    .pill-fallback {
        background: rgba(245, 158, 11, 0.18);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.4);
    }
    .kpi-card {
        background: #0F172A;
        border: 1px solid #1E293B;
        border-radius: 10px;
        padding: 0.75rem 0.95rem;
        margin-bottom: 0.5rem;
    }
    .kpi-label {
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #94A3B8;
        margin-bottom: 0.25rem;
    }
    .kpi-value {
        font-size: 1.4rem;
        font-weight: 700;
        color: #F8FAFC;
        line-height: 1.2;
    }
    .kpi-sub {
        font-size: 0.74rem;
        color: #64748B;
        margin-top: 0.15rem;
    }
    .flight-panel {
        background: #0B1324;
        border: 1px solid #1E293B;
        border-radius: 10px;
        padding: 0.95rem 1rem;
    }
    .flight-panel-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        border-bottom: 1px solid #1E293B;
        padding-bottom: 0.6rem;
        margin-bottom: 0.75rem;
    }
    .flight-callsign {
        font-size: 1.25rem;
        font-weight: 700;
        color: #F8FAFC;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    .flight-icao {
        font-size: 0.78rem;
        color: #94A3B8;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    .telemetry-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0.65rem;
        margin-top: 0.35rem;
    }
    .telemetry-cell {
        background: #111C33;
        border: 1px solid #1E293B;
        border-radius: 8px;
        padding: 0.5rem 0.65rem;
    }
    .telemetry-label {
        font-size: 0.68rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #94A3B8;
    }
    .telemetry-val {
        font-size: 0.92rem;
        font-weight: 600;
        color: #F1F5F9;
        margin-top: 0.1rem;
    }
    .radar-legend {
        display: flex;
        flex-wrap: wrap;
        gap: 1rem;
        align-items: center;
        font-size: 0.78rem;
        color: #94A3B8;
        padding: 0.35rem 0.1rem;
    }
    .legend-dot {
        display: inline-block;
        width: 10px;
        height: 10px;
        border-radius: 50%;
        margin-right: 0.35rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Radar & Feed Settings")
    data_mode = st.radio("Flight data source", ["Try Live API", "Demo Data"], index=0)
    airport_label = st.selectbox("Airport for METAR", list(DEFAULT_AIRPORTS.keys()), index=0)
    airport_code = DEFAULT_AIRPORTS[airport_label]
    max_aircraft = st.slider("Maximum aircraft rows", 50, 500, 200, 50)
    refresh = st.button("🔄 Refresh data", **_stretch_kwargs(st.button))
    st.markdown("---")
    st.caption(
        "Live feeds: OpenSky Network (aircraft states) & AviationWeather.gov (METAR). "
        "Demo mode displays clearly labeled simulated traffic."
    )


@st.cache_data(ttl=60, show_spinner=False)
def get_flights(mode, limit):
    fetched_at = datetime.now().strftime("%d %b %Y, %H:%M:%S")
    if "demo" in mode.lower():
        return sample_aircraft(limit), "Demo Data", False, fetched_at
    try:
        df = fetch_aircraft(limit=limit)
        if df is not None and not df.empty:
            return df, "OpenSky Network Live API", False, fetched_at
    except Exception as exc:
        return sample_aircraft(limit), f"Demo fallback (live API error: {exc})", True, fetched_at
    return sample_aircraft(limit), "Demo fallback (no live data returned)", True, fetched_at


@st.cache_data(ttl=300, show_spinner=False)
def get_weather(code):
    try:
        rows = fetch_metar(code)
        if rows:
            return rows[0], "AviationWeather.gov Live API"
    except Exception as exc:
        return sample_metar(code), f"Demo weather fallback (API error: {exc})"
    return sample_metar(code), "Demo weather fallback (no report returned)"


if refresh:
    get_flights.clear()
    get_weather.clear()

with st.spinner("Loading flight radar and aviation weather telemetry..."):
    flights_raw, flight_source, is_fallback, fetched_at = get_flights(data_mode, max_aircraft)
    weather, weather_source = get_weather(airport_code)

flights = enrich_flights(flights_raw)

# Persist each fresh fetch once per fetch signature (not on every map interaction).
snapshot_sig = (
    fetched_at,
    data_mode,
    max_aircraft,
    flight_source,
    len(flights),
)
if st.session_state.get("last_snapshot_sig") != snapshot_sig or refresh:
    if save_snapshot(flights):
        st.session_state["last_snapshot_sig"] = snapshot_sig

if is_fallback:
    pill_class = "pill-fallback"
    pill_text = "LIVE API UNAVAILABLE • DEMO FALLBACK"
elif "demo" in data_mode.lower():
    pill_class = "pill-demo"
    pill_text = "SIMULATED DEMO FEED"
else:
    pill_class = "pill-live"
    pill_text = "LIVE OPENSKY FEED"

st.markdown(
    f"""
    <div class="radar-header-bar">
        <div>
            <div class="radar-title">✈️ Aviation Intelligence Platform</div>
            <div class="radar-subtitle">
                Flight Radar Tracking • METAR Weather Intelligence • Airport Analytics • Delay-Risk Demo
            </div>
        </div>
        <div>
            <span class="status-pill {pill_class}">{pill_text}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if is_fallback:
    st.warning(
        f"Live OpenSky API is currently unreachable or returned no traffic ({flight_source}). "
        "Displaying clearly labeled **SIMULATED DEMO** aircraft so the radar remains operational."
    )
elif "demo" in data_mode.lower():
    st.info(
        "Demo mode active: aircraft shown are **SIMULATED DEMO** records across India and global hubs, not live flights."
    )

st.caption(
    f"Flight source: **{flight_source}** · Weather source: **{weather_source}** · Updated: {fetched_at}"
)

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["🗺️ Flight Map", "🌦️ Weather", "📊 Airport Analytics", "🤖 Delay-Risk Demo", "🧪 Data & Testing"]
)

with tab1:
    # Initialize radar view state
    if "radar_region_label" not in st.session_state:
        st.session_state["radar_region_label"] = "World View"
    if "radar_lat" not in st.session_state:
        st.session_state["radar_lat"] = MAP_REGIONS["World"]["latitude"]
    if "radar_lon" not in st.session_state:
        st.session_state["radar_lon"] = MAP_REGIONS["World"]["longitude"]
    if "radar_zoom" not in st.session_state:
        st.session_state["radar_zoom"] = MAP_REGIONS["World"]["zoom"]
    if "radar_fullscreen" not in st.session_state:
        st.session_state["radar_fullscreen"] = False
    if "selected_aircraft_uid" not in st.session_state:
        st.session_state["selected_aircraft_uid"] = None

    # Radar control bar: coverage switch, search, zoom controls, fullscreen
    ctrl_cols = st.columns([1.4, 2.3, 0.55, 0.55, 0.85, 0.95])
    with ctrl_cols[0]:
        region_label = st.radio(
            "Map coverage",
            ["World View", "India View"],
            horizontal=True,
            key="radar_region_radio",
        )
    region_key = "India" if region_label == "India View" else "World"
    region_cfg = MAP_REGIONS[region_key]

    if st.session_state.get("last_region_key") != region_key:
        st.session_state["last_region_key"] = region_key
        st.session_state["radar_lat"] = region_cfg["latitude"]
        st.session_state["radar_lon"] = region_cfg["longitude"]
        st.session_state["radar_zoom"] = region_cfg["zoom"]

    with ctrl_cols[1]:
        search_query = st.text_input(
            "Search aircraft (Callsign or ICAO24)",
            placeholder="e.g. DEMO001, sim001, AIC, 800...",
            key="radar_search_input",
        )

    with ctrl_cols[2]:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        if st.button("➕", help="Zoom in", **_stretch_kwargs(st.button)):
            st.session_state["radar_zoom"] = min(14.0, float(st.session_state["radar_zoom"]) + 1.0)
    with ctrl_cols[3]:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        if st.button("➖", help="Zoom out", **_stretch_kwargs(st.button)):
            st.session_state["radar_zoom"] = max(1.0, float(st.session_state["radar_zoom"]) - 1.0)
    with ctrl_cols[4]:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        if st.button("Reset View", **_stretch_kwargs(st.button)):
            st.session_state["radar_lat"] = region_cfg["latitude"]
            st.session_state["radar_lon"] = region_cfg["longitude"]
            st.session_state["radar_zoom"] = region_cfg["zoom"]
    with ctrl_cols[5]:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        fullscreen_label = "Exit Full" if st.session_state["radar_fullscreen"] else "⛶ Full Map"
        if st.button(fullscreen_label, **_stretch_kwargs(st.button)):
            st.session_state["radar_fullscreen"] = not st.session_state["radar_fullscreen"]
            st.rerun()

    # Check if user clicked an aircraft icon on the map in the previous interaction
    clicked_uid = _extract_clicked_uid(st.session_state.get("flight_radar_chart"))
    if clicked_uid and clicked_uid != st.session_state.get("last_clicked_uid"):
        st.session_state["last_clicked_uid"] = clicked_uid
        st.session_state["selected_aircraft_uid"] = clicked_uid

    # Prepare region dataset and search match
    all_valid_df = valid_coordinate_rows(flights)
    region_valid_df = filter_by_region(flights, region=region_key)

    search_trimmed = (search_query or "").strip()
    search_matches_region = search_aircraft(region_valid_df, search_trimmed) if search_trimmed else region_valid_df.iloc[0:0]
    search_matches_global = search_aircraft(all_valid_df, search_trimmed) if search_trimmed else all_valid_df.iloc[0:0]

    # Auto-focus and highlight when a search query changes or newly matches
    if search_trimmed != st.session_state.get("last_search_query", ""):
        st.session_state["last_search_query"] = search_trimmed
        if not search_matches_region.empty:
            first_match = search_matches_region.iloc[0]
            # Build temporary prepared df to obtain canonical uid
            tmp_prep = prepare_radar_dataframe(region_valid_df, region=region_key, search_query=search_trimmed)
            matched_rows = tmp_prep[tmp_prep["is_selected"]] if not tmp_prep.empty else tmp_prep
            if not matched_rows.empty:
                st.session_state["selected_aircraft_uid"] = matched_rows.iloc[0]["aircraft_uid"]
            st.session_state["radar_lat"] = float(first_match["latitude"])
            st.session_state["radar_lon"] = float(first_match["longitude"])
            st.session_state["radar_zoom"] = max(6.5, float(region_cfg["zoom"]))

    radar_df = prepare_radar_dataframe(
        flights,
        region=region_key,
        search_query=search_trimmed,
        selected_uid=st.session_state.get("selected_aircraft_uid"),
    )

    # Summary cards above the map (computed from actual displayed & region datasets)
    metrics = compute_radar_metrics(radar_df, flights, region=region_key)
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Aircraft Displayed</div>
                <div class="kpi-value">{metrics['total_displayed']:,}</div>
                <div class="kpi-sub">Active in {region_label}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        avg_spd_txt = f"{metrics['avg_speed_kmh']:,.0f} km/h" if metrics["avg_speed_kmh"] is not None else "N/A"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Average Speed</div>
                <div class="kpi-value">{avg_spd_txt}</div>
                <div class="kpi-sub">Ground speed (valid reports)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        avg_alt_txt = f"{metrics['avg_altitude_m']:,.0f} m" if metrics["avg_altitude_m"] is not None else "N/A"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Average Altitude</div>
                <div class="kpi-value">{avg_alt_txt}</div>
                <div class="kpi-sub">Barometric altitude</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">{region_label} Count</div>
                <div class="kpi-value">{metrics['region_count']:,}</div>
                <div class="kpi-sub">Out of {len(all_valid_df):,} plotted globally</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Search status notices
    if search_trimmed:
        if not search_matches_region.empty:
            st.success(
                f"Found **{len(search_matches_region)}** matching aircraft in {region_label} for `{search_trimmed}` — highlighted on radar."
            )
        elif not search_matches_global.empty:
            st.info(
                f"Found **{len(search_matches_global)}** matching aircraft for `{search_trimmed}` outside India View. "
                "Switch to **World View** to view and focus on it."
            )
        else:
            st.warning(
                f"No aircraft matching `{search_trimmed}` by callsign or ICAO24 was found in the current dataset."
            )

    if region_key == "India" and radar_df.empty:
        st.info(
            "No aircraft positions are currently reported inside the Indian geographical region in this batch. "
            "Showing India radar coverage map — switch to **World View**, enable **Demo Data**, or click **Refresh data**."
        )
    elif radar_df.empty:
        st.warning("No valid aircraft coordinates are available in the current batch; showing base radar map.")

    # Resolve currently selected aircraft row (never invent missing fields)
    selected_row = None
    if not radar_df.empty:
        sel_uid = st.session_state.get("selected_aircraft_uid")
        if sel_uid:
            matched_sel = radar_df[radar_df["aircraft_uid"] == sel_uid]
            if not matched_sel.empty:
                selected_row = matched_sel.iloc[0]
        if selected_row is None and search_trimmed and not search_matches_region.empty:
            selected_matches = radar_df[radar_df["is_selected"]]
            if not selected_matches.empty:
                selected_row = selected_matches.iloc[0]
        if selected_row is None:
            selected_row = radar_df.iloc[0]
            st.session_state["selected_aircraft_uid"] = selected_row["aircraft_uid"]

    # Map + Flight Information Panel layout (Full-Screen expands map to 100% width)
    deck_obj = build_radar_deck(
        radar_df,
        latitude=st.session_state["radar_lat"],
        longitude=st.session_state["radar_lon"],
        zoom=st.session_state["radar_zoom"],
        map_style=DARK_MAP_STYLE,
    )

    def _render_flight_panel(container_df, current_row):
        st.markdown("#### 🛰️ Flight Information Panel")
        if container_df.empty or current_row is None:
            st.info("Select an aircraft on the radar map or switch coverage to inspect flight telemetry.")
            return

        uid_options = container_df["aircraft_uid"].tolist()
        label_map = {}
        for _, r in container_df.iterrows():
            cs = str(r.get("callsign") or "N/A").strip() or "N/A"
            ic = str(r.get("icao24") or "N/A").strip() or "N/A"
            ct = str(r.get("origin_country") or "Unknown").strip()
            label_map[r["aircraft_uid"]] = f"{cs} ({ic}) — {ct}"

        cur_uid = current_row["aircraft_uid"]
        cur_idx = uid_options.index(cur_uid) if cur_uid in uid_options else 0
        chosen_uid = st.selectbox(
            "Inspect aircraft",
            options=uid_options,
            index=cur_idx,
            format_func=lambda u: label_map.get(u, u),
            key="aircraft_panel_selector",
        )
        if chosen_uid != cur_uid:
            st.session_state["selected_aircraft_uid"] = chosen_uid
            chosen_row = container_df[container_df["aircraft_uid"] == chosen_uid].iloc[0]
            current_row = chosen_row

        if st.button("🎯 Focus Map on Selected Aircraft", **_stretch_kwargs(st.button)):
            st.session_state["radar_lat"] = float(current_row["latitude"])
            st.session_state["radar_lon"] = float(current_row["longitude"])
            st.session_state["radar_zoom"] = 7.0
            st.rerun()

        details = format_aircraft_details(current_row)
        badge_cls = "pill-demo" if details["is_demo"] else "pill-live"
        badge_lbl = "SIMULATED DEMO" if details["is_demo"] else "LIVE OPENSKY"
        st.markdown(
            f"""
            <div class="flight-panel">
                <div class="flight-panel-head">
                    <div>
                        <div class="flight-callsign">{details['callsign']}</div>
                        <div class="flight-icao">ICAO24: {details['icao24']}</div>
                    </div>
                    <span class="status-pill {badge_cls}">{badge_lbl}</span>
                </div>
                <div class="telemetry-grid">
                    <div class="telemetry-cell">
                        <div class="telemetry-label">Altitude</div>
                        <div class="telemetry-val">{details['altitude']}</div>
                    </div>
                    <div class="telemetry-cell">
                        <div class="telemetry-label">Speed</div>
                        <div class="telemetry-val">{details['speed']}</div>
                    </div>
                    <div class="telemetry-cell">
                        <div class="telemetry-label">Heading</div>
                        <div class="telemetry-val">{details['heading']}</div>
                    </div>
                    <div class="telemetry-cell">
                        <div class="telemetry-label">Origin Country</div>
                        <div class="telemetry-val">{details['origin_country']}</div>
                    </div>
                    <div class="telemetry-cell">
                        <div class="telemetry-label">Latitude</div>
                        <div class="telemetry-val">{details['latitude']}</div>
                    </div>
                    <div class="telemetry-cell">
                        <div class="telemetry-label">Longitude</div>
                        <div class="telemetry-val">{details['longitude']}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    def _render_radar_map(map_height):
        kwargs = dict(_stretch_kwargs(st.pydeck_chart))
        kwargs["height"] = map_height
        if _supports_pydeck_selection():
            kwargs["selection_mode"] = "single-object"
            kwargs["on_select"] = "rerun"
            kwargs["key"] = "flight_radar_chart"
        st.pydeck_chart(deck_obj, **kwargs)
        st.markdown(
            """
            <div class="radar-legend">
                <span><span class="legend-dot" style="background:#FACC15;"></span>Live Aircraft (OpenSky)</span>
                <span><span class="legend-dot" style="background:#38BDF8;"></span>Simulated Demo Aircraft</span>
                <span><span class="legend-dot" style="background:#FF6B35; box-shadow:0 0 0 2px #fff;"></span>Selected / Search Match</span>
                <span>Tip: Click any aircraft symbol to inspect details, scroll to zoom, drag to pan, or hover top-right of the map for browser full-screen.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if st.session_state["radar_fullscreen"]:
        _render_radar_map(760)
        _render_flight_panel(radar_df, selected_row)
    else:
        map_col, info_col = st.columns([2.6, 1.0], gap="medium")
        with map_col:
            _render_radar_map(620)
        with info_col:
            _render_flight_panel(radar_df, selected_row)

    with st.expander("📋 Aircraft Telemetry Table", expanded=False):
        display_cols = [
            "callsign",
            "icao24",
            "origin_country",
            "latitude",
            "longitude",
            "altitude_m",
            "speed_kmh",
            "heading",
            "source",
        ]
        table_source = radar_df if not radar_df.empty else flights
        st.dataframe(
            table_source[[c for c in display_cols if c in table_source.columns]],
            **_stretch_kwargs(st.dataframe),
            hide_index=True,
        )

with tab2:
    st.subheader(f"Weather report: {airport_code}")
    w1, w2, w3, w4 = st.columns(4)
    w1.metric("Temperature", f"{weather.get('temp_c')} °C" if weather.get("temp_c") is not None else "N/A")
    w2.metric("Wind", f"{weather.get('wind_kt')} kt" if weather.get("wind_kt") is not None else "N/A")
    w3.metric("Visibility", _format_visibility(weather))
    w4.metric("Cloud layers", str(weather.get("clouds", "N/A")))
    st.write("**Raw METAR:**")
    st.code(weather.get("raw", "No METAR available"))
    st.caption("METAR is an aviation weather observation. It is not, by itself, a complete safety or delay decision.")

with tab3:
    st.subheader("Airport and traffic analytics")
    summary = airport_summary(flights)
    c1, c2 = st.columns(2)
    with c1:
        st.metric("Countries represented", summary["countries"])
        st.metric("Aircraft with coordinates", summary["with_coordinates"])
    with c2:
        st.metric("Aircraft with missing/unknown telemetry", summary["missing_updates"])
        st.metric("Flagged unusual records", summary["anomalies"])
    if not flights.empty and flights["origin_country"].notna().any():
        country_counts = (
            flights["origin_country"]
            .fillna("Unknown")
            .value_counts()
            .head(12)
            .rename_axis("Country")
            .reset_index(name="Aircraft")
        )
        fig = px.bar(
            country_counts,
            x="Country",
            y="Aircraft",
            title="Aircraft by reported origin country",
            template="plotly_dark",
            color_discrete_sequence=["#38BDF8"],
        )
        fig.update_layout(
            paper_bgcolor="#0B1324",
            plot_bgcolor="#0F172A",
            margin=dict(l=20, r=20, t=45, b=20),
        )
        st.plotly_chart(fig, **_stretch_kwargs(st.plotly_chart))
    st.write("**Anomaly review queue**")
    flagged = flights[flights["anomaly_flag"]]
    if flagged.empty:
        st.success("No records flagged by the simple demo rules.")
    else:
        st.dataframe(
            flagged[["callsign", "icao24", "origin_country", "altitude_m", "speed_kmh", "anomaly_reason"]],
            **_stretch_kwargs(st.dataframe),
            hide_index=True,
        )

with tab4:
    st.subheader("Flight delay-risk estimation (illustrative)")
    st.warning(
        "This is a transparent rule-based demonstration, not a trained or validated ML model. "
        "Do not use it for operational decisions."
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        weather_severity = st.slider("Weather severity", 0, 10, 3, help="0 = calm/clear, 10 = severe")
    with col2:
        congestion = st.slider("Airport congestion", 0, 10, 4)
    with col3:
        schedule_pressure = st.slider("Schedule pressure", 0, 10, 3)
    risk = simple_delay_risk(weather_severity, congestion, schedule_pressure)
    st.metric("Illustrative delay-risk score", f"{risk:.0%}")
    st.progress(risk)
    st.caption("The score is a demo calculation from the selected sliders, not a real flight-specific probability.")
    st.code("risk = (0.4 × weather + 0.4 × congestion + 0.2 × schedule pressure) / 10")
    st.write(
        "For a real predictive model, train and evaluate on verified historical flight outcomes, "
        "and report metrics such as precision/recall, ROC-AUC, calibration, and baseline comparisons."
    )

with tab5:
    st.subheader("Stored snapshots")
    history = load_history()
    st.write("The app stores a lightweight snapshot of displayed flight records in a local SQLite database.")
    if not history.empty:
        st.dataframe(history.head(100), **_stretch_kwargs(st.dataframe), hide_index=True)
        st.download_button(
            "Download snapshot history CSV",
            history.to_csv(index=False).encode("utf-8"),
            "flight_snapshot_history.csv",
            "text/csv",
        )
    else:
        st.info("No snapshot history is stored yet.")
    st.subheader("Testing status")
    st.write("Run `pytest -q` in the project folder to run the included unit tests.")
    st.write("Passing unit tests checks implemented logic; it does not prove live API availability or prediction accuracy.")

st.markdown("---")
st.caption("Educational prototype based on the Aviation Intelligence Platform study guide. Not an official aviation system; not for flight-safety decisions.")
