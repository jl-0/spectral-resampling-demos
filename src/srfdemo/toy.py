"""A synthetic, finely sampled 'scene spectrum' for lineshape experiments.

This is a *teaching* spectrum, not physics: a smooth continuum, a few mineral
absorption features at their real positions, and a cluster of very narrow
atmospheric-style lines. It exists so the notebooks run with no download.
Swap in a real high-resolution radiance (e.g. a MODTRAN/libRadtran run or the
TSIS-1 HSRS solar spectrum) to make the numbers quantitative.
"""

from __future__ import annotations

import numpy as np


def _dip(wl, center, width, depth):
    return depth * np.exp(-0.5 * ((wl - center) / width) ** 2)


def _lorentz(wl, center, hwhm, depth):
    return depth * hwhm**2 / ((wl - center) ** 2 + hwhm**2)


# (center nm, sigma nm, depth) -- positions from standard VSWIR mineral
# spectroscopy; depths are illustrative.
MINERAL_FEATURES = {
    "kaolinite 2165": (2165.0, 9.0, 0.10),
    "kaolinite 2205": (2206.0, 10.0, 0.16),
    "alunite 2165": (2168.0, 12.0, 0.05),
    "calcite 2340": (2340.0, 18.0, 0.12),
    "Nd 740": (742.0, 4.0, 0.06),   # REE lines are narrow -- critical minerals!
    "Nd 800": (800.0, 5.0, 0.08),
    "Nd 870": (868.0, 4.0, 0.04),
}


def scene(wl=None, step=0.05, atmosphere=True):
    """Return ``(wl, spectrum)`` on a fine grid (default 0.05 nm, 380-2500 nm).

    ``atmosphere=True`` adds narrow lines in an O2-A-like band near 760 nm and
    a water-like band near 940 nm: features *narrower than one EMIT channel*,
    which is exactly where SRF shape and centre errors bite hardest.
    """
    if wl is None:
        wl = np.arange(380.0, 2500.0 + step, step)
    wl = np.asarray(wl, float)
    s = 0.28 + 0.15 * np.tanh((wl - 700.0) / 250.0) - 0.04 * ((wl - 1600.0) / 1200.0) ** 2
    for c, w, d in MINERAL_FEATURES.values():
        s = s - _dip(wl, c, w, d)
    if atmosphere:
        t = np.ones_like(wl)
        rng = np.random.default_rng(7)
        for c in np.arange(759.5, 770.0, 0.8):           # O2-A-like line forest
            t -= _lorentz(wl, c + rng.normal(0, 0.05), 0.08, 0.6)
        for c in np.arange(925.0, 960.0, 1.6):           # water-like band
            t -= _lorentz(wl, c + rng.normal(0, 0.2), 0.4, 0.35 * rng.uniform(0.5, 1.0))
        s = s * np.clip(t, 0.02, 1.0)
    return wl, s


# Sentinel-2A MSI band centres and widths (nm), Gaussian approximations of
# the published SRFs (ESA S2-SRF document). Good enough for a demo; real work
# should use the tabulated SRFs.
SENTINEL2A = {
    "B1": (442.7, 21), "B2": (492.4, 66), "B3": (559.8, 36), "B4": (664.6, 31),
    "B5": (704.1, 15), "B6": (740.5, 15), "B7": (782.8, 20), "B8": (832.8, 106),
    "B8A": (864.7, 21), "B9": (945.1, 20), "B11": (1613.7, 91), "B12": (2202.4, 175),
}
