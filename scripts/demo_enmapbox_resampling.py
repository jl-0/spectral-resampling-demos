"""Run EnMAP-Box's 'Spectral resampling (to EnMAP)' on EMIT data with and without the fork's options.

Compares each EnMAP-Box result against an independent reference (``srfdemo.srf``:
exact wavelengths + Gaussian quadrature rule), so you can see what each option fixes.

    python scripts/demo_enmapbox_resampling.py [input.tif]

Runs headless (QT_QPA_PLATFORM=offscreen). Needs the EnMAP-Box plugin installed in the
QGIS profile (see .devcontainer/setup-enmapbox.sh). Default input is the small Cuprite
crop in examples/, so no Earthdata login is needed.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import warnings  # noqa: E402

# EnMAP-Box warns once per target band that falls entirely in EMIT's masked water bands; that's
# expected here, and those bands are excluded from the comparison anyway.
warnings.filterwarnings("ignore")

import numpy as np
import rasterio

from qgis.core import QgsApplication

REPO = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO / "examples" / "cuprite_small_emit_l2a_v002.tif"


def start_qgis():
    from qgis.core import Qgis
    app = QgsApplication([], False)
    app.initQgis()
    # the real QGIS app's default profile (a standalone QgsApplication reports a different path)
    major = Qgis.versionInt() // 10000
    plugins = Path.home() / ".local/share/QGIS" / f"QGIS{major}" / "profiles/default/python/plugins"
    sys.path[:0] = [str(plugins), str(plugins / "enmapboxplugin")]
    sys.path.append(str(Path(QgsApplication.pkgDataPath()) / "python" / "plugins"))
    from processing.core.Processing import Processing
    Processing.initialize()
    import enmapbox
    enmapbox.initAll()
    return app


def find_alg(display_name):
    for a in QgsApplication.processingRegistry().algorithms():
        if a.provider() and a.provider().id() == "enmapbox" and a.displayName() == display_name:
            return a
    raise LookupError(display_name)


def read(path):
    with rasterio.open(path) as src:
        return np.moveaxis(src.read().astype(float), 0, -1), src.nodata


def main():
    from srfdemo import srf
    import processing

    src_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    app = start_qgis()  # keep a reference: the registry dies with the QgsApplication  # noqa: F841
    alg = find_alg("Spectral resampling (to EnMAP)")
    print(f"algorithm: {alg.id()}  |  input: {src_path.name}")
    params = {p.name() for p in alg.parameterDefinitions()}
    if not {"exactWavelength", "accountForSourceFwhm"} <= params:
        sys.exit("This EnMAP-Box has no exactWavelength/accountForSourceFwhm options (not the fork branch?).")

    # independent reference: exact source wavelengths + quadrature rule
    with rasterio.open(src_path) as src:
        wl = np.array([float(src.tags(b, ns="IMAGERY")["CENTRAL_WAVELENGTH_UM"]) * 1000 for b in range(1, src.count + 1)])
        fw = np.array([float(src.tags(b, ns="IMAGERY")["FWHM_UM"]) * 1000 for b in range(1, src.count + 1)])
    cube, _ = read(src_path)
    enmap_csv = Path(sys.modules["enmapboxprocessing"].__file__).parent / "algorithm" / "spectralresampling" / "enmap.csv"
    tgt = np.loadtxt(enmap_csv, delimiter=",", skiprows=1)
    tgt_c, tgt_f = tgt[:, 0], tgt[:, 1]
    W, sharpened = srf.hyperspectral_matrix(wl, fw, tgt_c, tgt_f)
    reference, _ = srf.apply(W, cube)

    variants = {
        "EnMAP-Box default (rounded, blurs twice)": dict(exactWavelength=False, accountForSourceFwhm=False),
        "+ exactWavelength": dict(exactWavelength=True, accountForSourceFwhm=False),
        "+ exactWavelength + accountForSourceFwhm": dict(exactWavelength=True, accountForSourceFwhm=True),
    }
    ok = ~sharpened  # bands EMIT can honestly produce (EnMAP FWHM wider than EMIT's)
    print(f"comparing {ok.sum()} of {ok.size} EnMAP bands (the rest are narrower than EMIT and cannot be sharpened)\n")
    print(f"{'variant':45s} {'median |diff| %':>16s} {'max |diff| %':>14s}")
    outdir = Path(tempfile.mkdtemp(prefix="enmapbox_demo_"))
    for i, (name, opts) in enumerate(variants.items()):
        out = outdir / f"to_enmap_{i}.tif"
        processing.run(alg.id(), {"raster": str(src_path), "outputResampledRaster": str(out), **opts})
        result, nodata = read(out)
        if nodata is not None:
            result[result == nodata] = np.nan
        rel = 100 * np.abs(result[..., ok] - reference[..., ok]) / np.abs(reference[..., ok])
        print(f"{name:45s} {np.nanmedian(rel):16.3f} {np.nanmax(rel):14.3f}")
    print(f"\noutputs: {outdir}")


if __name__ == "__main__":
    main()
