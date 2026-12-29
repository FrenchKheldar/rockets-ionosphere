#!/usr/bin/env python3
"""
Standardize raw rocket telemetry files into clean, tier-tagged datasets,
assemble verified milestone anchors, and compute ionospheric layer dwell times.

Data Tiers (strictly separated; no guessed interpolation for missing tracks):
  - Tier 1A: 1 Hz Webcast OCR telemetry (Flight Replay / SpaceXtract)
  - Tier 1B: 30 s SpaceX public feed archive (StarDash)
  - Tier 2A: Direct NASA AROW state-vector snapshots (Earth-centered inertial/fixed -> altitude)
  - Tier 2B: Official verified mission milestones (NASA / Blue Origin / CNSA)
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"
PROC_DIR.mkdir(parents=True, exist_ok=True)

R_EARTH_KM = 6371.0088
FT_TO_KM = 0.0003048


def _extract_alt_provenance(prov_series: pd.Series) -> pd.Series:
    def _parse(val: object) -> str:
        s = str(val)
        if "alt:read" in s:
            return "read"
        if "alt:filled" in s:
            return "filled"
        if "alt:model" in s:
            return "model"
        return "other"

    return prov_series.map(_parse)


def parse_flight_replay_csv(
    path: Path,
    track_id: str,
    vehicle: str,
    mission: str,
    stage: str,
    source: str,
    max_t_s: float | None = None,
) -> pd.DataFrame:
    df = pd.read_csv(path)
    sub = df[df["stage"] == stage].copy()
    if max_t_s is not None:
        sub = sub[sub["t_s"] <= max_t_s]
    sub = sub[sub["alt_km"].notna()].sort_values("t_s")
    # Deduplicate any repeated timestamps keeping first valid reading
    sub = sub.drop_duplicates(subset=["t_s"], keep="first")

    return pd.DataFrame(
        {
            "track_id": track_id,
            "vehicle": vehicle,
            "mission": mission,
            "stage": stage,
            "data_tier": "Tier 1A: 1 Hz Webcast OCR",
            "alt_provenance": _extract_alt_provenance(sub["provenance"]),
            "cadence_s": 1.0,
            "t_s": sub["t_s"].astype(float),
            "t_min": sub["t_s"].astype(float) / 60.0,
            "alt_km": sub["alt_km"].astype(float),
            "speed_kmh": pd.to_numeric(sub["speed_kmh"], errors="coerce"),
            "source": source,
        }
    )


def parse_stardash_flight15(path: Path, max_t_s: float | None = None) -> pd.DataFrame:
    df = pd.read_csv(path)
    sub = df[df["met_sched"] >= 0].copy()
    if max_t_s is not None:
        sub = sub[sub["met_sched"] <= max_t_s]
    sub = sub[sub["alt_km"].notna()].sort_values("met_sched")
    sub = sub.drop_duplicates(subset=["met_sched"], keep="first")

    return pd.DataFrame(
        {
            "track_id": "ss15_ship_orbital" if max_t_s is not None else "ss15_ship_full_mission",
            "vehicle": "Starship",
            "mission": "Flight 15 (Ship 42, Nov 13 2026)",
            "stage": "ship",
            "data_tier": "Tier 1B: 30 s SpaceX Public Feed",
            "alt_provenance": "spacex_public_feed",
            "cadence_s": 30.0,
            "t_s": sub["met_sched"].astype(float),
            "t_min": sub["met_sched"].astype(float) / 60.0,
            "alt_km": sub["alt_km"].astype(float),
            "speed_kmh": pd.to_numeric(sub["spd_kmh"], errors="coerce"),
            "source": "StarDash Archive (flight15-derived.csv)",
        }
    )


def parse_falcon_heavy_demo1(path: Path) -> pd.DataFrame:
    data = json.loads(path.read_text())
    t_s = np.asarray(data["time"], dtype=float)
    alt_km = np.asarray(data["altitude"], dtype=float)
    vel_ms = np.asarray(data["velocity"], dtype=float)

    return pd.DataFrame(
        {
            "track_id": "fh_demo1",
            "vehicle": "Falcon Heavy",
            "mission": "Demo 1 (Feb 6 2018)",
            "stage": "core+stage2",
            "data_tier": "Tier 1A: 1 Hz Webcast OCR",
            "alt_provenance": "read",
            "cadence_s": 1.0,
            "t_s": t_s,
            "t_min": t_s / 60.0,
            "alt_km": alt_km,
            "speed_kmh": vel_ms * 3.6,
            "source": "shahar603/Telemetry-Data (analysed.json)",
        }
    )


def parse_arow_snapshot(path: Path, t_s: float, event: str, notes: str) -> dict:
    """Parse NASA AROW state vector (ECEF/ECI position in feet, velocity in ft/s)."""
    d = json.loads(path.read_text())
    x = float(d["Parameter_2003"]["Value"])
    y = float(d["Parameter_2004"]["Value"])
    z = float(d["Parameter_2005"]["Value"])
    vx = float(d["Parameter_2009"]["Value"])
    vy = float(d["Parameter_2010"]["Value"])
    vz = float(d["Parameter_2011"]["Value"])
    utc_str = d["Parameter_2003"]["Time"]

    r_km = math.sqrt(x * x + y * y + z * z) * FT_TO_KM
    alt_km = r_km - R_EARTH_KM
    speed_kmh = math.sqrt(vx * vx + vy * vy + vz * vz) * FT_TO_KM * 3600.0

    return {
        "vehicle": "SLS / Orion",
        "mission": "Artemis II (Apr 1 2026)",
        "event": event,
        "data_tier": "Tier 2A: NASA AROW State Vector",
        "t_s": t_s,
        "t_min": round(t_s / 60.0, 3),
        "alt_km": round(alt_km, 2),
        "alt_uncertainty_km": 2.0,
        "speed_kmh": round(speed_kmh, 1),
        "notes": f"{notes} (AROW timestamp {utc_str})",
        "source": f"NASA AROW via JCodesMore/artemis-2-arow-data ({path.name})",
    }


def compute_dwell_metrics(
    df: pd.DataFrame,
    track_label: str,
    window_note: str,
    max_gap_s: float = 65.0,
) -> dict:
    """
    Compute time spent in atmospheric/ionospheric altitude bands using trapezoidal
    segment integration across consecutive valid samples (skipping telemetry gaps
    larger than max_gap_s so coast gaps are never falsely counted).
    """
    d = df.sort_values("t_s").reset_index(drop=True)
    t = d["t_s"].to_numpy(dtype=float)
    alt = d["alt_km"].to_numpy(dtype=float)

    bands = {
        "d_layer_50_90_s": (50.0, 90.0),
        "e_layer_90_150_s": (90.0, 150.0),
        "f_layer_150_500_s": (150.0, 500.0),
        "thermo_iono_ge90_s": (90.0, 1e6),
    }
    totals = {k: 0.0 for k in bands}

    for i in range(len(t) - 1):
        dt = t[i + 1] - t[i]
        if dt <= 0 or dt > max_gap_s:
            continue
        a0, a1 = alt[i], alt[i + 1]
        for key, (lo, hi) in bands.items():
            # Exact linear fraction of segment [a0, a1] inside [lo, hi]
            if a0 == a1:
                frac = 1.0 if (lo <= a0 < hi) else 0.0
            else:
                seg_lo, seg_hi = (a0, a1) if a0 < a1 else (a1, a0)
                ov_lo = max(seg_lo, lo)
                ov_hi = min(seg_hi, hi)
                frac = max(0.0, (ov_hi - ov_lo) / (seg_hi - seg_lo))
            totals[key] += dt * frac

    end_alt = float(alt[-1])
    f_truncated = 150.0 <= end_alt < 500.0
    e_truncated = 90.0 <= end_alt < 150.0
    model_pct = (
        round(100.0 * float((d["alt_provenance"] == "model").mean()), 1)
        if "alt_provenance" in d.columns
        else 0.0
    )

    return {
        "track_id": str(d["track_id"].iloc[0]),
        "label": track_label,
        "vehicle": str(d["vehicle"].iloc[0]),
        "mission": str(d["mission"].iloc[0]),
        "stage": str(d["stage"].iloc[0]),
        "data_tier": str(d["data_tier"].iloc[0]),
        "model_bridge_pct": model_pct,
        "window_note": window_note,
        "t_start_s": round(float(t[0]), 1),
        "t_end_s": round(float(t[-1]), 1),
        "t_end_min": round(float(t[-1]) / 60.0, 2),
        "peak_alt_km": round(float(np.nanmax(alt)), 2),
        "end_alt_km": round(end_alt, 2),
        "d_layer_50_90_s": round(totals["d_layer_50_90_s"], 1),
        "e_layer_90_150_s": round(totals["e_layer_90_150_s"], 1),
        "e_layer_90_150_min": round(totals["e_layer_90_150_s"] / 60.0, 2),
        "e_layer_lower_bound": e_truncated,
        "f_layer_150_500_s": round(totals["f_layer_150_500_s"], 1),
        "f_layer_150_500_min": round(totals["f_layer_150_500_s"] / 60.0, 2),
        "f_layer_lower_bound": f_truncated,
        "thermo_iono_ge90_s": round(totals["thermo_iono_ge90_s"], 1),
        "thermo_iono_ge90_min": round(totals["thermo_iono_ge90_s"] / 60.0, 2),
    }


def main() -> None:
    tracks: list[pd.DataFrame] = []

    # 1. Starship Flight 16 (1 Hz ascent up to T+606s + booster)
    ss16_ship = parse_flight_replay_csv(
        RAW_DIR / "ss16-telemetry.csv",
        track_id="ss16_ship_ascent",
        vehicle="Starship",
        mission="Flight 16 (Ship 43, Dec 21 2026)",
        stage="ship",
        source="Flight Replay (ss16-telemetry.csv)",
        max_t_s=700.0,
    )
    ss16_booster = parse_flight_replay_csv(
        RAW_DIR / "ss16-telemetry.csv",
        track_id="ss16_booster",
        vehicle="Starship",
        mission="Flight 16 (Booster, Dec 21 2026)",
        stage="booster",
        source="Flight Replay (ss16-telemetry.csv)",
        max_t_s=700.0,
    )

    # 2. Starship Flight 15 (1 Hz ascent + 30 s full orbital feed)
    ss15_ship_ascent = parse_flight_replay_csv(
        RAW_DIR / "ss15-telemetry.csv",
        track_id="ss15_ship_ascent",
        vehicle="Starship",
        mission="Flight 15 (Ship 42, Nov 13 2026)",
        stage="ship",
        source="Flight Replay (ss15-telemetry.csv)",
    )
    ss15_orbital_120m = parse_stardash_flight15(
        RAW_DIR / "flight15-derived.csv", max_t_s=7200.0
    )
    ss15_full_mission = parse_stardash_flight15(
        RAW_DIR / "flight15-derived.csv", max_t_s=None
    )

    # 3. New Glenn NG-2 ESCAPADE (1 Hz stage2 + stage1; NG-1 intentionally excluded)
    ng2_stage2 = parse_flight_replay_csv(
        RAW_DIR / "ng2_escapade-telemetry.csv",
        track_id="ng2_stage2",
        vehicle="New Glenn",
        mission="NG-2 (ESCAPADE, Nov 13 2025)",
        stage="stage2",
        source="Flight Replay (ng2_escapade-telemetry.csv)",
    )
    ng2_stage1 = parse_flight_replay_csv(
        RAW_DIR / "ng2_escapade-telemetry.csv",
        track_id="ng2_stage1",
        vehicle="New Glenn",
        mission="NG-2 (ESCAPADE Booster, Nov 13 2025)",
        stage="stage1",
        source="Flight Replay (ng2_escapade-telemetry.csv)",
    )

    # 4. Falcon Heavy Demo 1 (1 Hz analysed webcast telemetry)
    fh_demo1 = parse_falcon_heavy_demo1(RAW_DIR / "fh_demo1_analysed.json")

    # 5. Falcon 9 CHORUS (1 Hz high-LEO reference climbing to 457 km)
    f9_chorus = parse_flight_replay_csv(
        RAW_DIR / "f9_chorus-telemetry.csv",
        track_id="f9_chorus_stage2",
        vehicle="Falcon 9",
        mission="CHORUS (Dec 4 2026)",
        stage="stage2",
        source="Flight Replay (f9_chorus-telemetry.csv)",
    )

    tracks.extend(
        [
            ss16_ship,
            ss16_booster,
            ss15_ship_ascent,
            ss15_orbital_120m,
            ng2_stage2,
            ng2_stage1,
            fh_demo1,
            f9_chorus,
        ]
    )

    all_tracks = pd.concat(tracks, ignore_index=True)
    tracks_out = PROC_DIR / "telemetry_tracks.csv"
    all_tracks.to_csv(tracks_out, index=False)

    # --- Build Verified Reference Anchors (Tier 2A / 2B; NG-1 excluded, NG-3 included) ---
    anchors: list[dict] = [
        # Artemis II (SLS Block 1 / Orion) — Apr 1 2026 (22:35:12 UTC)
        {
            "vehicle": "SLS / Orion",
            "mission": "Artemis II (Apr 1 2026)",
            "event": "Liftoff (KSC LC-39B)",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 0.0,
            "t_min": 0.0,
            "alt_km": 0.0,
            "alt_uncertainty_km": 0.1,
            "speed_kmh": 0.0,
            "notes": "Launch at 22:35:12 UTC; NASA webcast lacked on-screen altitude/speed HUD",
            "source": "NASA Artemis II Mission Timeline",
        },
        {
            "vehicle": "SLS / Orion",
            "mission": "Artemis II (Apr 1 2026)",
            "event": "SRB Separation",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 130.0,
            "t_min": 2.167,
            "alt_km": 46.5,
            "alt_uncertainty_km": 1.5,
            "speed_kmh": 5050.0,
            "notes": "T+2:08–2:12 at ~45–48 km (~Mach 4.3–4.4)",
            "source": "NASA Artemis II Flight Milestones",
        },
        {
            "vehicle": "SLS / Orion",
            "mission": "Artemis II (Apr 1 2026)",
            "event": "Core Stage MECO",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 486.0,
            "t_min": 8.1,
            "alt_km": 185.0,
            "alt_uncertainty_km": 5.0,
            "speed_kmh": 27350.0,
            "notes": "T+8:06 at ~100 nmi (~185 km), ~17,000 mph; Core Sep at T+8:18",
            "source": "NASA Artemis II Flight Milestones",
        },
        parse_arow_snapshot(
            RAW_DIR / "artemis2_arow_t9m21s.json",
            t_s=561.0,
            event="AROW Telemetry #1 (Initial Parking Orbit)",
            notes="Direct NASA AROW state vector after MECO into 185 x 2,253 km orbit",
        ),
        parse_arow_snapshot(
            RAW_DIR / "artemis2_arow_t10m21s.json",
            t_s=621.0,
            event="AROW Telemetry #2 (Climbing in F-Layer)",
            notes="Direct NASA AROW state vector climbing out of perigee",
        ),
        {
            "vehicle": "SLS / Orion",
            "mission": "Artemis II (Apr 1 2026)",
            "event": "ICPS Perigee Raise Maneuver (PRM)",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 2940.0,
            "t_min": 49.0,
            "alt_km": 188.0,
            "alt_uncertainty_km": 10.0,
            "speed_kmh": np.nan,
            "notes": "Approximate T+49m burn lifting perigee (~185–192 km) out of upper atmosphere",
            "source": "NASA / CSA Artemis II Flight Profile",
        },
        parse_arow_snapshot(
            RAW_DIR / "artemis2_arow_t1h49m.txt",
            t_s=6541.0,
            event="ICPS Apogee Raise Burn (AROW Telemetry — Ionospheric Hole Source)",
            notes="Direct NASA AROW state vector during ~15-min F-layer burn boosting apogee to 70,174 km; NCKU GRL study links this burn to massive ~50 deg TEC depletion",
        ),
        # New Glenn NG-3 (BlueBird 7) — Apr 19 2026 (NG-1 intentionally omitted)
        {
            "vehicle": "New Glenn",
            "mission": "NG-3 (BlueBird 7, Apr 19 2026)",
            "event": "Liftoff (CCSFS LC-36)",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 0.0,
            "t_min": 0.0,
            "alt_km": 0.0,
            "alt_uncertainty_km": 0.1,
            "speed_kmh": 0.0,
            "notes": "No public scraped T+ vs altitude CSV available for NG-3",
            "source": "Blue Origin NG-3 Mission Page",
        },
        {
            "vehicle": "New Glenn",
            "mission": "NG-3 (BlueBird 7, Apr 19 2026)",
            "event": "GS1 Booster Landing (Jacklyn)",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 563.0,
            "t_min": 9.383,
            "alt_km": 0.0,
            "alt_uncertainty_km": 0.1,
            "speed_kmh": 0.0,
            "notes": "First-stage booster ('Never Tell Me The Odds') landed at T+9:23 after ~T+3:30 MECO/sep",
            "source": "Blue Origin / Space.com NG-3 Coverage",
        },
        {
            "vehicle": "New Glenn",
            "mission": "NG-3 (BlueBird 7, Apr 19 2026)",
            "event": "Anomalous Deployment Perigee (154 km)",
            "data_tier": "Tier 2B: Verified Orbit Parameter (Time Unspecified)",
            "t_s": np.nan,
            "t_min": np.nan,
            "alt_km": 154.0,
            "alt_uncertainty_km": 2.0,
            "speed_kmh": np.nan,
            "notes": "BE-3U second-burn thrust shortfall left BlueBird 7 in 154 x 494 km orbit (36.1 deg); severe viscous thermospheric drag prevented recovery",
            "source": "AST SpaceMobile SEC Filing / Orbital Tracking",
        },
        {
            "vehicle": "New Glenn",
            "mission": "NG-3 (BlueBird 7, Apr 19 2026)",
            "event": "Target Circular LEO (460 km)",
            "data_tier": "Tier 2B: Verified Orbit Parameter (Time Unspecified)",
            "t_s": np.nan,
            "t_min": np.nan,
            "alt_km": 460.0,
            "alt_uncertainty_km": 5.0,
            "speed_kmh": np.nan,
            "notes": "Intended circular deployment altitude for BlueBird 7 (actual apogee reached 494 km)",
            "source": "AST SpaceMobile / NG-3 Mission Reports",
        },
        {
            "vehicle": "New Glenn",
            "mission": "NG-3 (BlueBird 7, Apr 19 2026)",
            "event": "Anomalous Deployment Apogee (494 km)",
            "data_tier": "Tier 2B: Verified Orbit Parameter (Time Unspecified)",
            "t_s": np.nan,
            "t_min": np.nan,
            "alt_km": 494.0,
            "alt_uncertainty_km": 2.0,
            "speed_kmh": np.nan,
            "notes": "Actual post-anomaly apogee of BlueBird 7 (154 x 494 km orbit)",
            "source": "Orbital Tracking / NG-3 Post-Flight Reports",
        },
        # Long March 5B (CZ-5B) — Verified direct-to-LEO core profile
        {
            "vehicle": "Long March 5B",
            "mission": "CZ-5B (Nominal LEO Module Insertion)",
            "event": "Liftoff (Wenchang LC-101)",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 0.0,
            "t_min": 0.0,
            "alt_km": 0.0,
            "alt_uncertainty_km": 0.1,
            "speed_kmh": 0.0,
            "notes": "1.5-stage direct-to-LEO architecture (core stage reaches orbit)",
            "source": "CNSA / Mission Timeline Archives",
        },
        {
            "vehicle": "Long March 5B",
            "mission": "CZ-5B (Nominal LEO Module Insertion)",
            "event": "Max-Q",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 60.0,
            "t_min": 1.0,
            "alt_km": 12.0,
            "alt_uncertainty_km": 2.0,
            "speed_kmh": np.nan,
            "notes": "Typical Max-Q window T+50–70 s at ~10–14 km",
            "source": "CNSA / CZ-5B Flight Reports",
        },
        {
            "vehicle": "Long March 5B",
            "mission": "CZ-5B (Nominal LEO Module Insertion)",
            "event": "Karman Line Crossing",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 225.0,
            "t_min": 3.75,
            "alt_km": 100.0,
            "alt_uncertainty_km": 5.0,
            "speed_kmh": np.nan,
            "notes": "Approximate 100 km crossing (T+3:30–4:00) after T+2:53 booster separation",
            "source": "CNSA / CZ-5B Flight Reports",
        },
        {
            "vehicle": "Long March 5B",
            "mission": "CZ-5B (Nominal LEO Module Insertion)",
            "event": "Core MECO / Direct LEO Insertion",
            "data_tier": "Tier 2B: Verified Mission Milestone",
            "t_s": 481.3,
            "t_min": 8.022,
            "alt_km": 185.0,
            "alt_uncertainty_km": 15.0,
            "speed_kmh": 27600.0,
            "notes": "YF-77 core cutoff at ~170–200 km; payload sep at T+8:06 into ~160–200 x 375–400 km",
            "source": "CNSA / ESA Orbital Decay Reports",
        },
        # Key verified milestones on Tier 1 tracks for quick cross-reference
        {
            "vehicle": "Starship",
            "mission": "Flight 16 (Ship 43, Dec 21 2026)",
            "event": "Ship SECO",
            "data_tier": "Tier 1A: 1 Hz Webcast OCR",
            "t_s": 487.0,
            "t_min": 8.117,
            "alt_km": 162.0,
            "alt_uncertainty_km": 0.5,
            "speed_kmh": 26506.0,
            "notes": "Last HUD read >=184.0 km at T+10:06; StarDash lists 278.5 km apogee at T+38:58",
            "source": "Flight Replay (ss16-telemetry.csv)",
        },
        {
            "vehicle": "Starship",
            "mission": "Flight 16 (Ship 43, Dec 21 2026)",
            "event": "Feed Apogee (StarDash)",
            "data_tier": "Tier 2B: Verified Feed Summary",
            "t_s": 2338.0,
            "t_min": 38.967,
            "alt_km": 278.5,
            "alt_uncertainty_km": 0.5,
            "speed_kmh": np.nan,
            "notes": "Reported by StarDash webcast/feed replay at T+00:38:58",
            "source": "StarDash Live Summary",
        },
        {
            "vehicle": "Falcon Heavy",
            "mission": "Demo 1 (Feb 6 2018)",
            "event": "SECO-1",
            "data_tier": "Tier 1A: 1 Hz Webcast OCR",
            "t_s": 512.0,
            "t_min": 8.533,
            "alt_km": 178.81,
            "alt_uncertainty_km": 0.5,
            "speed_kmh": 26591.0,
            "notes": "Center core MECO at T+185 s (86.15 km); SECO-1 at T+512 s (178.81 km)",
            "source": "shahar603/Telemetry-Data (events.json & analysed.json)",
        },
    ]

    anchors_df = pd.DataFrame(anchors)
    anchors_out = PROC_DIR / "trajectory_reference_anchors.csv"
    anchors_df.to_csv(anchors_out, index=False)

    # --- Compute Ionosphere Dwell Times for Every Real Track ---
    dwell_rows = [
        compute_dwell_metrics(ss16_ship, "Starship F16 (Ship 43, Ascent)", "T+0 to T+10.1 min (HUD ends in F-layer)"),
        compute_dwell_metrics(ss15_ship_ascent, "Starship F15 (Ship 42, 1 Hz Ascent)", "T+0 to T+11.1 min (HUD ends in F-layer)"),
        compute_dwell_metrics(ss15_orbital_120m, "Starship F15 (Ship 42, First 2 Hours)", "T+0.5 to T+120 min (SpaceX 30 s feed)"),
        compute_dwell_metrics(ss15_full_mission, "Starship F15 (Ship 42, Full 23.5 hr Flight)", "Full orbit to tower catch (30 s feed)"),
        compute_dwell_metrics(ng2_stage2, "New Glenn NG-2 (ESCAPADE Stage 2)", "T+0 to T+17.6 min (HUD ends in F-layer)"),
        compute_dwell_metrics(ng2_stage1, "New Glenn NG-2 (ESCAPADE Booster)", "T+0 to T+9.4 min (Suborbital E-layer arc)"),
        compute_dwell_metrics(fh_demo1, "Falcon Heavy Demo 1 (Stage 2 Ascent)", "T+0 to T+8.6 min (HUD ends in F-layer)"),
        compute_dwell_metrics(f9_chorus, "Falcon 9 CHORUS (Stage 2, High LEO)", "T+0 to T+33.8 min (Climbs to 457 km)"),
    ]
    dwell_df = pd.DataFrame(dwell_rows)
    dwell_out = PROC_DIR / "ionosphere_dwell_times.csv"
    dwell_df.to_csv(dwell_out, index=False)

    print(f"Wrote {tracks_out} ({len(all_tracks):,} rows across {all_tracks['track_id'].nunique()} tracks)")
    print(f"Wrote {anchors_out} ({len(anchors_df)} verified anchor entries)")
    print(f"Wrote {dwell_out} ({len(dwell_df)} track summaries)\n")
    cols = [
        "label",
        "t_end_min",
        "peak_alt_km",
        "e_layer_90_150_s",
        "f_layer_150_500_s",
        "f_layer_lower_bound",
    ]
    print(dwell_df[cols].to_string(index=False))


if __name__ == "__main__":
    main()
