#!/usr/bin/env python3
"""
Generate interactive Plotly visualizations of heavy-lift rocket trajectories
overlaid on Earth's atmospheric and ionospheric layers (D / E / F regions),
with verified data tiers strictly separated and exact E/F-layer dwell times.

Outputs (written to plots/):
  1. rocket_trajectories_ascent.html   — Ascent & orbit insertion (T+0 to T+42 min)
                                         with Linear / Log / Lower-Atmos Y-axis toggles
  2. ionosphere_orbital_and_dwell.html — Extended 2-hr ionosphere timeline (highlighting
                                         Artemis II F-layer Apogee Raise Burn & NG-3
                                         anomalous 154 km perigee) + E/F dwell-time chart
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
PLOTS_DIR = ROOT / "plots"
PLOTS_DIR.mkdir(parents=True, exist_ok=True)


def classify_layer(alt_km: float) -> str:
    if pd.isna(alt_km):
        return "Unknown"
    if alt_km < 12:
        return "Troposphere (0–12 km)"
    if alt_km < 50:
        return "Stratosphere (12–50 km)"
    if alt_km < 85:
        return "Mesosphere / D-layer (50–85 km)"
    if alt_km < 90:
        return "Lower Thermosphere / D-layer (85–90 km)"
    if alt_km < 150:
        return "Thermosphere / E-Layer Ionosphere (90–150 km)"
    if alt_km < 250:
        return "Viscous Thermosphere / Lower F-Layer (150–250 km)"
    if alt_km <= 450:
        return "Viscous Thermosphere / F2 Peak Region (250–450 km)"
    if alt_km <= 500:
        return "Upper Thermosphere / Upper F-Layer (450–500 km)"
    return "Upper Thermosphere / Exobase (>500 km)"


def break_gaps(df: pd.DataFrame, max_gap_s: float = 65.0) -> tuple[list, list, list]:
    """Insert None breaks whenever dt > max_gap_s so gaps are never falsely bridged."""
    d = df.sort_values("t_s")
    t_vals = d["t_min"].to_numpy(dtype=float)
    t_s = d["t_s"].to_numpy(dtype=float)
    alt = d["alt_km"].to_numpy(dtype=float)
    spd = d["speed_kmh"].to_numpy(dtype=float)
    prov = d["alt_provenance"].astype(str).to_numpy()

    xs: list = []
    ys: list = []
    custom: list = []

    for i in range(len(t_s)):
        if i > 0 and (t_s[i] - t_s[i - 1]) > max_gap_s:
            xs.append(None)
            ys.append(None)
            custom.append(["", "", "", ""])
        xs.append(round(float(t_vals[i]), 3))
        ys.append(round(float(alt[i]), 2))
        spd_str = f"{spd[i]:,.0f} km/h" if np.isfinite(spd[i]) else "N/A"
        custom.append(
            [
                f"T+{int(t_s[i]//60):02d}:{int(t_s[i]%60):02d} ({t_s[i]:.0f} s)",
                spd_str,
                classify_layer(alt[i]),
                prov[i],
            ]
        )
    return xs, ys, custom


def add_atmosphere_layers(
    fig: go.Figure,
    row: int | None = None,
    col: int | None = None,
    y_max: float = 530.0,
    compact_labels: bool = False,
) -> None:
    """Add shaded horizontal atmospheric & ionospheric layer bands + labels."""
    bands = [
        (0.1, 12.0, "rgba(147, 197, 253, 0.28)", "Troposphere (0–12 km)", "#1E40AF", 5.5),
        (12.0, 50.0, "rgba(96, 165, 250, 0.17)", "Stratosphere (12–50 km)", "#1D4ED8", 30.0),
        (50.0, 90.0, "rgba(148, 163, 184, 0.18)", "Mesosphere / D-Layer (50–90 km)", "#475569", 70.0),
        (
            90.0,
            150.0,
            "rgba(251, 191, 36, 0.16)",
            "E-Layer Ionosphere · Viscous Onset (90–150 km)",
            "#92400E",
            122.0,
        ),
        (
            150.0,
            500.0,
            "rgba(139, 92, 246, 0.10)",
            "F-Layer Ionosphere / Viscous Thermosphere (150–500 km)",
            "#5B21B6",
            215.0,
        ),
        (
            250.0,
            450.0,
            "rgba(124, 58, 237, 0.08)",
            "F2 Peak Electron Density (250–450 km)",
            "#6D28D9",
            355.0,
        ),
    ]

    kw = {}
    if row is not None and col is not None:
        kw = {"row": row, "col": col}

    for y0, y1, fill, label, text_color, y_lbl in bands:
        if y0 >= y_max:
            continue
        fig.add_hrect(
            y0=y0,
            y1=min(y1, y_max),
            fillcolor=fill,
            line_width=0,
            layer="below",
            **kw,
        )
        if compact_labels and y0 < 50:
            continue
        fig.add_annotation(
            x=0.992,
            xref="x domain" if row is not None else "paper",
            y=y_lbl,
            yref="y" if row is None else f"y{row if row > 1 else ''}",
            text=label,
            showarrow=False,
            xanchor="right",
            yanchor="middle",
            font=dict(size=10.5, color=text_color, family="Inter, -apple-system, sans-serif"),
            bgcolor="rgba(255,255,255,0.68)",
            borderpad=2,
        )

    # Kármán Line (100 km)
    fig.add_hline(
        y=100.0,
        line_dash="dash",
        line_color="rgba(30, 41, 59, 0.65)",
        line_width=1.2,
        layer="below",
        **kw,
    )
    fig.add_annotation(
        x=0.008,
        xref="x domain" if row is not None else "paper",
        y=100.0,
        yref="y" if row is None else f"y{row if row > 1 else ''}",
        text="Kármán Line (100 km)",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        font=dict(size=10, color="#1E293B"),
        bgcolor="rgba(255,255,255,0.75)",
        borderpad=2,
    )


def add_split_provenance_track(
    fig: go.Figure,
    df: pd.DataFrame,
    name: str,
    color: str,
    tier_label: str,
    line_width: float = 2.6,
    visible: bool | str = True,
    legendgroup: str | None = None,
    row: int | None = None,
    col: int | None = None,
) -> None:
    """
    Plot a dense verified track, separating direct readings (`read`/`filled`/`spacex_public_feed`)
    as solid lines and any Flight Replay camera-cutaway model bridge (`model`) as dotted lines.
    """
    kw = {}
    if row is not None and col is not None:
        kw = {"row": row, "col": col}

    has_model = (df["alt_provenance"] == "model").any()
    if not has_model:
        xs, ys, custom = break_gaps(df)
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="lines",
                name=name,
                legendgroup=legendgroup or name,
                visible=visible,
                line=dict(color=color, width=line_width),
                customdata=custom,
                hovertemplate=(
                    f"<b>{name}</b><br>"
                    "MET: %{customdata[0]} (%{x:.2f} min)<br>"
                    "Altitude: <b>%{y:.2f} km</b><br>"
                    "Speed: %{customdata[1]}<br>"
                    "Layer: %{customdata[2]}<br>"
                    f"Tier: {tier_label} (%{{customdata[3]}})"
                    "<extra></extra>"
                ),
            ),
            **kw,
        )
        return

    # Direct read segments
    read_df = df[df["alt_provenance"] != "model"]
    xs_r, ys_r, custom_r = break_gaps(read_df, max_gap_s=15.0)
    fig.add_trace(
        go.Scatter(
            x=xs_r,
            y=ys_r,
            mode="lines",
            name=name,
            legendgroup=legendgroup or name,
            visible=visible,
            line=dict(color=color, width=line_width),
            customdata=custom_r,
            hovertemplate=(
                f"<b>{name}</b><br>"
                "MET: %{customdata[0]} (%{x:.2f} min)<br>"
                "Altitude: <b>%{y:.2f} km</b><br>"
                "Speed: %{customdata[1]}<br>"
                "Layer: %{customdata[2]}<br>"
                f"Tier: {tier_label} (alt:%{{customdata[3]}})"
                "<extra></extra>"
            ),
        ),
        **kw,
    )

    # Model-bridged camera-cutaway segment (drawn dotted & transparently tagged)
    model_df = df[df["alt_provenance"] == "model"]
    xs_m, ys_m, custom_m = break_gaps(model_df, max_gap_s=15.0)
    fig.add_trace(
        go.Scatter(
            x=xs_m,
            y=ys_m,
            mode="lines",
            name=f"{name} (cutaway model bridge)",
            legendgroup=legendgroup or name,
            showlegend=False,
            visible=visible,
            line=dict(color=color, width=max(1.6, line_width - 0.8), dash="dot"),
            opacity=0.65,
            customdata=custom_m,
            hovertemplate=(
                f"<b>{name} [Camera-Cutaway Model Bridge]</b><br>"
                "MET: %{customdata[0]} (%{x:.2f} min)<br>"
                "Altitude: <b>%{y:.2f} km</b><br>"
                "Speed: %{customdata[1]}<br>"
                "Layer: %{customdata[2]}<br>"
                "Note: Flight Replay alt:model bridge during booster-catch broadcast"
                "<extra></extra>"
            ),
        ),
        **kw,
    )


def build_ascent_figure(tracks: pd.DataFrame, anchors: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    add_atmosphere_layers(fig, y_max=535.0)

    # --- Tier 1A / 1B Dense Real Telemetry Tracks ---
    ss16_ship = tracks[tracks["track_id"] == "ss16_ship_ascent"]
    add_split_provenance_track(
        fig,
        ss16_ship,
        name="Starship F16 — Ship 43 (1 Hz HUD)",
        color="#DC2626",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.8,
        visible=True,
    )

    ss15_orb = tracks[(tracks["track_id"] == "ss15_ship_orbital") & (tracks["t_min"] <= 45.0)]
    add_split_provenance_track(
        fig,
        ss15_orb,
        name="Starship F15 — Ship 42 (30 s SpaceX Feed, to 278 km)",
        color="#EA580C",
        tier_label="Tier 1B: 30 s SpaceX Public Feed",
        line_width=2.5,
        visible=True,
    )

    ss15_1hz = tracks[tracks["track_id"] == "ss15_ship_ascent"]
    add_split_provenance_track(
        fig,
        ss15_1hz,
        name="Starship F15 — Ship 42 (1 Hz HUD Ascent)",
        color="#F59E0B",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.0,
        visible="legendonly",
    )

    ng2_s2 = tracks[tracks["track_id"] == "ng2_stage2"]
    add_split_provenance_track(
        fig,
        ng2_s2,
        name="New Glenn NG-2 — ESCAPADE Stage 2 (1 Hz HUD)",
        color="#2563EB",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.8,
        visible=True,
    )

    fh = tracks[tracks["track_id"] == "fh_demo1"]
    add_split_provenance_track(
        fig,
        fh,
        name="Falcon Heavy — Demo 1 (1 Hz HUD)",
        color="#059669",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.5,
        visible=True,
    )

    f9 = tracks[(tracks["track_id"] == "f9_chorus_stage2") & (tracks["alt_provenance"] != "model")]
    add_split_provenance_track(
        fig,
        f9,
        name="Falcon 9 — CHORUS High-LEO Ref (1 Hz HUD, 450 km)",
        color="#0891B2",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.1,
        visible=True,
    )

    # Toggleable Booster Recovery Arcs (Tier 1A)
    ss16_b = tracks[tracks["track_id"] == "ss16_booster"]
    add_split_provenance_track(
        fig,
        ss16_b,
        name="Starship F16 — Booster Arc (toggle)",
        color="#FCA5A5",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=1.8,
        visible="legendonly",
    )
    ng2_b = tracks[tracks["track_id"] == "ng2_stage1"]
    add_split_provenance_track(
        fig,
        ng2_b,
        name="New Glenn NG-2 — Booster Arc (toggle)",
        color="#93C5FD",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=1.8,
        visible="legendonly",
    )

    # --- Tier 2A / 2B Verified Anchor Points ONLY (NO connecting lines) ---
    # 1. SLS / Artemis II (within T+0..42 min)
    a2 = anchors[(anchors["vehicle"] == "SLS / Orion") & (anchors["t_min"] <= 42.0)].copy()
    a2_arow = a2[a2["data_tier"].str.contains("Tier 2A")]
    a2_mile = a2[a2["data_tier"].str.contains("Tier 2B")]

    fig.add_trace(
        go.Scatter(
            x=a2_mile["t_min"],
            y=a2_mile["alt_km"],
            mode="markers+text",
            name="SLS / Artemis II — Verified NASA Milestones (Tier 2B)",
            marker=dict(symbol="diamond", size=11, color="#7C3AED", line=dict(width=1.5, color="white")),
            text=["", "SRB Sep", "MECO (185 km)"],
            textposition=["top right", "middle right", "top left"],
            textfont=dict(size=10, color="#5B21B6"),
            error_y=dict(type="data", array=a2_mile["alt_uncertainty_km"], visible=True, color="#7C3AED", thickness=1.2),
            customdata=np.stack(
                [a2_mile["event"], a2_mile["notes"], a2_mile["source"], a2_mile["data_tier"]], axis=-1
            ),
            hovertemplate=(
                "<b>SLS / Artemis II</b> — %{customdata[0]}<br>"
                "MET: %{x:.2f} min | Altitude: <b>%{y:.1f} km</b><br>"
                "Tier: %{customdata[3]}<br>"
                "Notes: %{customdata[1]}<br>"
                "Source: %{customdata[2]}<extra></extra>"
            ),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=a2_arow["t_min"],
            y=a2_arow["alt_km"],
            mode="markers+text",
            name="SLS / Artemis II — Direct NASA AROW Telemetry (Tier 2A)",
            marker=dict(symbol="star", size=14, color="#6D28D9", line=dict(width=1.2, color="#FEF08A")),
            text=["AROW #1 (205 km)", "AROW #2 (246 km)"],
            textposition=["middle right", "top right"],
            textfont=dict(size=10, color="#4C1D95"),
            customdata=np.stack(
                [a2_arow["event"], a2_arow["speed_kmh"], a2_arow["notes"], a2_arow["source"]], axis=-1
            ),
            hovertemplate=(
                "<b>SLS / Artemis II (Direct NASA AROW)</b><br>"
                "Event: %{customdata[0]}<br>"
                "MET: %{x:.2f} min | Altitude: <b>%{y:.2f} km</b><br>"
                "Velocity: %{customdata[1]:,.0f} km/h<br>"
                "Notes: %{customdata[2]}<br>"
                "Source: %{customdata[3]}<extra></extra>"
            ),
        )
    )

    # 2. Starship F16 StarDash Apogee Anchor (Tier 2B)
    ss16_ap = anchors[(anchors["vehicle"] == "Starship") & (anchors["event"].str.contains("Apogee"))]
    fig.add_trace(
        go.Scatter(
            x=ss16_ap["t_min"],
            y=ss16_ap["alt_km"],
            mode="markers+text",
            name="Starship F16 — StarDash Feed Apogee (Tier 2B)",
            marker=dict(symbol="star-diamond", size=12, color="#DC2626", line=dict(width=1.2, color="white")),
            text=["F16 Apogee (278.5 km)"],
            textposition="top left",
            textfont=dict(size=10, color="#991B1B"),
            customdata=np.stack([ss16_ap["event"], ss16_ap["notes"], ss16_ap["source"]], axis=-1),
            hovertemplate=(
                "<b>Starship Flight 16</b> — %{customdata[0]}<br>"
                "MET: %{x:.2f} min | Altitude: <b>%{y:.1f} km</b><br>"
                "Notes: %{customdata[1]}<br>"
                "Source: %{customdata[2]}<extra></extra>"
            ),
        )
    )

    # 3. Long March 5B Verified Milestones (Tier 2B)
    cz5b = anchors[anchors["vehicle"] == "Long March 5B"]
    fig.add_trace(
        go.Scatter(
            x=cz5b["t_min"],
            y=cz5b["alt_km"],
            mode="markers",
            name="Long March 5B — Verified Milestones (Tier 2B)",
            marker=dict(symbol="square", size=9.5, color="#B45309", line=dict(width=1.2, color="white")),
            error_y=dict(type="data", array=cz5b["alt_uncertainty_km"], visible=True, color="#B45309", thickness=1.2),
            customdata=np.stack([cz5b["event"], cz5b["notes"], cz5b["source"]], axis=-1),
            hovertemplate=(
                "<b>Long March 5B (CZ-5B)</b> — %{customdata[0]}<br>"
                "MET: %{x:.2f} min | Altitude: <b>%{y:.1f} km</b><br>"
                "Notes: %{customdata[1]}<br>"
                "Source: %{customdata[2]}<extra></extra>"
            ),
        )
    )

    # 4. New Glenn NG-3 (BlueBird 7, Apr 19 2026) — Verified Milestones (NO NG-1)
    ng3_land = anchors[(anchors["mission"].str.contains("NG-3")) & (anchors["t_min"].notna())]
    fig.add_trace(
        go.Scatter(
            x=ng3_land["t_min"],
            y=ng3_land["alt_km"],
            mode="markers",
            name="New Glenn NG-3 — Verified Milestones (Tier 2B)",
            marker=dict(symbol="triangle-up", size=11, color="#0F766E", line=dict(width=1.2, color="white")),
            customdata=np.stack([ng3_land["event"], ng3_land["notes"], ng3_land["source"]], axis=-1),
            hovertemplate=(
                "<b>New Glenn NG-3 (BlueBird 7)</b> — %{customdata[0]}<br>"
                "MET: %{x:.2f} min | Altitude: <b>%{y:.1f} km</b><br>"
                "Notes: %{customdata[1]}<br>"
                "Source: %{customdata[2]}<extra></extra>"
            ),
        )
    )

    # --- Layout & Interactive Scale / Window Controls ---
    # Build log-safe annotation y-coordinate updates so labels track log10(y) accurately
    linear_ann_updates: dict[str, float] = {}
    log_ann_updates: dict[str, float] = {}
    for idx, ann in enumerate(fig.layout.annotations):
        if ann.yref == "y" and ann.y is not None:
            y_lin = float(ann.y)
            linear_ann_updates[f"annotations[{idx}].y"] = y_lin
            log_ann_updates[f"annotations[{idx}].y"] = float(np.log10(max(y_lin, 1.0)))

    fig.update_layout(
        title=dict(
            text=(
                "<b>Heavy-Lift Rocket Trajectories Across Earth's Atmospheric & Ionospheric Layers</b><br>"
                "<span style='font-size:12px;color:#475569;'>"
                "Verified telemetry only (Tier 1A/1B solid lines; dotted = Flight Replay cutaway model bridge; "
                "Tier 2A/2B anchors uninterpolated · New Glenn: NG-2 track & NG-3 milestones)"
                "</span>"
            ),
            x=0.01,
            xanchor="left",
            y=0.975,
        ),
        template="plotly_white",
        paper_bgcolor="#FAFAFC",
        plot_bgcolor="#FFFFFF",
        height=800,
        margin=dict(l=70, r=25, t=132, b=72),
        hovermode="closest",
        xaxis=dict(
            title="Mission Elapsed Time — T+ (minutes)",
            range=[0, 41.5],
            showgrid=True,
            gridcolor="rgba(148,163,184,0.22)",
            zeroline=True,
            zerolinecolor="#94A3B8",
        ),
        yaxis=dict(
            title="Altitude Above Mean Earth Surface (km)",
            range=[0, 535],
            type="linear",
            showgrid=True,
            gridcolor="rgba(148,163,184,0.22)",
            zeroline=True,
            zerolinecolor="#94A3B8",
        ),
        legend=dict(
            orientation="v",
            yanchor="top",
            y=0.98,
            xanchor="left",
            x=1.015,
            bgcolor="rgba(255,255,255,0.92)",
            bordercolor="#E2E8F0",
            borderwidth=1,
            font=dict(size=10.5),
            title=dict(text="<b>Trajectories & Data Tiers</b><br><span style='font-size:9px;color:#64748B;'>Click to toggle</span>"),
        ),
        updatemenus=[
            dict(
                type="buttons",
                direction="right",
                x=0.0,
                y=1.085,
                xanchor="left",
                yanchor="top",
                bgcolor="#F1F5F9",
                bordercolor="#CBD5E1",
                font=dict(size=10.5),
                buttons=[
                    dict(
                        label="Linear Y (0–535 km)",
                        method="relayout",
                        args=[{"yaxis.type": "linear", "yaxis.range": [0, 535], **linear_ann_updates}],
                    ),
                    dict(
                        label="Log Y (Expand 0–100 km)",
                        method="relayout",
                        args=[
                            {
                                "yaxis.type": "log",
                                "yaxis.range": [float(np.log10(1.0)), float(np.log10(600.0))],
                                **log_ann_updates,
                            }
                        ],
                    ),
                    dict(
                        label="Zoom 0–165 km",
                        method="relayout",
                        args=[{"yaxis.type": "linear", "yaxis.range": [0, 165], **linear_ann_updates}],
                    ),
                ],
            ),
            dict(
                type="buttons",
                direction="right",
                x=1.0,
                y=1.085,
                xanchor="right",
                yanchor="top",
                bgcolor="#F1F5F9",
                bordercolor="#CBD5E1",
                font=dict(size=10.5),
                buttons=[
                    dict(
                        label="T+0–42m",
                        method="relayout",
                        args=[{"xaxis.range": [0, 41.5]}],
                    ),
                    dict(
                        label="T+0–18m",
                        method="relayout",
                        args=[{"xaxis.range": [0, 18.5]}],
                    ),
                    dict(
                        label="T+0–11.5m",
                        method="relayout",
                        args=[{"xaxis.range": [0, 11.5]}],
                    ),
                ],
            ),
        ],
    )

    return fig


def build_orbital_and_dwell_figure(
    tracks: pd.DataFrame, anchors: pd.DataFrame, dwell: pd.DataFrame
) -> go.Figure:
    fig = make_subplots(
        rows=2,
        cols=1,
        row_heights=[0.60, 0.40],
        vertical_spacing=0.14,
        subplot_titles=(
            "<b>A. Extended 2-Hour Ionosphere Profile — Why Altitude & In-Space Burns Dominate Coupling</b>",
            "<b>B. Verified Ionosphere Dwell Time by Real Telemetry Track (E-Layer 90–150 km vs. F-Layer 150–500 km)</b>",
        ),
    )

    # --- Top Panel: Extended 2-hour orbital & in-space burn comparison ---
    add_atmosphere_layers(fig, row=1, col=1, y_max=535.0, compact_labels=True)

    ss15_orb = tracks[tracks["track_id"] == "ss15_ship_orbital"]
    add_split_provenance_track(
        fig,
        ss15_orb,
        name="Starship F15 — Ship 42 (30 s SpaceX Feed, 262–278 km LEO)",
        color="#EA580C",
        tier_label="Tier 1B: 30 s SpaceX Public Feed",
        line_width=2.8,
        row=1,
        col=1,
    )

    f9 = tracks[(tracks["track_id"] == "f9_chorus_stage2") & (tracks["alt_provenance"] != "model")]
    add_split_provenance_track(
        fig,
        f9,
        name="Falcon 9 — CHORUS Stage 2 (1 Hz, climbs to 450 km)",
        color="#0891B2",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.2,
        row=1,
        col=1,
    )

    ng2_s2 = tracks[tracks["track_id"] == "ng2_stage2"]
    add_split_provenance_track(
        fig,
        ng2_s2,
        name="New Glenn NG-2 — ESCAPADE Stage 2 (1 Hz)",
        color="#2563EB",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.4,
        row=1,
        col=1,
    )

    ss16_ship = tracks[tracks["track_id"] == "ss16_ship_ascent"]
    add_split_provenance_track(
        fig,
        ss16_ship,
        name="Starship F16 — Ship 43 (1 Hz Ascent)",
        color="#DC2626",
        tier_label="Tier 1A: 1 Hz Webcast OCR",
        line_width=2.4,
        row=1,
        col=1,
    )

    # Artemis II full 2-hr verified anchors (including PRM at T+49m and AROW Apogee Raise Burn at T+109m!)
    a2_all = anchors[anchors["vehicle"] == "SLS / Orion"].copy()
    fig.add_trace(
        go.Scatter(
            x=a2_all["t_min"],
            y=a2_all["alt_km"],
            mode="markers",
            name="SLS / Artemis II — NASA Milestones & AROW State Vectors (Tier 2A/2B)",
            marker=dict(
                symbol=[
                    "star" if "Tier 2A" in t else "diamond"
                    for t in a2_all["data_tier"]
                ],
                size=[16 if "Apogee Raise" in e else (13 if "Tier 2A" in t else 10) for e, t in zip(a2_all["event"], a2_all["data_tier"])],
                color=["#7C3AED" if "Apogee Raise" not in e else "#9333EA" for e in a2_all["event"]],
                line=dict(width=1.5, color="#FEF08A"),
            ),
            customdata=np.stack(
                [a2_all["event"], a2_all["data_tier"], a2_all["notes"], a2_all["source"]], axis=-1
            ),
            hovertemplate=(
                "<b>SLS / Artemis II</b> — %{customdata[0]}<br>"
                "MET: %{x:.2f} min | Altitude: <b>%{y:.1f} km</b><br>"
                "Tier: %{customdata[1]}<br>"
                "Notes: %{customdata[2]}<br>"
                "Source: %{customdata[3]}<extra></extra>"
            ),
        ),
        row=1,
        col=1,
    )

    # Callout on Artemis II Apogee Raise Burn (NCKU ionospheric hole event!)
    fig.add_annotation(
        x=109.02,
        y=195.1,
        xref="x",
        yref="y",
        text=(
            "<b>Artemis II ICPS Apogee Raise Burn</b><br>"
            "NASA AROW: T+109.0 min · 195.1 km · 31,032 km/h<br>"
            "<i>Direct F-layer exhaust → ~50° lon (~5,000 km) TEC hole (NCKU preprint)</i>"
        ),
        showarrow=True,
        arrowhead=2,
        arrowcolor="#7C3AED",
        ax=-130,
        ay=-95,
        align="left",
        font=dict(size=10, color="#4C1D95"),
        bgcolor="rgba(245, 243, 255, 0.94)",
        bordercolor="#7C3AED",
        borderwidth=1.2,
        borderpad=5,
    )

    # Callout on Artemis II PRM
    fig.add_annotation(
        x=49.0,
        y=188.0,
        xref="x",
        yref="y",
        text="<b>Artemis II PRM</b> (~T+49 min, ~188 km)",
        showarrow=True,
        arrowhead=2,
        arrowcolor="#7C3AED",
        ax=0,
        ay=45,
        font=dict(size=9.5, color="#5B21B6"),
        bgcolor="rgba(245, 243, 255, 0.9)",
        bordercolor="#C4B5FD",
        borderwidth=1,
        borderpad=3,
    )

    # NG-3 verified anomalous perigee reference line
    fig.add_hline(
        y=154.0,
        line_dash="dashdot",
        line_color="#0F766E",
        line_width=1.3,
        row=1,
        col=1,
    )
    fig.add_annotation(
        x=0.008,
        xref="x domain",
        y=154.0,
        yref="y",
        text="New Glenn NG-3 Anomalous Perigee: 154 km (viscous drag → BlueBird 7 lost; target 460 km)",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        font=dict(size=9.5, color="#134E4A"),
        bgcolor="rgba(240, 253, 250, 0.85)",
        borderpad=2,
    )

    # --- Bottom Panel: Ionosphere Dwell Time Grouped Horizontal Bar Chart ---
    # Exclude the 23.5-hr full mission row from the seconds bar scale (note it clearly in subtitle/annotation)
    # so ascent/first-2-hr tracks remain readable on the same axis.
    bar_df = dwell[dwell["track_id"] != "ss15_ship_full_mission"].copy()
    bar_df = bar_df.iloc[::-1]  # top-to-bottom order

    e_text = [
        (f"{s:.0f} s ({s/60:.1f} m)" + ("*" if mb > 0 else "")) if s > 0 else ""
        for s, mb in zip(bar_df["e_layer_90_150_s"], bar_df["model_bridge_pct"])
    ]
    f_text = [
        ""
        if s <= 0
        else (f"≥{s:,.0f} s (≥{s/60:.1f} m)" if lb else f"{s:,.0f} s ({s/60:.1f} m)")
        for s, lb in zip(bar_df["f_layer_150_500_s"], bar_df["f_layer_lower_bound"])
    ]

    fig.add_trace(
        go.Bar(
            y=bar_df["label"],
            x=bar_df["e_layer_90_150_s"],
            orientation="h",
            name="E-Layer Dwell (90–150 km)",
            marker_color="#F59E0B",
            text=e_text,
            textposition="outside",
            textfont=dict(size=10, color="#92400E"),
            customdata=np.stack(
                [bar_df["window_note"], bar_df["peak_alt_km"], bar_df["model_bridge_pct"]], axis=-1
            ),
            hovertemplate=(
                "<b>%{y}</b><br>"
                "E-Layer (90–150 km): <b>%{x:.1f} s</b><br>"
                "Window: %{customdata[0]}<br>"
                "Peak Alt: %{customdata[1]} km | Model-bridged: %{customdata[2]}%<extra></extra>"
            ),
        ),
        row=2,
        col=1,
    )

    fig.add_trace(
        go.Bar(
            y=bar_df["label"],
            x=bar_df["f_layer_150_500_s"],
            orientation="h",
            name="F-Layer Dwell (150–500 km)",
            marker_color="#7C3AED",
            text=f_text,
            textposition="outside",
            textfont=dict(size=10, color="#5B21B6"),
            customdata=np.stack(
                [bar_df["window_note"], bar_df["peak_alt_km"], bar_df["f_layer_lower_bound"]], axis=-1
            ),
            hovertemplate=(
                "<b>%{y}</b><br>"
                "F-Layer (150–500 km): <b>%{x:,.1f} s</b><br>"
                "Window: %{customdata[0]}<br>"
                "Peak Alt: %{customdata[1]} km | Truncated lower bound: %{customdata[2]}<extra></extra>"
            ),
        ),
        row=2,
        col=1,
    )

    fig.update_layout(
        title=dict(
            text=(
                "<b>Ionospheric Coupling & Verified E/F-Layer Dwell Times</b><br>"
                "<span style='font-size:12px;color:#475569;'>"
                "≥ denotes lower bound where HUD ended inside F-layer · * includes Flight Replay camera-cutaway alt:model bridge · "
                "Full Starship F15 23.5-hr mission logged 816.5 s (13.6 min) in E-layer & 78,728 s (21.87 hrs) in F-layer"
                "</span>"
            ),
            x=0.02,
            xanchor="left",
            y=0.98,
        ),
        template="plotly_white",
        paper_bgcolor="#FAFAFC",
        plot_bgcolor="#FFFFFF",
        height=1080,
        barmode="group",
        margin=dict(l=245, r=30, t=115, b=65),
        hovermode="closest",
        legend=dict(
            orientation="v",
            yanchor="top",
            y=0.98,
            xanchor="left",
            x=1.015,
            bgcolor="rgba(255,255,255,0.92)",
            bordercolor="#E2E8F0",
            borderwidth=1,
            font=dict(size=10),
            title=dict(text="<b>Tracks & Regions</b>"),
        ),
    )

    fig.update_xaxes(
        title_text="Mission Elapsed Time — T+ (minutes)",
        range=[0, 122],
        showgrid=True,
        gridcolor="rgba(148,163,184,0.22)",
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title_text="Altitude (km)",
        range=[0, 535],
        showgrid=True,
        gridcolor="rgba(148,163,184,0.22)",
        row=1,
        col=1,
    )
    fig.update_xaxes(
        title_text="Observed Dwell Time (seconds — log scale to compare ascent seconds vs. 2-hour orbital dwell)",
        type="log",
        range=[np.log10(40), np.log10(25000)],
        showgrid=True,
        gridcolor="rgba(148,163,184,0.22)",
        row=2,
        col=1,
    )
    fig.update_yaxes(
        showgrid=False,
        row=2,
        col=1,
    )

    return fig


def main() -> None:
    tracks = pd.read_csv(PROC_DIR / "telemetry_tracks.csv")
    anchors = pd.read_csv(PROC_DIR / "trajectory_reference_anchors.csv")
    dwell = pd.read_csv(PROC_DIR / "ionosphere_dwell_times.csv")

    fig_ascent = build_ascent_figure(tracks, anchors)
    out_ascent = PLOTS_DIR / "rocket_trajectories_ascent.html"
    fig_ascent.write_html(out_ascent, include_plotlyjs="cdn", full_html=True)

    fig_dwell = build_orbital_and_dwell_figure(tracks, anchors, dwell)
    out_dwell = PLOTS_DIR / "ionosphere_orbital_and_dwell.html"
    fig_dwell.write_html(out_dwell, include_plotlyjs="cdn", full_html=True)

    print(f"Wrote {out_ascent} ({out_ascent.stat().st_size:,} bytes)")
    print(f"Wrote {out_dwell} ({out_dwell.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
