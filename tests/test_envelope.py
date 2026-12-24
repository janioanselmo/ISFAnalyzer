"""Cristas e envoltória com decaimentos sintéticos de constante de tempo conhecida."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ensaisf.domain.envelope_analysis import (
    auto_select_positive_peak_ids,
    fit_selected_envelope_only,
    robust_upper_peak_candidates_from_waveform,
)

TAU_US = 100.0
FREQ_HZ = 30e3


def ringdown(amplitude, role="current", noise=0.0, seed=0, freq=FREQ_HZ):
    t = -100e-6 + np.arange(60_000) * 1e-8
    y = amplitude * np.exp(-t / (TAU_US * 1e-6)) * np.cos(2 * np.pi * freq * t)
    y = np.where(t < 0, 0.0, y)
    y += np.random.default_rng(seed).normal(0, noise * amplitude, t.size) if noise else 0.0
    return {"time_s": t, "value": y, "role": role}


def crests(item, **options):
    table, _raw = robust_upper_peak_candidates_from_waveform(
        item, -100, 500, "t<0", threshold_fraction=0.0225, min_distance_us=5.0, max_candidates=32, **options
    )
    return table


def tau_of_last_three(table):
    ids = auto_select_positive_peak_ids(table, "Últimos N picos", 3)
    return fit_selected_envelope_only(table, ids, "Somente máximos", "x")[0]["tau_us"]


@pytest.mark.parametrize("amplitude", [0.3, 4.0, 20.0, 300.0])
def test_current_crests_do_not_depend_on_the_unit_scale(amplitude):
    table = crests(ringdown(amplitude))
    assert len(table) >= 10
    assert tau_of_last_three(table) == pytest.approx(TAU_US, rel=0.01)


def test_small_voltage_falls_back_to_the_relative_floor():
    assert tau_of_last_three(crests(ringdown(2.0, "voltage"))) == pytest.approx(TAU_US, rel=0.01)


def test_voltage_floor_is_kept_by_default_and_adjustable():
    item = ringdown(300.0, "voltage")
    default = crests(item)
    assert len(crests(item, voltage_lobe_floor=50.0)) < len(default)
    assert len(crests(item, voltage_lobe_floor=8.0)) == len(default)


def test_noise_crests_option_brings_tau_closer_to_the_true_value():
    taus = {False: [], True: []}
    for seed in range(4):
        item = ringdown(300.0, "voltage", noise=0.01, seed=seed)
        for reject in taus:
            taus[reject].append(tau_of_last_three(crests(item, reject_noise_crests=reject)))
    error = {k: abs(np.median(v) - TAU_US) for k, v in taus.items()}
    assert error[True] < 0.7 * error[False]


def test_period_limits_are_adjustable():
    item = ringdown(300.0, "voltage", freq=100e3)  # 10 µs, below the default 15 µs
    period = crests(item, period_range_us=(5.0, 160.0))["estimated_period_us"].median()
    assert period == pytest.approx(10.0, rel=0.02)


def fit(times_us, amplitudes):
    table = pd.DataFrame(
        {"peak_id": range(len(times_us)), "tipo": "positivo", "tempo_us": times_us, "amplitude": amplitudes}
    )
    return fit_selected_envelope_only(table, list(table["peak_id"]), "Somente máximos", "x")


def test_crest_below_zero_is_left_out_instead_of_mirrored():
    times = np.array([0.0, 33.0, 67.0, 100.0])
    amplitudes = 300 * np.exp(-times / TAU_US)
    amplitudes[-1] = -40.0
    metrics, table = fit(times, amplitudes)
    assert metrics["tau_us"] == pytest.approx(TAU_US, rel=1e-6)
    assert (metrics["n_picos_fit"], metrics["cristas_descartadas"], len(table)) == (3, 1, 3)
    assert min(metrics["fit_points_display_amplitude"]) > 0


@pytest.mark.parametrize("amplitudes, discarded", [([100.0, -50.0], 1), ([-100.0, -50.0], 2), ([100.0, 0.0], 1)])
def test_no_tau_from_fewer_than_two_positive_crests(amplitudes, discarded):
    metrics, _table = fit([0.0, 33.0], amplitudes)
    assert np.isnan(metrics["tau_us"])
    assert metrics["cristas_descartadas"] == discarded
