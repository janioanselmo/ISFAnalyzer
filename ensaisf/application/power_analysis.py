from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ensaisf.analysis import (
    align_current_to_voltage,
    estimate_baseline,
    slice_window_us,
    trapezoid_integral,
    vi_metrics,
)


@dataclass
class PowerAnalysis:
    """Aligned V/I pair, instantaneous power and metrics of the integration window."""

    time_s: np.ndarray
    voltage_v: np.ndarray
    current_a: np.ndarray
    power_w: np.ndarray
    metrics: dict
    partial_overlap: bool


def analyze_power(
    voltage_item: dict,
    current_item: dict,
    current_scale: float = 1.0,
    *,
    remove_offset: bool = False,
    baseline_mode: str = "t<0",
    start_us: float | None = None,
    end_us: float | None = None,
) -> PowerAnalysis:
    """Power, energy and impedance of a V/I pair.

    By default the signals are used as measured and the whole common record is
    integrated. A probe offset then accumulates in energy and charge, but a real
    DC level in the load looks exactly the same in the waveform; that choice
    belongs to the user (``remove_offset``). The energy is always reported both
    ways, so the effect of the offset is visible.
    """
    t, v, i = align_current_to_voltage(
        voltage_item["time_s"],
        voltage_item["value"],
        current_item["time_s"],
        current_item["value"],
        current_scale_a_per_unit=current_scale,
    )
    partial_overlap = len(t) < len(voltage_item["time_s"])
    offset_v = estimate_baseline(voltage_item["time_s"], voltage_item["value"], mode=baseline_mode)
    offset_i = current_scale * estimate_baseline(
        current_item["time_s"], current_item["value"], mode=baseline_mode
    )

    if start_us is not None or end_us is not None:
        _t, _v, window = slice_window_us(t, v, start_us, end_us)
        t, v, i = t[window], v[window], i[window]
    if len(t) < 2:
        return PowerAnalysis(t, v, i, v * i, {}, partial_overlap)

    energy_measured = trapezoid_integral(v * i, t)
    energy_no_offset = trapezoid_integral((v - offset_v) * (i - offset_i), t)
    if remove_offset:
        v = v - offset_v
        i = i - offset_i

    # Full resolution on purpose: taking one sample in N folded high-frequency
    # noise into the spectrum and limited the V-I delay to N sampling steps.
    metrics = vi_metrics(t, v, i)
    metrics.update(
        {
            "offset_v": offset_v,
            "offset_i_a": offset_i,
            "offset_removido": float(remove_offset),
            "energia_sinais_medidos_j": energy_measured,
            "energia_sem_offset_j": energy_no_offset,
            "integracao_inicio_us": float(t[0] * 1e6),
            "integracao_fim_us": float(t[-1] * 1e6),
        }
    )
    return PowerAnalysis(t, v, i, v * i, metrics, partial_overlap)
