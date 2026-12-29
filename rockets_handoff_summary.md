# Rockets Project — Antigravity Handoff Summary

**Target Local Workspace:** `/Users/kheldar/Documents/Gemini/Rockets`  
**Date:** December 29, 2026  
**Goal:** Build an accurate, data-backed plot of heavy-lift rocket trajectories overlaid on Earth’s atmospheric layers (highlighting the viscous thermosphere/ionosphere), starting from real scraped/archived telemetry rather than illustrative curves.

---

## 1. Scientific Context: SLS / Artemis II & Ionosphere Disturbances
* **Event:** NASA’s Artemis II SLS launch on **April 1, 2026 (22:35 UT)** from Kennedy Space Center.
* **Key Finding:** A preprint study led by researchers at Taiwan’s National Cheng Kung University analyzed Total Electron Content (TEC) measurements and observed **three distinct stages/groups of recurring ionospheric disturbances** (shock-acoustic/gravity waves during ascent, followed by stronger zonally elongated perturbations/depletions from in-space burns).
* **Altitude > Liftoff Thrust:** Even though Starship has higher liftoff thrust than SLS, upper-stage/orbital maneuvers inside the viscous thermosphere/ionosphere couple energy and exhaust far more directly into the plasma and neutral gas than lower-atmosphere burns.
* **Practical Impact:** Brief, localized GNSS/GPS positioning errors (meter-scale) for sensitive applications; temporary compared to multi-day geomagnetic storms.
* **Sources:**
  * Preprint PDF: https://essopenarchive.org/doi/pdf/10.22541/essoar.15006449/v1
  * Space.com: https://www.space.com/space-exploration/launches-spacecraft/nasas-artemis-ii-moon-launch-tore-a-hole-in-earths-upper-atmosphere-so-huge-it-disrupted-gps-signals
  * BBC Sky at Night: https://www.skyatnightmagazine.com/news/artemis-ii-launch-tore-a-hole-in-earth-atmosphere
  * Quartz: https://qz.com/ways-artemis-ii-launch-disrupted-gps-self-drive-cars

---

## 2. Atmospheric Layer Reference Boundaries (Approximate)
*Boundaries vary with solar activity and latitude:*
* **Troposphere:** `0–12 km`
* **Stratosphere:** `12–50 km`
* **Mesosphere:** `50–85 km`
* **Kármán Line:** `100 km`
* **Thermosphere:** `~85 km to ~500–600+ km` (up to exobase)
* **Ionosphere (overlapping):** `~50–1,000 km`
  * **D layer:** `~50–90 km`
  * **E layer:** `~90–150 km`
  * **F layer:** `~150–500+ km` (peak density typically `~250–450 km`)
* **"Viscous" thermosphere/ionosphere:** Above `~100–150 km`, molecular viscosity and kinematic diffusion dominate turbulent mixing.

---

## 3. Telemetry Audit & Verified Anchor Data
*Do not substitute guessed curves for missing data—keep verified tracks separated by `data_tier`.*

### Starship (Strongest Public Community Data)
* **Starship Flight 16 (Ship 43, Dec 21–22, 2026 UTC):**
  * **Flight Replay (`ss16-telemetry.csv`):** https://flightreplay.org/flights/ss16/ — 1 Hz webcast-read CSV (`t_s,stage,speed_kmh,alt_km,proper_g,q_kpa,tainted,provenance,video_t_s`) up to `T+00:10:06`.
    * Liftoff: `0.1 km`
    * Ship SECO: `162.0 km` at `T+00:08:07` (`487 s`)
    * Last HUD read: `>= 184.0 km` at `T+00:10:06` (`606 s`)
  * **StarDash:** https://stardash.live/ — lists Flight 16 webcast-read replay (`278.5 km` feed apogee at `T+00:38:58`).
* **Starship Flight 15 (Archive fallback):**
  * **StarDash Archives:** https://stardash.live/archive — hosts 30 s CSV/JSON files (`flight15-derived.csv`, `flight15-raw.csv`, `flight15.json`, apogee `278.4 km`).

### New Glenn
* **NG-3 (BlueBird 7, April 19, 2026):** https://www.blueorigin.com/missions/ng-3 — confirmed launch from LC-36, **no public scraped `T+` vs. altitude CSV found**.
* Note from earlier community threads (NG-1): Blue Origin webcast HUDs had unit switches (ft/mi/km) and recovery dropouts.

### SLS / Artemis II & Long March
* **SLS / Artemis II:** Community threads noted NASA’s live broadcast **lacked on-screen speed/altitude/downrange telemetry overlays**, making scraped `T+` curves sparse.
* **Long March 5 / 5B & Long March 9:** No dense, standardized community HUD CSVs retrieved.

---

## 4. Prior Sandbox Artifacts (From Gemini Chat)
Previously generated inside the isolated Gemini sandbox (`/home/bard`):
* `trajectory_reference_anchors.csv` (verified anchor table tagged by `data_tier`)
* `rocket_trajectories_atmosphere.png` (initial illustrative downrange-vs-altitude plot)
* `rocket_trajectories_vs_time.png` (illustrative `T+` vs. altitude plot with tighter early clustering around New Glenn GS1)

*(Copy or recreate these inside `/Users/kheldar/Documents/Gemini/Rockets` if desired.)*

---

## 5. Immediate Next Steps in Antigravity
1. **Set up project structure** inside `/Users/kheldar/Documents/Gemini/Rockets` (e.g., `data/raw/`, `data/processed/`, `scripts/`, `plots/`).
2. **Download real CSVs** into `data/raw/`:
   * `ss16-telemetry.csv` from https://flightreplay.org/flights/ss16/
   * `flight15-derived.csv` from https://stardash.live/archive
3. **Write a clean Python plotting script** (`scripts/plot_trajectories.py`) to:
   * Render atmospheric layers in the background (with D/E/F ionosphere shading and optional **piecewise/log y-axis** so `0–100 km` isn't compressed).
   * Plot **Altitude (`km`) vs. Mission Elapsed Time (`T+ min`)** using actual 1 Hz/30 s Starship tracks.
   * Overlay only verified anchor points for missing vehicles (no fake dense interpolation).
   * Compute **dwell time** inside the E (`90–150 km`) and F (`150–500 km`) regions for each real track.