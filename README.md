# spectral-resampling-demos

Demos of **spectral smile**, **lineshape (SRF) mismatch** and **spectral resampling** for
imaging spectroscopy, using **EMIT L2A reflectance, collection V002 (2023)** as a stand-in
for future sensors such as EAGLE-VSWIR, where multiple instruments must be combined for the
best possible product.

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

On the Cuprite example (EMIT → EnMAP, 117 comparable bands), the median / max difference from an
independent reference goes from 0.046 % / 2.66 % with the EnMAP-Box default to
0.002 % / 0.36 % with both options on. Reproduce it with
`python scripts/demo_enmapbox_resampling.py`.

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
.venv/bin/jupyter lab notebooks/
```

Notebook 02 needs a free [Earthdata Login](https://urs.earthdata.nasa.gov/) (`~/.netrc`,
`EARTHDATA_USERNAME`/`EARTHDATA_PASSWORD`, or an interactive prompt). Data go to `data/`
(git-ignored).

The notebooks are generated from `notebooks/build_notebooks.py`, so edit that file and then
run `python notebooks/build_notebooks.py --execute` to refresh them with outputs.
`pytest` covers the resampling core.

## Layout

```
src/srfdemo/srf.py    lineshapes, resampling matrices (fine->sensor, sensor->sensor
                      quadrature rule, per-column), NaN-aware apply with coverage QA
src/srfdemo/data.py   CMR search, download, open L2A, GLT orthorectification, spectral GeoTIFF
src/srfdemo/toy.py    synthetic fine-resolution spectrum, Sentinel-2 Gaussian band approximations
src/srfdemo/resources/emit_smile_20220421.npz
                      EMIT per-column centre offsets (1280 cols x 328 channels), derived from
                      emit-sds-l1b data/emit/EMIT_WavelengthCenters_20220421 (TVAC2 fit)
```

The core is plain NumPy so it can later run in Colab, in the browser, or inside a QGIS
Processing plugin unchanged.

## Caveats

* The fine-resolution spectrum in notebook 01 is **synthetic** (`srfdemo.toy`). Swap in a
  real high-resolution radiance (MODTRAN/libRadtran, TSIS-1 HSRS) for quantitative numbers.
* Sentinel-2 SRFs are **Gaussian approximations**; use ESA's tabulated SRFs for real work.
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
