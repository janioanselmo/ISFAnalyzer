import pandas as pd
import pytest

from ensaisf.presentation.plots import plot_envelope_comparison


@pytest.mark.parametrize("log_y, axis", [(False, "linear"), (True, "log")])
def test_log_option_changes_the_axis(log_y, axis):
    table = pd.DataFrame([{"arquivo": "a", "tau_us": 50.0, "a0": 100.0, "t0_us": 0.0, "ultimo_pico_us": 80.0}])
    assert plot_envelope_comparison(table, log_y=log_y).layout.yaxis.type == axis
