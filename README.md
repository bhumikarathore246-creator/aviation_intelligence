# Aviation Intelligence Platform — Professional Flight Radar Edition

A Streamlit aviation monitoring dashboard combining live or simulated aircraft tracking, METAR weather intelligence, airport traffic analytics, an illustrative delay-risk estimator, and SQLite snapshot history.

## Key Features
- **Professional Flight Radar Map (PyDeck)**:
  - Dark aviation radar basemap (`Carto Dark Matter`) with clearly visible country borders.
  - Rotated airplane-shaped PNG sprite icons aligned with each aircraft's actual heading (`0°–359°`).
  - Distinct visual indicators for Live (`OpenSky`), Simulated Demo (`SIMULATED DEMO`), and Selected/Searched aircraft (with radar target ring).
  - Clickable aircraft markers (`on_select`) synced with a live **Flight Information Panel** showing callsign, ICAO24, origin country, altitude, speed, heading, coordinates, and data source.
  - **World View** and **India View** coverage switch without reloading or crashing, even when regional traffic is empty.
  - **Flight Search** by Callsign or ICAO24 identifier with automatic map centering, highlighting, and friendly no-match feedback.
  - Zoom In (`+`), Zoom Out (`-`), Reset View, and Full-Screen map controls, plus summary KPI cards above the radar.
- **Weather Tab**: METAR observations from AviationWeather.gov with demo fallback.
- **Airport Analytics Tab**: Traffic coverage metrics, dark-themed Plotly country distribution chart, and anomaly review queue.
- **Delay-Risk Demo Tab**: Transparent rule-based heuristic calculator with disclaimers.
- **Data & Testing Tab**: Local SQLite snapshot history viewer and CSV export.

## Important Limitations
This is an educational prototype, not an official aviation or flight-control system.
- Live API availability, rate limits, data freshness, and geographic coverage vary.
- Demo fallback records are simulated and explicitly labeled (`SIMULATED DEMO`).
- Missing aircraft fields are preserved as `N/A` and never fabricated.
- Delay-risk scores are illustrative rules, not a trained ML model.

## Windows Installation & Execution (VS Code / PowerShell)

1. Open the project folder in Visual Studio Code (or PowerShell).
2. Create and activate a virtual environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. Install dependencies:

```powershell
pip install -r requirements.txt
```

4. Run the Streamlit dashboard:

```powershell
python -m streamlit run app.py
```

5. Open your browser at:
   **http://localhost:8501**

*(Alternatively, double-click `run_project.bat` to automate environment setup and startup.)*

## Run Automated Tests

```powershell
pytest -q
```

## Project Structure
- `app.py` — Main Streamlit dashboard and interactive radar UI
- `radar.py` — PyDeck icon sprite atlas, JSON-safe serialization, region filtering, search, and metric helpers
- `aviation.py` — OpenSky Network & AviationWeather.gov API clients and deterministic demo generators
- `analytics.py` — Flight enrichment, SQLite snapshot persistence with schema sync, and delay-risk heuristic
- `config.py` — Airport ICAO codes and radar map region configurations
- `.streamlit/config.toml` — Dark aviation radar theme configuration
- `data/aviation_history.sqlite3` — Local SQLite snapshot history database
- `tests/` — Automated pytest unit tests (`test_radar.py`, `test_aviation.py`, `test_analytics.py`, `test_config.py`)
- `requirements.txt` — Python dependencies
- `run_project.bat` — Windows quick-launch script
