"""Spectral response functions (lineshapes) and resampling matrices.

Everything here is plain NumPy on purpose, so the same code can later run in
a notebook, in Colab, in the browser (Pyodide) or inside a QGIS plugin.

Conventions
-----------
* Wavelengths and FWHM are in nanometres.
* A *lineshape* is the shape of one channel's spectral response function
  (SRF). Every lineshape here is parameterised by its FWHM, so swapping the
  shape at fixed FWHM isolates the effect of shape alone.
* A resampling matrix ``W`` has shape ``(n_out, n_in)``; each row is one
  output channel's SRF sampled on the input grid and normalised to sum to 1.
  ``out = W @ spectrum``.
"""

from __future__ import annotations

import numpy as np

FWHM_TO_SIGMA = 1.0 / (2.0 * np.sqrt(2.0 * np.log(2.0)))  # 1 / 2.3548


# --------------------------------------------------------------------------
# Lineshapes (unnormalised; resampling normalises each row anyway)
# --------------------------------------------------------------------------

def gaussian(wl, center, fwhm):
    """Gaussian SRF, the usual assumption in processing (EMIT/ISOFIT, EnMAP-Box)."""
    sigma = fwhm * FWHM_TO_SIGMA
    return np.exp(-0.5 * ((wl - center) / sigma) ** 2)


def super_gaussian(wl, center, fwhm, order=4.0):
    """Flat-topped SRF: exp(-|x/w|^order). order=2 is Gaussian; larger is boxier.

    The width parameter is chosen so the full width at half maximum equals ``fwhm``.
    """
    half = fwhm / 2.0
    w = half / np.log(2.0) ** (1.0 / order)
    return np.exp(-np.abs((wl - center) / w) ** order)


def skewed_gaussian(wl, center, fwhm, asymmetry=0.3):
    """Split-normal SRF: different widths left and right of the peak.

    ``asymmetry`` in (-1, 1); 0 is Gaussian. The total FWHM stays ``fwhm`` and
    the *peak* stays at ``center`` (so the centroid moves, as real asymmetric
    SRFs do).
    """
    sigma = fwhm * FWHM_TO_SIGMA
    s_left = sigma * (1.0 - asymmetry)
    s_right = sigma * (1.0 + asymmetry)
    x = wl - center
    return np.where(x < 0, np.exp(-0.5 * (x / s_left) ** 2), np.exp(-0.5 * (x / s_right) ** 2))


LINESHAPES = {
    "gaussian": gaussian,
    "super_gaussian": super_gaussian,
    "skewed_gaussian": skewed_gaussian,
}


def srf_centroid(wl, response):
    """Response-weighted mean wavelength of a sampled SRF."""
    return float(np.sum(wl * response) / np.sum(response))


# --------------------------------------------------------------------------
# Resampling matrices
# --------------------------------------------------------------------------

def response_matrix(wl_in, centers, fwhms, shape="gaussian", **shape_kw):
    """Matrix that convolves a finely sampled spectrum to channels.

    Use this when the input is much finer than the output channels (e.g. a
    0.1 nm model or library spectrum to EMIT's ~8.5 nm channels).
    """
    fn = LINESHAPES[shape] if isinstance(shape, str) else shape
    wl_in = np.asarray(wl_in, dtype=float)
    centers = np.asarray(centers, dtype=float)
    fwhms = np.broadcast_to(np.asarray(fwhms, dtype=float), centers.shape)
    W = fn(wl_in[None, :], centers[:, None], fwhms[:, None], **shape_kw)
    # Account for uneven input spacing (trapezoid-like weights).
    W = W * np.gradient(wl_in)[None, :]
    W /= W.sum(axis=1, keepdims=True)
    return W


def _spline_to_grid(src_centers, grid_step=None):
    """Linear operator: source channel values -> cubic-spline curve on a fine grid."""
    from scipy.interpolate import CubicSpline

    src_centers = np.asarray(src_centers, float)
    if grid_step is None:
        grid_step = np.diff(src_centers).min() / 10
    grid = np.arange(src_centers[0], src_centers[-1] + grid_step / 2, grid_step)
    to_grid = CubicSpline(src_centers, np.eye(src_centers.size), axis=0)(grid)   # (grid, src)
    return grid, to_grid, grid_step


def tabulated_response(wl, srfs):
    """Rows of tabulated SRFs ``[(srf_wl, srf_response), ...]`` on the grid ``wl``, each summing to 1."""
    wl = np.asarray(wl, float)
    R = np.array([np.interp(wl, w, r, left=0.0, right=0.0) for w, r in srfs])
    with np.errstate(invalid="ignore", divide="ignore"):
        return R / R.sum(axis=1, keepdims=True)


def tabulated_matrix(src_centers, srfs, grid_step=None):
    """Matrix from sensor channels to targets with tabulated SRFs (e.g. ESA's Sentinel-2 curves).

    The source samples are spline-interpolated onto a fine grid and the target SRF is applied
    there. The source's own blur is *not* removed (a tabulated target has no closed-form
    "extra blur"); that is a small error only while the target is much wider than the source.
    """
    grid, to_grid, _ = _spline_to_grid(src_centers, grid_step)
    return tabulated_response(grid, srfs) @ to_grid


def hyperspectral_matrix(src_centers, src_fwhms, tgt_centers, tgt_fwhms, grid_step=None):
    """Matrix from one sensor's channels to another's (both Gaussian).

    The source channels already blurred the spectrum by their own SRFs, so we
    must not apply the full target width again. Gaussians compose by adding
    variances, so the extra blur needed is ``sqrt(tgt^2 - src^2)``. Where the
    target is *narrower* than the source the information is gone; we fall back
    to a small kernel and flag it.

    That extra-blur kernel is often narrower than the source channel spacing
    (EMIT -> a 10 nm sensor needs ~5 nm of blur on a 7.4 nm grid), so sampling it
    only at the source centres badly undersamples it. Instead the source samples
    are treated as a continuous curve (cubic spline onto a grid ``grid_step`` fine,
    default 1/10 of the closest channel spacing) and the kernel is applied there.
    Both steps are folded into one matrix, so ``apply`` and per-column use work
    unchanged. Spline weights can be slightly negative next to strong curvature.

    Returns ``(W, sharpened)`` where ``sharpened`` marks target channels that
    asked for more resolution than the source has.
    """
    src_centers = np.asarray(src_centers, float)
    src_fwhms = np.broadcast_to(np.asarray(src_fwhms, float), src_centers.shape)
    tgt_centers = np.asarray(tgt_centers, float)
    tgt_fwhms = np.broadcast_to(np.asarray(tgt_fwhms, float), tgt_centers.shape)

    grid, to_grid, grid_step = _spline_to_grid(src_centers, grid_step)

    src_fwhm_at_tgt = np.interp(tgt_centers, src_centers, src_fwhms)
    extra2 = tgt_fwhms**2 - src_fwhm_at_tgt**2
    sharpened = extra2 <= 0
    kernel = np.sqrt(np.clip(extra2, (2 * grid_step) ** 2, None))
    K = gaussian(grid[None, :], tgt_centers[:, None], kernel[:, None])
    with np.errstate(invalid="ignore", divide="ignore"):
        K /= K.sum(axis=1, keepdims=True)
    W = K @ to_grid
    return W, sharpened


def apply(W, cube, valid=None):
    """Apply ``W`` along the last axis of ``cube`` (any leading shape).

    NaNs or ``valid == False`` channels are excluded and each output channel is
    renormalised over the channels that remain. Also returns the fraction of
    each output SRF that was covered by valid input (1 = fully covered), which
    is the honest QA layer near the 1.4 and 1.9 um water bands.
    """
    cube = np.asarray(cube, dtype=float)
    ok = np.isfinite(cube)
    if valid is not None:
        ok &= np.asarray(valid, bool)
    filled = np.where(ok, cube, 0.0)
    num = filled @ W.T
    coverage = ok.astype(float) @ W.T
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / coverage
    out[coverage < 1e-6] = np.nan
    return out, coverage


# --------------------------------------------------------------------------
# Per-column (smile-aware) resampling
# --------------------------------------------------------------------------

def per_column_matrices(src_centers_by_col, src_fwhms, tgt_centers, tgt_fwhms):
    """One ``hyperspectral_matrix`` per detector column.

    ``src_centers_by_col`` has shape ``(n_columns, n_src)``: the real centre
    wavelengths of every channel in every column (i.e. including smile).
    Returns an array of shape ``(n_columns, n_tgt, n_src)``.
    """
    return np.stack([
        hyperspectral_matrix(c, src_fwhms, tgt_centers, tgt_fwhms)[0]
        for c in np.asarray(src_centers_by_col, float)
    ])


def apply_per_column(Wc, cube, columns, valid=None):
    """Apply per-column matrices to a cube of shape (..., n_src).

    ``columns`` gives the 0-based detector column of each spatial pixel (same
    leading shape as ``cube``); -1 means no data. For an orthorectified cube
    this comes from the GLT (``srfdemo.data.column_map``), which is the only
    place the original column survives.
    """
    cube = np.asarray(cube, float)
    columns = np.asarray(columns)
    out = np.full(columns.shape + (Wc.shape[1],), np.nan)
    for c in np.unique(columns[columns >= 0]):
        sel = columns == c
        out[sel], _ = apply(Wc[c], cube[sel], valid)
    return out


# --------------------------------------------------------------------------
# Synthetic smile
# --------------------------------------------------------------------------

def synthetic_smile(centers, n_columns, peak_nm=0.5, power=2.0):
    """Centre wavelengths per column for a symmetric 'smile' curve.

    The shift is 0 at the array centre and ``peak_nm`` at both edges, the
    classic shape for pushbroom spectrometers. Returns ``(n_columns, n_bands)``.
    """
    x = np.linspace(-1.0, 1.0, n_columns)
    shift = peak_nm * np.abs(x) ** power
    return np.asarray(centers, float)[None, :] + shift[:, None]
