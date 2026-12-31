"""Contexto de pasta: pareamento V-I, tendência e exportação (sinais sintéticos)."""

from __future__ import annotations

import numpy as np
import pytest

from ensaisf.analysis import align_current_to_voltage, cross_correlation_delay
from ensaisf.application.metrics_tables import build_waveform_metrics_table
from ensaisf.channels import classify_signal_name, matching_current_for_voltage
from ensaisf.domain.channel_metrics import sequence_trend_table
from ensaisf.infrastructure.upload_loader import _source_group_from_name, standardize_waveforms_by_group
from ensaisf.presentation.plots import plot_sequence_trend


def make_item(name: str, amplitude: float = 1.0) -> dict:
    t = np.linspace(-10e-6, 90e-6, 1001)
    value = np.where(t >= 0, amplitude * np.cos(2 * np.pi * 50e3 * t), 0.0)
    item = {
        "name": name,
        "source_group": _source_group_from_name(name),
        "data_hash": f"{name}:{amplitude}",
        "time_s": t,
        "value": value,
        "metadata": {},
        "header": "",
    }
    item.update(classify_signal_name(name).as_dict())
    return item


def metrics(items: list[dict]):
    return build_waveform_metrics_table(
        items, gap_mm=15.0, resistance_ohm=50.0, threshold_fraction=0.1, baseline_mode="t<0"
    )[1]


def test_pair_uses_the_same_folder():
    items = [make_item(f"{g}/T0000CH{c}.isf") for g in ("1 Pulse", "8 Pulse") for c in (1, 2)]
    assert matching_current_for_voltage(items[0], items)["name"] == "1 Pulse/T0000CH2.isf"
    assert matching_current_for_voltage(items[2], items)["name"] == "8 Pulse/T0000CH2.isf"


def test_pair_across_folders_only_when_unambiguous():
    voltage = make_item("tensao/T0003CH1.isf")
    current = make_item("corrente/T0003CH2.isf")
    other = make_item("outra/T0003CH2.isf")
    assert matching_current_for_voltage(voltage, [voltage, current]) is current
    assert matching_current_for_voltage(voltage, [voltage, current, other]) is None


def test_trend_does_not_mix_folders():
    decay = {"A": [100, 90, 81], "B": [50, 45, 40.5]}
    items = [
        make_item(f"{folder}/T{k:04d}CH1.isf", amp)
        for folder, amps in decay.items()
        for k, amp in enumerate(amps)
    ]
    df = metrics(items)
    trend = sequence_trend_table(df, items)
    assert list(trend["pasta"]) == ["A", "B"]
    assert trend["media_delta_pico_abs_por_pulso_%"].to_numpy() == pytest.approx([-10, -10], abs=0.1)
    assert len(plot_sequence_trend(df, items, "Tensão").data) == 2


def test_trend_keeps_one_folder_per_pulse_sequence():
    items = [make_item(f"ALL{k:04d}/T{k:04d}CH1.isf", 100 * 0.9**k) for k in range(3)]
    trend = sequence_trend_table(metrics(items), items)
    assert len(trend) == 1
    assert trend.iloc[0]["n_pulsos"] == 3


def test_trend_does_not_join_experiments_cut_to_one_pulse():
    items = [make_item(f"{folder}/T{k:04d}CH1.isf", 100 + 8 * k) for folder in "AB" for k in range(8)]
    items.append(make_item("C/T0000CH1.isf", 20))
    kept, _summary, count = standardize_waveforms_by_group(items)
    assert (len(kept), count) == (3, 1)
    df = metrics(kept)
    assert sequence_trend_table(df, kept).empty
    assert len(plot_sequence_trend(df, kept, "Tensão").data) == 3


def test_resistive_energy_and_field_only_for_voltage():
    items = [make_item("T0000CH1.isf"), make_item("T0000CH2.isf"), make_item("semcanal.isf")]
    df = metrics(items).set_index("arquivo")
    for column in ("energia_resistiva_j", "campo_v_m", "campo_kv_cm"):
        assert np.isfinite(df.loc["T0000CH1.isf", column])
        assert np.isnan(df.loc["T0000CH2.isf", column])
        assert np.isfinite(df.loc["semcanal.isf", column])


def test_current_is_not_invented_outside_its_record():
    t_v = np.linspace(0, 10, 11)
    t_i = np.linspace(2, 6, 9)
    t, v, i = align_current_to_voltage(t_v, np.ones(11), t_i, np.full(9, 3.0))
    assert (t[0], t[-1]) == (2, 6)
    assert len(t) == len(v) == len(i) == 5


def test_alignment_unchanged_for_same_time_base():
    t = np.linspace(-1, 1, 101)
    out = align_current_to_voltage(t, t * 2, t, t * 3, 0.5)
    assert np.array_equal(out[0], t)
    assert np.array_equal(out[1], t * 2)
    assert np.array_equal(out[2], np.interp(t, t, t * 3) * 0.5)


def test_alignment_keeps_edge_samples_with_rounding():
    t_v = np.arange(1000) * 1e-9
    t_i = t_v + 1e-24
    assert len(align_current_to_voltage(t_v, t_v, t_i, t_v)[0]) == 1000


@pytest.mark.parametrize("n", [4, 5, 257, 3000])
def test_fast_correlation_matches_direct(n):
    rng = np.random.default_rng(n)
    t = np.arange(n) * 1e-7
    a = np.sin(2 * np.pi * 50e3 * t) + 0.1 * rng.normal(size=n)
    b = np.roll(a, n // 7) + 0.1 * rng.normal(size=n)
    a0, b0 = a - a.mean(), b - b.mean()
    corr = np.correlate(b0, a0, mode="full") / (np.linalg.norm(a0) * np.linalg.norm(b0))
    idx = int(np.argmax(corr))
    delay, peak = cross_correlation_delay(t, a, b)
    assert delay == float((idx - n + 1) * np.median(np.diff(t)))
    assert peak == pytest.approx(corr[idx], abs=1e-12)
