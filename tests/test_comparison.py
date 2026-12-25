"""Comparação entre dois registros longos, com atraso e pico conhecidos."""

import numpy as np
import pytest

from ensaisf.analysis import waveform_similarity_metrics

N, DT = 200_000, 1e-9


def ringing(t, delay=0.0):
    x = t - delay
    return np.where(x >= 0, 300 * np.exp(-np.maximum(x, 0) / 20e-6) * np.sin(2 * np.pi * 300e3 * x), 0.0)


def compare(t, before, after):
    return waveform_similarity_metrics("a", t, before, "b", t, after)


@pytest.mark.parametrize("delay_ns", [1, 137, 470])
def test_delay_has_the_resolution_of_the_record(delay_ns):
    t = np.arange(N) * DT - 30e-6  # antes a comparação ficava em 50 000 pontos, um a cada 4 ns
    m = compare(t, ringing(t), ringing(t, delay_ns * 1e-9))
    assert m["delay_xcorr_us"] == pytest.approx(delay_ns * 1e-3, abs=0.0002)


def test_narrow_difference_is_not_skipped():
    t = np.arange(N) * DT - 30e-6
    after = ringing(t)
    after[100_001] += 80.0
    m = compare(t, ringing(t), after)
    assert m["max_abs_diff_v"] == pytest.approx(80.0, rel=0.01)
