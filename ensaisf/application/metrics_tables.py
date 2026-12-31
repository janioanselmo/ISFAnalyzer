from __future__ import annotations

import pandas as pd

from ensaisf.analysis import metrics_dataframe, ringdown_metrics, waveform_metrics
from ensaisf.domain.channel_metrics import add_channel_columns


def _blank_voltage_only_metrics(rows: list[dict], waveforms: list[dict], keys: tuple[str, ...]) -> None:
    """V²/R energy and electric field have no meaning for a channel in amperes."""
    for row, item in zip(rows, waveforms):
        if item.get("role") == "current":
            row.update({key: float("nan") for key in keys})


def current_square_integral(comparison: pd.DataFrame, resistance_ohm: float) -> pd.DataFrame:
    """Comparison of two currents: ∫i² in A²·s in place of V²/R energy; the percent change is the same."""
    out = comparison.copy()
    row = out["metrica"] == "ring_energy_resistive_j"
    out.loc[row, ["before", "after", "delta"]] *= resistance_ohm
    out.loc[row, "metrica"] = "ring_integral_i2_a2s"
    return out


def build_waveform_metrics_table(
    waveforms: list[dict],
    gap_mm: float,
    resistance_ohm: float,
    threshold_fraction: float,
    baseline_mode: str,
) -> tuple[list[dict], pd.DataFrame]:
    rows = [
        waveform_metrics(
            name=item["name"],
            time_s=item["time_s"],
            value=item["value"],
            gap_mm=gap_mm,
            resistance_ohm=resistance_ohm,
            threshold_fraction=threshold_fraction,
            baseline_mode=baseline_mode,
        )
        for item in waveforms
    ]
    _blank_voltage_only_metrics(rows, waveforms, ("energia_resistiva_j", "campo_v_m", "campo_kv_cm"))
    return rows, add_channel_columns(metrics_dataframe(rows), waveforms)


def add_ring_start_option(table: pd.DataFrame, start_after_peak: bool) -> pd.DataFrame:
    """Record, as the last column, where the ringing window was told to start."""
    return table.assign(opcao_inicio_ringing="maior_pico" if start_after_peak else "inicio_da_janela")


def build_ring_metrics_table(
    waveforms: list[dict],
    ring_start_us: float,
    ring_end_us: float,
    baseline_mode: str,
    resistance_ohm: float,
    peak_threshold_fraction: float,
    min_peak_distance_us: float,
    start_after_peak: bool = False,
    unbiased_decrement: bool = False,
) -> tuple[list[dict], pd.DataFrame]:
    rows = [
        ringdown_metrics(
            name=item["name"],
            time_s=item["time_s"],
            value=item["value"],
            start_us=ring_start_us,
            end_us=ring_end_us,
            baseline_mode=baseline_mode,
            resistance_ohm=resistance_ohm,
            peak_threshold_fraction=peak_threshold_fraction,
            min_peak_distance_us=min_peak_distance_us,
            start_after_peak=start_after_peak,
            unbiased_decrement=unbiased_decrement,
        )
        for item in waveforms
    ]
    _blank_voltage_only_metrics(rows, waveforms, ("ring_energy_resistive_j",))
    table = add_channel_columns(metrics_dataframe(rows), waveforms)
    return rows, add_ring_start_option(table, start_after_peak)


def rise_in_window_count(ring_metrics: pd.DataFrame) -> int:
    """Files whose window starts more than one period before their largest peak."""
    lead_us = ring_metrics["ring_peak_time_us"] - ring_metrics["ring_start_us"]
    return int((lead_us > ring_metrics["period_peaks_us"]).sum())
