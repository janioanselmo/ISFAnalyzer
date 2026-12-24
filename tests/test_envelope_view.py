import numpy as np
import pandas as pd
import pytest

from ensaisf.presentation.envelope_view import build_multi_clickable_waveform_image
from ensaisf.presentation.plots import plot_envelope_comparison


@pytest.mark.parametrize("log_y, axis", [(False, "linear"), (True, "log")])
def test_log_option_changes_the_axis(log_y, axis):
    table = pd.DataFrame([{"arquivo": "a", "tau_us": 50.0, "a0": 100.0, "t0_us": 0.0, "ultimo_pico_us": 80.0}])
    assert plot_envelope_comparison(table, log_y=log_y).layout.yaxis.type == axis


def test_small_current_fills_the_click_image():
    t = np.linspace(0, 100e-6, 2001)
    item = {"name": "a", "time_s": t, "value": 0.3 * np.cos(2 * np.pi * 30e3 * t)}
    peaks = pd.DataFrame({"peak_id": [0, 1], "tempo_us": [0.0, 50.0], "amplitude": [0.3, -0.3]})
    _image, pixels = build_multi_clickable_waveform_image(
        [item], {"a": peaks}, {"a": []}, 0.0, 100.0, "none", 5000
    )
    assert pixels[("a", 1)][1] - pixels[("a", 0)][1] > 300  # out of 456 px of plot height
