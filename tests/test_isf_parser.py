"""Leitura do bloco binário ISF, com arquivos sintéticos."""

import numpy as np
import pytest

from ensaisf.isf_parser import read_isf_bytes


def _isf(raw: np.ndarray) -> bytes:
    size = raw.dtype.itemsize
    payload = raw.tobytes()
    length = str(len(payload))
    header = (
        f":WFMPRE:BYT_NR {size};BIT_NR {size * 8};ENCDG BIN;BN_FMT RI;BYT_OR MSB;"
        "XINCR 1.0E-6;PT_OFF 0;XZERO 0.0;YMULT 1.0;YOFF 0.0;YZERO 0.0;"
        f":CURVE #{len(length)}{length}"
    )
    return header.encode("ascii") + payload


# Os bytes 0x30 a 0x39 são os dígitos ASCII, que o leitor antigo juntava ao tamanho do bloco
@pytest.mark.parametrize("n_digit_bytes", [0, 1, 2, 3, 8])
def test_8_bit_data_starting_with_ascii_digits(n_digit_bytes):
    raw = np.array([0x31] * n_digit_bytes + [-5, 7, 100, -100], dtype="i1")
    wave = read_isf_bytes(_isf(raw))
    np.testing.assert_array_equal(wave.value, raw.astype(float))
    assert wave.header.endswith(str(raw.size))


@pytest.mark.parametrize("first", [0x3102, 0x3132, 0x0131, -2])
def test_16_bit_data_starting_with_ascii_digits(first):
    raw = np.array([first, 0x3334, -300, 12, 5], dtype=">i2")
    wave = read_isf_bytes(_isf(raw))
    np.testing.assert_array_equal(wave.value, raw.astype(float))
    np.testing.assert_allclose(wave.time_s, np.arange(raw.size) * 1e-6)


def test_complete_file_is_not_flagged():
    wave = read_isf_bytes(_isf(np.arange(10, dtype=">i2")))
    assert (wave.metadata["points"], wave.metadata["points_declared"]) == (10, 10)
    assert wave.metadata["truncated"] is False


@pytest.mark.parametrize("missing_bytes, points", [(4, 8), (5, 7)])  # 5: cortado no meio da amostra
def test_truncated_file_is_flagged(missing_bytes, points):
    raw = np.arange(10, dtype=">i2")
    wave = read_isf_bytes(_isf(raw)[:-missing_bytes])
    np.testing.assert_array_equal(wave.value, raw[:points].astype(float))
    assert wave.metadata["truncated"] is True
    assert wave.metadata["points_declared"] == 10


@pytest.mark.parametrize("values, dtype, clipped", [
    ([0, 126, -126], "i1", 0), ([127, -127, 5], "i1", 2),
    ([126 * 256, -126 * 256], ">i2", 0), ([127 * 256, -127 * 256, 5], ">i2", 2),
])
def test_samples_at_the_scale_limit_are_counted(values, dtype, clipped):
    assert read_isf_bytes(_isf(np.array(values, dtype=dtype))).metadata["clipped_points"] == clipped


def test_trailing_bytes_are_not_samples():
    wave = read_isf_bytes(_isf(np.arange(10, dtype=">i2")) + b"\n")
    assert wave.metadata["points"] == 10
    assert wave.metadata["truncated"] is False


def test_file_without_samples_is_refused():
    with pytest.raises(ValueError, match="nenhuma amostra"):
        read_isf_bytes(_isf(np.arange(3, dtype="i1"))[:-3])


@pytest.mark.parametrize("field", ["PT_FMT ENV", "PT_F ENV"])
def test_envelope_format_is_refused(field):
    data = _isf(np.arange(10, dtype="i1")).replace(b"PT_OFF", field.encode() + b";PT_OFF")
    with pytest.raises(ValueError, match="PT_FMT ENV"):
        read_isf_bytes(data)
    assert read_isf_bytes(data.replace(b" ENV;", b" Y;")).metadata["points"] == 10
