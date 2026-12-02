import numpy as np
import pytest

from srfdemo import srf


def _fwhm(wl, r):
    above = wl[r >= r.max() / 2]
    return above.max() - above.min()


@pytest.mark.parametrize("shape", ["gaussian", "super_gaussian", "skewed_gaussian"])
def test_lineshapes_share_fwhm(shape):
    wl = np.arange(2100, 2300, 0.001)
    r = srf.LINESHAPES[shape](wl, 2200.0, 8.5)
    assert _fwhm(wl, r) == pytest.approx(8.5, abs=0.01)
    assert wl[np.argmax(r)] == pytest.approx(2200.0, abs=0.01)


def test_rows_sum_to_one_and_flat_spectrum_is_preserved():
    wl = np.arange(400, 2500, 0.1)
    W = srf.response_matrix(wl, np.arange(450, 2450, 7.4), 8.5)
    assert np.allclose(W.sum(axis=1), 1)
    assert np.allclose(W @ np.full(wl.size, 0.3), 0.3)


def test_linear_spectrum_is_preserved_by_symmetric_srf():
    # A symmetric SRF reproduces a straight line exactly at the centre.
    wl = np.arange(400, 2500, 0.1)
    centers = np.arange(500, 2400, 7.4)
    out = srf.response_matrix(wl, centers, 8.5) @ (0.001 * wl)
    assert np.allclose(out, 0.001 * centers, atol=1e-6)


def test_hyperspectral_matrix_matches_direct_convolution():
    # Fine spectrum -> sensor A (8.5 nm) -> sensor B (20 nm) should match
    # fine spectrum -> sensor B directly, because Gaussian widths add in quadrature.
    wl = np.arange(400, 2500, 0.05)
    spec = 0.3 + 0.1 * np.sin(wl / 40.0)
    a_c = np.arange(420, 2480, 7.4)
    a_f = np.full(a_c.shape, 8.5)
    b_c = np.arange(600, 2300, 25.0)
    via_a = srf.hyperspectral_matrix(a_c, a_f, b_c, 20.0)[0] @ (srf.response_matrix(wl, a_c, a_f) @ spec)
    direct = srf.response_matrix(wl, b_c, 20.0) @ spec
    assert np.max(np.abs(via_a - direct)) < 2e-3


def test_sharpening_is_flagged():
    _, sharpened = srf.hyperspectral_matrix([500, 510, 520], [10, 10, 10], [510], [5])
    assert sharpened.all()


def test_apply_renormalises_over_nans_and_reports_coverage():
    W = srf.response_matrix(np.arange(10.0), [4.5], 6.0)
    x = np.full(10, 2.0)
    x[[0, 9]] = np.nan
    out, cov = srf.apply(W, x)
    assert out[0] == pytest.approx(2.0)
    assert 0 < cov[0] < 1


def test_per_column_with_identical_columns_equals_uniform():
    rng = np.random.default_rng(0)
    c = np.arange(400, 2500, 7.4)
    f = np.full(c.shape, 8.5)
    cube = rng.uniform(0.1, 0.5, (6, 5, c.size))
    cols = np.tile(np.arange(5), (6, 1))
    Wc = srf.per_column_matrices(np.tile(c, (5, 1)), f, c[::3], 20.0)
    uni, _ = srf.apply(Wc[0], cube)
    assert np.allclose(srf.apply_per_column(Wc, cube, cols), uni)


def test_per_column_corrects_a_synthetic_smile():
    # Observe a fine spectrum through a smiled sensor, then resample each
    # column to the nominal (unsmiled) grid with the per-column matrices: the
    # result should be much closer to the nominal observation than ignoring smile.
    wl = np.arange(2000, 2450, 0.02)
    spec = 0.4 - 0.15 * np.exp(-0.5 * ((wl - 2206) / 10) ** 2)
    c = np.arange(2050, 2400, 7.4)
    f = np.full(c.shape, 8.5)
    smiled = srf.synthetic_smile(c, n_columns=3, peak_nm=2.0)        # edges +2 nm
    edge_obs = srf.response_matrix(wl, smiled[0], f) @ spec
    nominal = srf.response_matrix(wl, c, 14.0) @ spec
    Wc = srf.per_column_matrices(smiled, f, c, 14.0)
    corrected = Wc[0] @ edge_obs
    ignored = srf.hyperspectral_matrix(c, f, c, 14.0)[0] @ edge_obs
    inner = slice(3, -3)
    assert np.abs(corrected - nominal)[inner].max() < 0.25 * np.abs(ignored - nominal)[inner].max()


def test_hyperspectral_matrix_narrow_kernel_is_resolved():
    # EMIT-like 8.5 nm channels every 7.4 nm -> a 10 nm target: the extra-blur kernel
    # (~5.3 nm) is narrower than the channel spacing and must not be undersampled.
    wl = np.arange(380, 2520, 0.05)
    spec = 0.3 + 0.1 * np.sin(wl / 40.0) + 0.05 * np.exp(-0.5 * ((wl - 1500) / 12) ** 2)
    c = np.arange(400, 2490, 7.4)
    obs = srf.response_matrix(wl, c, 8.5) @ spec
    tc = np.arange(905, 2440, 10.0)
    truth = srf.response_matrix(wl, tc, 10.0) @ spec
    got = srf.hyperspectral_matrix(c, 8.5, tc, 10.0)[0] @ obs
    assert np.max(np.abs(got / truth - 1)) < 2e-3
