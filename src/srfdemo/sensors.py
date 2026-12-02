"""Published sensor SRFs, from existing libraries rather than re-typed tables."""

from __future__ import annotations

import numpy as np

SENTINEL2_BANDS = ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B09", "B10", "B11", "B12"]


def sentinel2(platform: str = "Sentinel-2A", detector: str = "det-1") -> dict:
    """ESA's tabulated Sentinel-2 MSI spectral responses, via pytroll's ``pyspectral``.

    Returns ``{band: {"wl": nm, "response": 0..1, "center": nm, "fwhm": nm}}``. ``center`` is
    pyspectral's central wavelength; ``fwhm`` is measured from the curve at half its peak.
    The first call downloads pyspectral's response files (~14 MB, a few tens of seconds).
    https://github.com/pytroll/pyspectral
    """
    import logging

    from pyspectral.rsr_reader import RelativeSpectralResponse
    from pyspectral.utils import download_rsr

    log = logging.getLogger("pyspectral")
    level = log.level
    log.setLevel(logging.ERROR)      # silence "No sensor name specified in HDF5 file"
    try:
        try:
            rsr = RelativeSpectralResponse(platform, "msi").rsr
        except (OSError, IOError):
            download_rsr()
            rsr = RelativeSpectralResponse(platform, "msi").rsr
    finally:
        log.setLevel(level)
    out = {}
    for band in SENTINEL2_BANDS:
        d = rsr[band][detector]
        wl = np.asarray(d["wavelength"], float) * 1000.0
        resp = np.asarray(d["response"], float)
        above = wl[resp >= 0.5 * resp.max()]
        out[band] = {"wl": wl, "response": resp, "center": float(d["central_wavelength"]) * 1000.0,
                     "fwhm": float(above.max() - above.min())}
    return out
