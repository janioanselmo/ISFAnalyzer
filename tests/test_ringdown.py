"""Decremento e janela de ringing com sinais de amortecimento conhecido."""

from __future__ import annotations

import numpy as np
import pytest

from ensaisf.analysis import ringdown_metrics

FREQ_HZ = 30e3
TAU_US = 60.0


def rise_and_decay(tau_us=TAU_US, noise=0.0, seed=0, peak_us=100.0):
    """Linear rise until ``peak_us``, exponential decay afterwards."""
    t = -100e-6 + np.arange(60_001) * 1e-8
    t_us = t * 1e6
    y = np.where(t < 0, 0, np.where(t_us < peak_us, t_us / peak_us, np.exp(-(t_us - peak_us) / tau_us)))
    y = 300 * y * np.sin(2 * np.pi * FREQ_HZ * t)
    return t, y + np.random.default_rng(seed).normal(0, noise * 300, t.size)


def undamped(jitter, seed):
    """Constant oscillation: only the height of each lobe changes, at random."""
    t = np.arange(66_001) * 1e-8
    lobes = 1 + np.random.default_rng(seed).normal(0, jitter, 60)
    return t, 300 * lobes[(t * FREQ_HZ * 2).astype(int)] * np.sin(2 * np.pi * FREQ_HZ * t)


def measure(t, y, start=-100, end=500, **options):
    return ringdown_metrics("x", t, y, start, end, min_peak_distance_us=5.0, **options)


@pytest.mark.parametrize("window", [(-100, 500), (100, 400)])
@pytest.mark.parametrize("unbiased", [False, True])
def test_clean_decay_gives_the_true_decrement(window, unbiased):
    metrics = measure(*rise_and_decay(), *window, peak_threshold_fraction=0.02, unbiased_decrement=unbiased)
    true_decrement = 1e6 / FREQ_HZ / TAU_US
    assert metrics["log_decrement"] == pytest.approx(true_decrement, rel=0.03)
    assert metrics["quality_factor_q"] == pytest.approx(np.pi / true_decrement, rel=0.03)


def test_signal_without_decay_has_no_systematic_decrement():
    new, old = [], []
    for seed in range(20):
        metrics = measure(*undamped(0.10, seed), 0, 660, baseline_mode="none")
        new.append(np.nan_to_num(metrics["log_decrement_todos_os_pares"]))
        old.append(metrics["log_decrement_so_quedas"])
    assert np.median(old) > 0.08  # the default definition saw a decay of 8% per cycle or more
    assert np.median(new) < 0.03


def test_window_starting_at_the_peak_measures_only_the_decay():
    t, y = rise_and_decay()
    whole = measure(t, y)
    decay = measure(t, y, start_after_peak=True)
    assert decay["tau_envelope_us"] == pytest.approx(TAU_US, rel=0.03)
    assert abs(whole["tau_envelope_us"] - TAU_US) > 0.2 * TAU_US
    assert whole["ring_start_us"] == -100
    assert decay["ring_start_us"] == decay["ring_peak_time_us"] == whole["ring_peak_time_us"]
    assert decay["ring_start_us"] == pytest.approx(92, abs=3)
    assert decay["ring_duration_us"] == pytest.approx(500 - decay["ring_start_us"], abs=0.1)


@pytest.mark.parametrize("tau_us, noise", [(60.0, 0.01), (60.0, 0.03), (200.0, 0.01), (200.0, 0.03)])
def test_noise_after_the_decay_does_not_take_over_the_decrement(tau_us, noise):
    true_decrement = 1e6 / FREQ_HZ / tau_us
    runs = [measure(*rise_and_decay(tau_us, noise, seed)) for seed in range(6)]
    new = np.nanmedian([run["log_decrement_todos_os_pares"] for run in runs])
    old = np.nanmedian([run["log_decrement_so_quedas"] for run in runs])
    assert abs(new - true_decrement) < abs(old - true_decrement)
    assert new == pytest.approx(true_decrement, rel=0.30)


def test_option_chooses_the_decrement_behind_q():
    signal = rise_and_decay(200.0, 0.03)
    default, unbiased = measure(*signal), measure(*signal, unbiased_decrement=True)
    assert default["log_decrement"] == default["log_decrement_so_quedas"]
    assert unbiased["log_decrement"] == default["log_decrement_todos_os_pares"]
    assert unbiased["quality_factor_q"] == pytest.approx(np.pi / unbiased["log_decrement"], rel=0.01)
    assert unbiased["quality_factor_q"] != default["quality_factor_q"]
