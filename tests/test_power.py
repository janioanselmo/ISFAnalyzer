"""Energia, atraso e redução de pontos, com sinais de resposta conhecida."""

import numpy as np
import pytest

from ensaisf.analysis import decimate_for_plot
from ensaisf.application.power_analysis import analyze_power

R, V0, TAU, F = 50.0, 300.0, 60e-6, 30e3


def pair(offset_v=0.0, offset_i=0.0, delay=0.0, dt=1e-8, noise=0.0):
    """V = V0·exp(-t/tau)·sen(wt) a partir de t=0, sobre um resistor R."""
    t = np.arange(-100e-6, 500e-6, dt)
    rng = np.random.default_rng(1)

    def ringing(x):
        return np.where(x >= 0, np.exp(-np.maximum(x, 0) / TAU) * np.sin(2 * np.pi * F * x), 0)

    v = V0 * ringing(t) + offset_v
    i = V0 / R * ringing(t - delay) + offset_i
    v = v + noise * V0 * rng.normal(size=t.size)
    i = i + noise * V0 / R * rng.normal(size=t.size)
    return {"time_s": t, "value": v}, {"time_s": t, "value": i}


def true_energy():
    w = 2 * np.pi * F
    a = 2 / TAU
    return V0**2 / R * 0.5 * (1 / a - a / (a**2 + 4 * w**2))


def test_energy_without_offset_is_exact_in_both_modes():
    v, i = pair()
    for remove in (False, True):
        m = analyze_power(v, i, remove_offset=remove).metrics
        assert m["energia_j"] == pytest.approx(true_energy(), rel=1e-3)
        assert m["resistencia_efetiva_ohm"] == pytest.approx(R, rel=1e-3)


def test_offset_is_kept_by_default_and_removed_on_request():
    v, i = pair(offset_v=5.0, offset_i=0.5)
    measured = analyze_power(v, i).metrics
    clean = analyze_power(v, i, remove_offset=True).metrics
    assert measured["energia_j"] == np.trapezoid(v["value"] * i["value"], v["time_s"])
    assert measured["energia_j"] / true_energy() > 1.05
    assert clean["energia_j"] == pytest.approx(true_energy(), rel=1e-3)
    assert clean["resistencia_efetiva_ohm"] == pytest.approx(R, rel=1e-3)
    assert (clean["offset_v"], clean["offset_i_a"]) == pytest.approx((5.0, 0.5))
    for m in (measured, clean):  # os dois valores aparecem sempre
        assert m["energia_sinais_medidos_j"] == measured["energia_j"]
        assert m["energia_sem_offset_j"] == pytest.approx(clean["energia_j"])


def test_offset_follows_the_current_scale():
    v, i = pair(offset_i=0.5)
    assert analyze_power(v, i, 10.0).metrics["offset_i_a"] == pytest.approx(5.0)


def test_integration_window():
    v, i = pair(offset_v=5.0, offset_i=0.5)
    result = analyze_power(v, i, start_us=0.0, end_us=400.0)
    inside = (v["time_s"] >= 0) & (v["time_s"] <= 400e-6)
    assert len(result.time_s) == inside.sum()
    expected = np.trapezoid((v["value"] * i["value"])[inside], v["time_s"][inside])
    assert result.metrics["energia_j"] == pytest.approx(expected)
    assert not result.partial_overlap
    assert analyze_power(v, i, start_us=600.0, end_us=700.0).metrics == {}


@pytest.mark.parametrize("delay_ns", [10, 130, 470])
def test_delay_and_phase_use_the_full_resolution(delay_ns):
    v, i = pair(delay=delay_ns * 1e-9)  # 60 000 pontos; antes a métrica usava 1 a cada 5
    m = analyze_power(v, i).metrics
    assert m["delay_v_i_xcorr_us"] == pytest.approx(delay_ns * 1e-3, abs=0.001)
    assert m["impedancia_fft_phase_deg"] == pytest.approx(360 * F * delay_ns * 1e-9, abs=0.02)


def test_high_frequency_is_not_folded_into_the_dominant_frequency():
    v, i = pair()
    t = v["time_s"]
    v["value"] = v["value"] + 200 * np.sin(2 * np.pi * (1 / 5e-8 + 80e3) * t)  # vira 80 kHz se saltar 5 pontos
    assert analyze_power(v, i).metrics["freq_impedancia_fft_hz"] == pytest.approx(20.08e6, rel=1e-3)


@pytest.mark.parametrize("n", [30_001, 99_999, 1_000_000])
def test_plot_reduction_keeps_narrow_peaks(n):
    t = np.arange(n) * 1e-9
    y = np.zeros(n)
    y[n // 3], y[-1] = 5.0, -7.0
    t_plot, y_plot = decimate_for_plot(t, y, max_points=30_000)
    assert (y_plot.max(), y_plot.min()) == (5.0, -7.0)
    assert t_plot[np.argmax(y_plot)] == t[n // 3]
    assert len(t_plot) <= 30_002
    assert np.all(np.diff(t_plot) > 0)


def test_short_signals_are_drawn_as_they_are():
    t = np.arange(100.0)
    assert decimate_for_plot(t, t, max_points=100)[0] is t
