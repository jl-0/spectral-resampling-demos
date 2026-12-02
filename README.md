# Why spectral calibration matters: smile, lineshape and cross-sensor resampling

An imaging spectrometer never measures "the spectrum". Each channel records light weighted by
its own **spectral response function** (SRF): centred at a particular wavelength, with a
particular width and shape. Those properties vary from instrument to instrument, between the
detector arrays or spectrometer modules inside one instrument (EnMAP, for example, has separate
VNIR and SWIR detectors), and even from one detector column to the next (**spectral smile**).
Most processing chains assume every channel is a perfect Gaussian at its nominal wavelength.
That's often good enough, but not always, and the cases where it fails are exactly the ones
the field is moving toward.

**High-fidelity retrievals** fit narrow absorption features (rare-earth lines, mineral band
shapes, trace gases, atmospheric lines) closely enough that sub-nanometre wavelength errors
and lineshape mismatch leave percent-level residuals. **Multi-sensor fusion**, such as combining
EMIT, EnMAP, PRISMA, Tanager, AVIRIS-3, Sentinel-2 and future missions like
[EAGLE-VSWIR](https://science.nasa.gov/mission/eagle/) into one record, means converting
data from one set of SRFs to another without blurring twice or inventing resolution that was
never measured. In both cases the best answer depends on knowing, and using, each instrument's
real calibration.

This repo is a hands-on introduction to those ideas. The notebooks run in the browser with no
setup, use **EMIT L2A reflectance (collection V002, 2023)** as the example sensor, and build on
existing open tools (ISOFIT, Spectral Python, pyspectral, EnMAP-Box) wherever they already do
the job. They show what smile and lineshape are, how large the errors get, which kinds of
spectral features are most sensitive, and how to resample between sensors properly.

| Notebook | Run&nbsp;in&nbsp;Google&nbsp;Colab | What it shows |
|---|---|---|
| [`01_smile_and_lineshape.ipynb`](notebooks/01_smile_and_lineshape.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jl-0/spectral-resampling-demos/blob/main/notebooks/01_smile_and_lineshape.ipynb) | What smile and lineshape are; EMIT's real (tiny) smile; errors from SRF-shape, centre and FWHM mismatch; band-depth sensitivity (kaolinite vs Nd); cross-sensor resampling without double blur. No download, no login. |
| [`02_real_emit_l2a.ipynb`](notebooks/02_real_emit_l2a.ipynb) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jl-0/spectral-resampling-demos/blob/main/notebooks/02_real_emit_l2a.ipynb) | Find/download a 2023 V002 granule at Cuprite NV; what spectral info the product does and doesn't carry; GLT crosstrack-sample map; scene-wide error from a hypothetical smile; resample to Sentinel-2; write QGIS-ready spectral GeoTIFFs. Downloads one ~1.9 GB granule; needs a free Earthdata Login. |

Tip: Cmd-click (Mac) or Ctrl-click a badge to open Colab in a new tab.

On Colab, each notebook's first cell installs `srfdemo` from this repo; a local run skips that cell.
The notebooks are committed with outputs, so GitHub also shows every figure without running anything.

## Resampling demo with QGIS

A ready-made **QGIS 4.4 + EnMAP-Box** desktop that runs in your browser, defined by
[`.devcontainer/`](.devcontainer/START-HERE.md). It installs EnMAP-Box from the
[`jl-0/enmap-box`](https://github.com/jl-0/enmap-box/tree/resampling-exact-wavelength-source-fwhm)
fork branch, which adds two opt-in options to EnMAP-Box's spectral resampling, **exact source
wavelengths** and **source-FWHM (quadrature) correction**, plus a fix so EnMAP-Box can start
without a GUI. Try it in a Codespace now.

<p align="center">
  <a href="https://codespaces.new/jl-0/spectral-resampling-demos?quickstart=1"><img src="https://github.com/codespaces/badge.svg" alt="Open in GitHub Codespaces"></a>
</p>

**Status: the options don't improve the result yet.** `python scripts/demo_enmapbox_resampling.py`
runs EnMAP-Box's *Spectral resampling (to EnMAP)* on the Cuprite example and compares it with
`srfdemo`'s quadrature resampler (117 EnMAP bands that EMIT can honestly produce):

| EnMAP-Box variant | median / max difference |
|---|---|
| default (whole-nm wavelengths, blurs twice) | 0.024 % / 1.30 % |
| + exact wavelengths | 0.019 % / 1.43 % |
| + exact wavelengths + source FWHM | 0.038 % / 1.35 % |

The source-FWHM option applies the correct, narrower blur kernel, but samples it only at EMIT's
band centres. For EnMAP's ~10 nm SWIR bands that kernel (~5 nm) is narrower than EMIT's 7.4 nm
spacing, so it is badly undersampled. `srfdemo` had the same flaw until it started applying the
kernel on a spline through the samples (notebook 01 §7), which is the next fix for the fork.

Once it's running, open the forwarded port **6080** (password `vscode`) and run `qgis` in the
desktop's terminal. The first start builds the container and takes about 10 minutes. The same
devcontainer also runs on your own machine: VS Code *Reopen in Container*, or
`npx @devcontainers/cli up --workspace-folder .`, then <http://localhost:6080>.

Prefer your desktop QGIS 3.44? See [`docs/QGIS-setup.md`](docs/QGIS-setup.md) for installing
EnMAP-Box there, including the missing-dependency fix. It covers macOS and
[Windows](docs/QGIS-setup.md#6-windows), including running this container locally on Windows.

## Run locally

```bash
uv venv && uv pip install -e ".[notebook,test]"
uv pip install --no-deps isofit     # ISOFIT's resampler, without torch (see pyproject.toml)
.venv/bin/jupyter lab notebooks/
```

Notebook 02 needs a free [Earthdata Login](https://urs.earthdata.nasa.gov/) (`~/.netrc`,
`EARTHDATA_USERNAME`/`EARTHDATA_PASSWORD`, or an interactive prompt). Data go to `data/`
(git-ignored).

The notebooks are generated from `notebooks/build_notebooks.py`, so edit that file and then
run `python notebooks/build_notebooks.py --execute` to refresh them with outputs.
`pytest` covers the resampling core.

## Existing tools this builds on

The notebooks use these where they cover the job, and link back to them:

| Tool | Used for |
|---|---|
| [ISOFIT](https://github.com/isofit/isofit) (`isofit.core.common.resample_spectrum`) | Fine spectrum → sensor channels (Gaussian SRFs); the truth in comparisons |
| [Spectral Python](https://github.com/spectralpython/spectral) (`spectral.BandResampler`) | Sensor → sensor resampling, as a comparison |
| [pyspectral](https://github.com/pytroll/pyspectral) | ESA's tabulated Sentinel-2 MSI SRFs |
| [EnMAP-Box](https://github.com/EnMAP-Box/enmap-box) | Spectral resampling in QGIS (container) |
| [emit-sds-l1b](https://github.com/emit-sds/emit-sds-l1b) | EMIT per-column wavelength calibration (source of the bundled smile table) |

`srfdemo` covers only what we didn't find there: parametric non-Gaussian lineshapes,
sensor-to-sensor resampling with the quadrature rule (no double blur), per-detector-column
(smile) matrices and coverage QA.

## Layout

```
src/srfdemo/srf.py    lineshapes, resampling matrices (fine->sensor, sensor->sensor
                      quadrature rule, tabulated SRFs, per-column), NaN-aware apply with coverage QA
src/srfdemo/sensors.py  published sensor SRFs via pyspectral (ESA Sentinel-2 MSI)
src/srfdemo/data.py   CMR search, download, open L2A, GLT orthorectification, spectral GeoTIFF
src/srfdemo/toy.py    synthetic fine-resolution spectrum
src/srfdemo/resources/emit_smile_20220421.npz
                      EMIT per-column centre offsets (1280 cols x 328 channels), derived from
                      emit-sds-l1b data/emit/EMIT_WavelengthCenters_20220421 (TVAC2 fit)
```

The core is plain NumPy so it can later run in Colab, in the browser, or inside a QGIS
Processing plugin unchanged.

## Caveats

* The fine-resolution spectrum in notebook 01 is **synthetic** (`srfdemo.toy`). Swap in a
  real high-resolution radiance (MODTRAN/libRadtran, TSIS-1 HSRS) for quantitative numbers.
* The bundled EMIT smile table is the **2022 pre-flight** fit. On-orbit retrievals
  (Ahlebæk et al. 2026, EGUsphere preprint) report ~1 % of a channel width.
* EMIT L2A products have **1242 crosstrack samples**; the focal plane and calibration files
  have **1280 columns**. Mapping between them needs the L1B subframe offset, which isn't
  in the product.

## References

* Thompson, D. R., et al. (2024). On-orbit calibration and performance of the EMIT imaging
  spectrometer. *Remote Sensing of Environment* 303, 113986. doi:10.1016/j.rse.2023.113986
* Ahlebæk, M. J., Thompson, D. R., Eckert, R. F., Brodrick, P. G., Frandsen, M. T., Green, R. O.
  (2026). Beyond Spectral Smile: Comprehensive Imaging Spectrometer Wavelength Calibration
  from Atmospheric Features. *EGUsphere* preprint. doi:10.5194/egusphere-2026-4701
* EnMAP-Box documentation: <https://enmap-box.readthedocs.io/>
