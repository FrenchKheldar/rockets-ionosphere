# Heavy-Lift Rocket Trajectories & Earth's Ionosphere

Data-backed, interactive Plotly analysis comparing real heavy-lift rocket trajectories against Earth's atmospheric and ionospheric layers (Troposphere, Stratosphere, Mesosphere/D-layer, E-layer, and viscous F-layer thermosphere), inspired by the **Artemis II (April 1, 2026)** ionospheric disturbance study.

## Interactive Plots
- **Live GitHub Pages Index:** https://frenchkheldar.github.io/rockets-ionosphere/
- **Ascent & Ionosphere Entry (`T+0` to `T+42 min`):** [`plots/rocket_trajectories_ascent.html`](plots/rocket_trajectories_ascent.html) ([Live](https://frenchkheldar.github.io/rockets-ionosphere/plots/rocket_trajectories_ascent.html))  
  Includes Linear / Log / Lower-Atmosphere (`0–165 km`) Y-axis toggles and X-axis window controls.
- **2-Hour Ionosphere Coupling & E/F-Layer Dwell Times:** [`plots/ionosphere_orbital_and_dwell.html`](plots/ionosphere_orbital_and_dwell.html) ([Live](https://frenchkheldar.github.io/rockets-ionosphere/plots/ionosphere_orbital_and_dwell.html))  
  Highlights Artemis II's NASA AROW `T+109 min` Apogee Raise Burn at `195.1 km` alongside exact E-layer (`90–150 km`) and F-layer (`150–500 km`) dwell times.

## Data Integrity & Verified Sources
All datasets are strictly separated by `data_tier` with **no guessed interpolation** for vehicles lacking dense public telemetry:

| Tier | Description | Missions & Sources |
| --- | --- | --- |
| **Tier 1A** | 1 Hz Webcast OCR | **Starship F16 & F15**, **New Glenn NG-2 (ESCAPADE)**, **Falcon 9 CHORUS** ([Flight Replay](https://flightreplay.org/)); **Falcon Heavy Demo 1** ([shahar603/Telemetry-Data](https://github.com/shahar603/Telemetry-Data)). Flight Replay camera-cutaway `alt:model` bridges are plotted dotted and explicitly tagged. |
| **Tier 1B** | 30 s SpaceX Public Feed | **Starship F15** full 23.5-hour orbital profile ([StarDash Archive](https://stardash.live/archive), `flight15-derived.csv`). |
| **Tier 2A** | Direct NASA AROW State Vectors | **SLS / Artemis II** early orbit (`T+9m21s` at `204.8 km`, `T+10m21s` at `245.7 km`) and ICPS Apogee Raise Burn (`T+1h49m` at `195.1 km`) archived via [JCodesMore/artemis-2-arow-data](https://github.com/JCodesMore/artemis-2-arow-data). |
| **Tier 2B** | Verified Mission Milestones | **SLS / Artemis II** (NASA), **New Glenn NG-3 / BlueBird 7** (Blue Origin / orbital tracking; NG-1 excluded), **Long March 5B** (CNSA / ESA). |

## Key Scientific References
- **Artemis II Ionospheric Disturbances:** Choi, J.-M., Lin, C. C. H., et al. (2026), *"Rare reoccurring ionosphere disturbances observed during the Artemis-II Lunar flyby voyage"*, ESS Open Archive (`essoar.15006449/v1`).
- **Starship Flight 2 Ionospheric Hole:** Yasyukevich, Y. V., Vesnin, A. M., Astafyeva, E., et al. (2024), *Geophysical Research Letters*, 51(16), `e2024GL109284`.

## Computed E-Layer (`90–150 km`) & F-Layer (`150–500 km`) Dwell Times
See [`data/processed/ionosphere_dwell_times.csv`](data/processed/ionosphere_dwell_times.csv):

| Track | Window | Peak Alt (km) | E-Layer (`90–150 km`) | F-Layer (`150–500 km`) |
| --- | --- | ---: | ---: | ---: |
| Starship F16 (Ship 43, 1 Hz) | `T+0–10.1 min` | 184.0 | 252.1 s\* | ≥169.6 s |
| Starship F15 (Ship 42, 1 Hz) | `T+0–11.1 min` | 193.0 | 113.5 s\* | ≥371.1 s |
| Starship F15 (First 2 hrs, 30 s feed) | `T+0.5–119.7 min` | 278.4 | 107.8 s | ≥6,893.1 s |
| Starship F15 (Full 23.5 hr flight) | Full orbit → catch | 278.4 | 816.5 s | 78,727.8 s (21.9 hrs) |
| New Glenn NG-2 (Stage 2, 1 Hz) | `T+0–17.6 min` | 198.0 | 91.9 s | ≥755.8 s |
| New Glenn NG-2 (Booster, 1 Hz) | `T+0–9.4 min` | 127.1 | 187.2 s | 0.0 s |
| Falcon Heavy Demo 1 (1 Hz) | `T+0–8.6 min` | 179.0 | 122.5 s | ≥205.7 s |
| Falcon 9 CHORUS (High-LEO, 1 Hz) | `T+0–33.8 min` | 457.1 | 80.4 s | ≥1,777.0 s |

*\*Includes Flight Replay `alt:model` cutaway bridge during the booster landing broadcast. `≥` denotes telemetry ending inside the F-layer.*

## Reproducing Locally
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/prepare_data.py
.venv/bin/python scripts/plot_trajectories.py
```

## License & Attribution
Original scripts, visualizations, and documentation in this repository are licensed under the [MIT License](LICENSE). Third-party raw telemetry files in `data/raw/` remain subject to their original sources and terms (NASA public domain AROW state vectors, SpaceX public feed redistributed via StarDash, Flight Replay webcast OCR archives, and `shahar603/Telemetry-Data`).
