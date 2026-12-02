# QGIS setup for EMIT data (macOS and Windows)

Goal: open EMIT L2A reflectance in QGIS as a proper *spectral* raster (real wavelengths on
every band), and get the existing **EnMAP-Box** plugin working for spectral profiles and
resampling. Written against **QGIS 3.44 LTR** (official macOS installer) and **EnMAP-Box
3.17.9**, checked on Apple Silicon on 2026-12-01.
**On Windows**, read §6 alongside these steps; it lists only what differs.

## 1. Install QGIS

1. Download the **3.44 LTR** macOS installer from <https://qgis.org/download/> and drag
   `QGIS.app` to `/Applications`.
2. First launch: macOS may block it. Right-click `QGIS.app` → **Open**, or allow it under
   *System Settings → Privacy & Security*.
3. QGIS ships its own Python (3.12 in 3.44) with NumPy, SciPy, scikit-learn, matplotlib and
   GDAL. GDAL includes the **netCDF** and **HDF5** drivers, so `.nc` files open directly.

## 2. Install EnMAP-Box *and its Python dependencies*

The plugin installs from the plugin manager, but **its Python dependencies don't**. If they
are missing, QGIS shows *"Error starting plugin: enmapboxplugin"* (also printed by
`qgis_process plugins`). On the machine this was written on, EnMAP-Box 3.17.9 was installed
but these were missing:

| Package | Needed for |
|---|---|
| `pyqtgraph`, `colorama` | EnMAP-Box GUI. **The plugin won't start without them.** |
| `defusedxml`, `skops` | core (XML reading, model files) |
| `netCDF4` | **Import EMIT L2A product** |
| `astropy`, `numba`, `lightgbm`, `xgboost`, `PyOpenGL`, … | optional extras (filters, EnSoMap, ML estimators, 3-D image cube) |

The full list ships inside the plugin at
`…/plugins/enmapboxplugin/.env/requirements.csv`.

### 2a. Install the plugin

1. *(Recommended)* **Settings → User Profiles → New Profile…**, name it `EnMAP-Box`, and
   restart QGIS into it. This keeps EnMAP-Box from destabilising your everyday profile.
2. **Plugins → Manage and Install Plugins…** → search **EnMAP-Box 3** → **Install Plugin**.

### 2b. Install the dependencies (choose one)

**Option 1: QGIS Python Console** (the EnMAP-Box docs' recommended macOS method).
**Plugins → Python Console**, paste, press Enter, then restart QGIS:

```python
import os, sys, runpy
os.makedirs("/Applications/QGIS.app/Contents/Frameworks/bin", exist_ok=True)  # pip expects it
pkgs = ["pyqtgraph", "colorama", "defusedxml", "skops", "netCDF4"]
# optional extras: pkgs += ["astropy", "numba>=0.57", "lightgbm", "xgboost", "PyOpenGL"]
sys.argv = ["pip", "install", "-U", "--no-warn-script-location"] + pkgs
try:
    runpy.run_module("pip", run_name="__main__")
except SystemExit:
    pass
```

**Option 2: Terminal**, using QGIS's own Python wrapper (sets `PYTHONHOME` correctly):

```bash
/Applications/QGIS.app/Contents/MacOS/python -m pip install -U \
    pyqtgraph colorama defusedxml skops netCDF4
```

A `--dry-run` of this command resolves cleanly on QGIS 3.44.14/arm64. It would install
pyqtgraph 0.14.0, colorama 0.4.6, defusedxml 0.7.1, skops 0.16.0 and netCDF4 1.7.5.1, plus
cftime, prettytable and wcwidth. The real install was **not** run while writing this guide.

**Check:** in the Python Console, `import pyqtgraph, netCDF4` should succeed. Then the EnMAP-Box
icon appears in the toolbar and `qgis_process plugins` lists `enmapboxplugin` without an error.

**Caveats**
* Packages land inside `QGIS.app`, so **upgrading or reinstalling QGIS wipes them**. Re-run
  step 2b after every QGIS upgrade.
* `netCDF4` wheels bundle their own HDF5 library, which can clash with the HDF5 inside
  QGIS's GDAL in the same process. If QGIS crashes after installing it, uninstall `netCDF4`
  and use the GeoTIFF route (§3a), which doesn't need it.
* The EnMAP-Box docs recommend **conda** on macOS if you also want EnPT (EnMAP
  pre-processing) or the deep-learning apps:
  `conda create -n enmapbox -c conda-forge enmapbox && conda activate enmapbox && qgis`.

## 3. Open EMIT data

### 3a. Easiest: the GeoTIFF written by notebook 02

`notebooks/02_real_emit_l2a.ipynb` writes `data/cuprite_emit_l2a_v002.tif`. It's orthorectified
with the GLT, bad bands are NaN, and every band carries its wavelength and FWHM in GDAL's
standard `IMAGERY` metadata domain.

* **Plain QGIS:** *Layer → Add Layer → Add Raster Layer…*. Band names read `745.49 nm` etc.
  For a true-colour view: *Layer Properties → Symbology → Multiband colour* with bands near
  650 / 560 / 470 nm.
* **EnMAP-Box:** drag the file onto a map view, then use the **Spectral Profile** tool to click
  pixels. The x-axis shows real wavelengths.
* Also written: `cuprite_as_sentinel2.tif` (12 bands) and `cuprite_crosstrack_sample.tif`
  (which EMIT crosstrack sample each map pixel came from).

### 3b. From the original `.nc` with EnMAP-Box

*Processing Toolbox → EnMAP-Box → Import data → **Import EMIT L2A product***, or drag the `.nc`
onto the EnMAP-Box *Sensor Product Import* panel. It applies the GLT, sets wavelength/FWHM,
optionally drops bad bands, and writes a GeoTIFF. Needs `netCDF4`. Headless equivalent:

```bash
/Applications/QGIS.app/Contents/MacOS/qgis_process run enmapbox:ImportEmitL2AProduct -- \
    file=EMIT_L2A_RFL_002_20230804T191650.nc skipBadBands=true \
    outputEmitL2ARaster=emit_ortho.tif
```

### 3c. Raw `.nc` in plain QGIS (not recommended for maps)

*Add Raster Layer* on the `.nc` lists its subdatasets. `reflectance` opens, but in **sensor
geometry** (downtrack × crosstrack) with **no map georeferencing**: the lat/lon/GLT arrays
live in the separate `location` group, which GDAL doesn't apply. Fine for a quick look at
values, wrong for overlaying on other layers. Use 3a or 3b instead.

## 4. Resampling with EnMAP-Box today, and its limits

*Processing Toolbox → EnMAP-Box → Spectral resampling* offers *to Sentinel-2 / Landsat /
EnMAP / DESIS / PRISMA / EMIT*, *to wavelength and FWHM* (Gaussian), *to response function
library* (tabulated SRFs) and *to custom sensor*. Reading the 3.17.9 source
(`enmapboxprocessing/algorithm/spectralresamplingbyresponsefunctionconvolutionalgorithmbase.py`)
shows how the convolution works:

* source band centres are **rounded to whole nanometres** before the target SRF (sampled on a
  1 nm grid) is applied to them;
* the source's own FWHM is **not** accounted for (the target SRF is applied to already-blurred
  samples);
* one SRF set applies to the **whole image**, with no per-column (smile) option.

That's fine for broad multispectral targets such as Sentinel-2 (notebook 01 §7 shows the
double-blur error there is ≲1 %). It isn't the "best output" path for hyperspectral-to-
hyperspectral harmonisation or smile-affected sensors. That gap is what `srfdemo.srf`
(quadrature rule, per-column matrices, coverage QA) prototypes for a future plugin.

## 5. Alternative: everything in a container (QGIS 4.4)

`.devcontainer/` in this repo builds QGIS 4.4 from conda-forge (native on Apple Silicon and on
Codespaces' amd64), with all EnMAP-Box core dependencies preinstalled and EnMAP-Box installed
from the `jl-0/enmap-box` fork branch, which adds the resampling options described in §4. No
changes to your desktop QGIS. See `.devcontainer/START-HERE.md`.

## 6. Windows

Everything above applies; these are the Windows-specific differences. *Not yet tested on a
Windows machine.*

### 6a. Desktop QGIS 3.44

1. **Install.** From <https://qgis.org/download/> take the **3.44 LTR standalone installer
   (MSI)**. (The OSGeo4W network installer works too; choose the `qgis-ltr` package.)
2. **EnMAP-Box plugin:** same as §2a.
3. **Dependencies (§2b).** Either:
   * **QGIS Python Console:** paste the §2b snippet but **delete the `os.makedirs(...)` line**
     (that macOS path doesn't exist on Windows); or
   * **OSGeo4W Shell** (Start menu → *QGIS 3.44 → OSGeo4W Shell*, installed by both
     installers), which already points at QGIS's Python:

     ```bat
     python -m pip install -U pyqtgraph colorama defusedxml skops netCDF4
     ```

   If you installed QGIS under `C:\Program Files`, run the shell **as administrator**, or pip
   can't write there.
4. **Headless runs (§3b).** `qgis_process` is a batch file in the install's `bin` folder,
   named after the package, e.g.
   `"C:\Program Files\QGIS 3.44.x\bin\qgis_process-qgis-ltr.bat" run enmapbox:ImportEmitL2AProduct -- ...`.
   From the OSGeo4W Shell, `qgis_process-qgis-ltr` on its own works.

### 6b. The container (QGIS 4.4 + EnMAP-Box fork)

* **No install at all:** use the **Open in GitHub Codespaces** badge in the README. It runs in
  the browser, so Windows doesn't matter.
* **Locally:** install **Docker Desktop** (WSL 2 backend), **VS Code**, and the
  **Dev Containers** extension. Clone the repo, open the folder in VS Code, choose
  *Reopen in Container*, then browse to <http://localhost:6080> (password `vscode`).
  * For a much faster build and file access, clone **inside WSL** (e.g. Ubuntu,
    `~/spectral-resampling-demos`) rather than onto `C:\`, and open it with
    *WSL: Open Folder in WSL* before *Reopen in Container*.
  * Give Docker Desktop at least **8 GB RAM** and ~15 GB free disk (*Settings → Resources*);
    the image is about 6.4 GB.
  * The repo's `.gitattributes` keeps shell scripts LF even when Git's `core.autocrlf` is on;
    with CRLF line endings the container setup would fail with `$'\r': command not found`.

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| *Error starting plugin: enmapboxplugin* | Missing Python deps. Do §2b, restart QGIS. |
| `ModuleNotFoundError: pyqtgraph` in the Python Console log | Same: §2b. |
| Import EMIT L2A fails with `No module named 'netCDF4'` | Install `netCDF4` (§2b) or use §3a. |
| Deps vanished after a QGIS update | Expected: re-run §2b. |
| EMIT layer sits off the coast of Africa / has no CRS | You opened the raw `.nc` (§3c). Use §3a or §3b. |
| GRASS warnings from `qgis_process` | Harmless for this workflow. |
| Windows: pip `Permission denied` / `Access is denied` | Run the OSGeo4W Shell as administrator (§6a). |
| Windows container: `$'\r': command not found` | Line endings: re-clone after `git config --global core.autocrlf input`, or clone inside WSL (§6b). |
