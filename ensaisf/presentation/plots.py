from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from ensaisf.analysis import decimate_for_plot, slice_window_us, subtract_baseline
from ensaisf.domain.channel_metrics import add_channel_columns, split_sequences_by_folder
from ensaisf.presentation.theme import SERIES_COLORS_HEX


def plot_sequence_trend(metrics_df: pd.DataFrame, waveforms: list[dict], role_label: str) -> go.Figure:
    """Plot peak amplitude across pulse index for one signal type, one curve per folder."""
    data = add_channel_columns(metrics_df, waveforms)
    data = data[data["tipo_sinal"] == role_label].copy()
    data = data.sort_values("pulso")
    fig = go.Figure()
    sequences = split_sequences_by_folder(data, waveforms)
    for folder, sequence in sequences:
        name = f"Pico absoluto — {role_label}"
        fig.add_trace(
            go.Scatter(
                x=sequence["pulso"],
                y=sequence["pico_abs_corrigido"],
                mode="lines+markers",
                name=f"{name} — {folder}" if len(sequences) > 1 else name,
            )
        )
    fig.update_layout(
        height=360,
        xaxis_title="Pulso",
        yaxis_title="Pico absoluto corrigido",
        hovermode="x unified",
        margin=dict(l=40, r=20, t=30, b=40),
    )
    fig.update_xaxes(showgrid=True)
    fig.update_yaxes(showgrid=True)
    return fig


def plot_waveforms(
    waveforms: list[dict],
    normalize: bool = False,
    corrected: bool = False,
    baseline_mode: str = "t<0",
    max_points: int = 30_000,
    start_us: float | None = None,
    end_us: float | None = None,
):
    fig = go.Figure()

    for idx, item in enumerate(waveforms):
        color = item.get("series_color_hex", SERIES_COLORS_HEX[idx % len(SERIES_COLORS_HEX)])
        t = item["time_s"]
        y = item["value"].astype(float)

        if corrected:
            y, _baseline = subtract_baseline(t, y, mode=baseline_mode)

        if start_us is not None or end_us is not None:
            t, y, _indices = slice_window_us(t, y, start_us, end_us)

        if len(t) == 0:
            continue

        if normalize:
            denom = np.max(np.abs(y))
            if denom > 0:
                y = y / denom

        t_plot, y_plot = decimate_for_plot(t, y, max_points=max_points)
        fig.add_trace(
            go.Scattergl(
                x=t_plot * 1e6,
                y=y_plot,
                mode="lines",
                name=item["name"],
                line=dict(color=color),
            )
        )

    fig.update_layout(
        height=560,
        xaxis_title="Tempo (µs)",
        yaxis_title="Amplitude normalizada" if normalize else "Amplitude",
        hovermode="x unified",
        legend_title="Arquivo",
        margin=dict(l=40, r=20, t=40, b=40),
    )
    fig.update_xaxes(showgrid=True)
    fig.update_yaxes(showgrid=True)
    return fig


def plot_envelope_comparison(envelope_df: pd.DataFrame, normalize: bool = True, log_y: bool = False):
    """Compare fitted exponential envelopes from multiple loaded files."""
    fig = go.Figure()
    if envelope_df.empty:
        return fig

    for idx, (_, row) in enumerate(envelope_df.iterrows()):
        if not np.isfinite(row.get("tau_us", np.nan)) or not np.isfinite(row.get("a0", np.nan)):
            continue
        duration = row.get("ultimo_pico_us", np.nan) - row.get("t0_us", np.nan)
        if not np.isfinite(duration) or duration <= 0:
            duration = row["tau_us"] * 3.0
        x_us = np.linspace(0.0, duration, 500)
        y = np.exp(-x_us / row["tau_us"]) if normalize else row["a0"] * np.exp(-x_us / row["tau_us"])
        color = row.get("series_color", SERIES_COLORS_HEX[idx % len(SERIES_COLORS_HEX)])
        fig.add_trace(
            go.Scatter(
                x=x_us,
                y=y,
                mode="lines",
                name=str(row["arquivo"]),
                line=dict(color=color, width=2.5),
            )
        )

    fig.update_layout(
        height=520,
        xaxis_title="Tempo relativo ao primeiro pico usado no ajuste (µs)",
        yaxis_title="Amplitude normalizada" if normalize else "Amplitude da envoltória",
        hovermode="x unified",
        margin=dict(l=40, r=20, t=40, b=40),
    )
    fig.update_xaxes(showgrid=True)
    fig.update_yaxes(showgrid=True, type="log" if log_y else "linear")
    return fig
