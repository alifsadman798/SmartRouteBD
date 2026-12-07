# SmartRoute BD 🇧🇩 — Offline Multimodal Transport Route Planner

A database-driven, district-aware, timetable-aware multimodal transport route planner for Bangladesh, powered by **Python 3.13**, **FastAPI**, **PostgreSQL**, and an offline **interactive SVG vector basemap**.

This repository is **completely self-contained, independent, and locally runnable** on Windows and VS Code. It requires zero cloud services, zero external map API keys, and has zero external dependencies on OneDrive or external drive paths.

---

## 🌟 Key Features

1. **Multimodal Journey Planning:**
   - **Bus Routing:** Shortest path routing across Bangladesh districts with deterministic reverse-route consistency.
   - **Train Routing:** Bangladesh Railway schedule-aware journeys respecting ordered stop sequences, train numbers, operating days, and off-days.
   - **Multimodal Engine:** Intelligent combinations of bus, train, and local feeder connections with realistic transfer buffers (30 mins train/bus, 15 mins local).
   - **Route Comparison:** Instant side-by-side comparison identifying the **Cheapest**, **Fastest**, and **Shortest** routes.

2. **Google Maps-Inspired Offline Interactive Basemap:**
   - Light, clean navigation basemap rendering district administrative boundaries, road corridors, and railway infrastructure.
   - **Auto-Fit Route Viewport:** Automatically fits the active route in view with intelligent dynamic viewBox scaling.
   - **High-Contrast Route Geometry:** White under-casing outline (`stroke-width="10.5"`) separates active journey tracks from background lines.
   - **Collision-Free Stop Labels:** Intelligent pairwise cluster detection positions adjacent stations (such as Ashuganj & Bhairab) into opposing quadrants with contrast pill cards and halo text.
   - **Prominent Journey Endpoints:** Large pulsing origin (green) and destination (red) badges placed to avoid occluding intermediate stations.
   - **Interactive Journey Drawer:** Step-by-step itinerary detailing stop order, arrival/departure times, and halt minutes; clicking any station card highlights and pulses its location on the map.
   - **Adaptive Place Labels:** 64 administrative district labels, railway station labels, and local place names with independent toggle controls.

3. **Transparent Fare Calculations:**
   - **Bus Fare:** `50 + (50 × core_city_count) + (2 × total_distance_km)`
   - **Train Fare:** `40 + (1.5 × distance_km) + (60 if intermediate_stops ≤ 2 else 0)`
   - **Local Transport:** Fixed 50 BDT per feeder segment at 30 km/h assumed speed.

4. **Rule-Based Traffic-Time Estimation:**
   - 24-hour time-slot traffic factors (peak rush hours 08:00–10:00 & 17:00–20:00, night discount 22:00–06:00).
   - Major city congestion modifiers (Dhaka, Chattogram, Khulna, Rajshahi, Sylhet).
   - Travel-time variance ranges (Minimum `0.85×`, Expected `1.0×`, Maximum `1.20×`).

5. **Operational Administration Portal:**
   - Protected web dashboard for CRUD operations on districts, locations, distances, bus timetables, train services, and moderation reports.

---

## 📁 Project Structure

```text
smart_route_map/
├── data/                               # Curated datasets & geographic infrastructure
│   ├── 64_districts.csv                # Authoritative 64 districts & distance edges
│   ├── bus_schedule_64_district_with_fares.csv # Authoritative bus departure schedules
│   ├── local_distance.csv              # Authoritative local feeder connections
│   ├── train_routes_final.csv          # Authoritative intercity train services
│   ├── train_stops.csv                 # Authoritative 1,539 railway stop timetables
│   └── geographic/                     # Verified geographic outputs and lookups
│       ├── bus_corridor_geometry.geojson      # Phase 4B.1 verified bus highway corridors
│       ├── railway_track_network.geojson      # Phase 4B.2 railway infrastructure network
│       ├── railway_link_geometry.geojson      # Phase 4B.2B mainline railway links
│       ├── district_boundaries_simplified.json# 64 district boundary SVG paths
│       ├── csv_location_master.csv            # Unified location catalog
│       ├── bus_schedule_route_lookup.csv      # Bus route matching lookup
│       ├── train_service_hop_lookup.csv       # Train hop geometry lookup
│       └── local_geometry_lookup.csv          # Local feeder geometry lookup
├── src/                                # Core application source code
│   ├── api/                            # FastAPI app, routes, orchestrator & geo routes
│   ├── bus/                            # Dijkstra router, bus fare & traffic estimators
│   ├── train/                          # Train scheduler, stops, fare & timetable
│   ├── multimodal/                     # Multimodal routing engine & transfer buffer
│   ├── database/                       # PostgreSQL/SQLite connection, models & seeder
│   ├── disruptions/                    # Transport disruptions & road warning service
│   ├── auth/                           # Security, password hashing & JWT tokens
│   ├── shared/                         # Domain models, enums & constants
│   └── utils/                          # Time, projection & geographic utilities
├── static/                             # Web interface & Admin dashboard
│   ├── index.html                      # Public journey planner & interactive map
│   ├── admin.html                      # Administrative moderation dashboard
│   ├── app.js                          # Client-side map & planner application
│   ├── admin.js                        # Authenticated admin management script
│   └── app.css                         # Modern responsive design
├── tests/                              # Pytest test suite (87 automated tests)
│   ├── conftest.py                     # SQLite test fixtures & FastAPI TestClient
│   ├── test_basemap_and_train_stops.py # Map basemap & train stop tests
│   ├── test_place_labels.py            # Place label layer tests
│   ├── test_geo_integration.py         # Geographic API integration tests
│   ├── test_core.py                    # Algorithm & routing logic tests
│   ├── test_api.py                     # API endpoint verification
│   └── test_end_to_end.py              # End-to-end journey tests
├── .vscode/                            # VS Code debug and task configuration
│   ├── launch.json                     # F5 debugger configured for port 8001
│   ├── tasks.json                      # VS Code build task for port 8001
│   └── settings.json                   # Python interpreter settings
├── alembic/                            # Database migrations
├── requirements.txt                    # Project dependencies
├── .env.example                        # Environment template (Port 8001)
├── run.ps1                             # PowerShell one-click startup (Port 8001)
├── run.bat                             # Windows batch startup (Port 8001)
├── START_HERE.md                       # Quick start guide for VS Code
└── PROJECT_INVENTORY.md                # Comprehensive file manifest
```

---

## 🚀 Quick Start (Port 8001)

### 1. Environment Setup
```powershell
# Open terminal inside C:\Users\alifs\Desktop\smart_route_map
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Launch the Application
```powershell
.\run.ps1
```
The server starts immediately at **`http://127.0.0.1:8001`**.

### 3. Run Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```
All **87 automated tests** pass cleanly.

---

## 🌐 Application URLs

- **Public Journey Planner & Map:** [http://127.0.0.1:8001](http://127.0.0.1:8001)
- **Admin Management Portal:** [http://127.0.0.1:8001/admin](http://127.0.0.1:8001/admin) *(Username: `admin`, Password: `12345678`)*
- **Interactive Swagger API Docs:** [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs)
- **ReDoc API Documentation:** [http://127.0.0.1:8001/redoc](http://127.0.0.1:8001/redoc)
