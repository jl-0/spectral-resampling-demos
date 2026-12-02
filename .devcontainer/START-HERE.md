# QGIS + EnMAP-Box demo container

This container has **QGIS 4.4** (conda-forge, native on amd64 and arm64), EnMAP-Box from the
**jl-0 fork branch `resampling-exact-wavelength-source-fwhm`**, all of EnMAP-Box's core Python
dependencies, and this repo's notebooks.

## Run it

**On your own machine** (no Codespaces quota, no startup wait after the first build):
- VS Code with the *Dev Containers* extension: open this folder, then **Reopen in Container**. Or
- CLI: `npx @devcontainers/cli up --workspace-folder .`, then
  `npx @devcontainers/cli exec --workspace-folder . bash`.
- Needs Docker (Docker Desktop or Colima) with ~8 GB RAM and ~10 GB free disk.

**In GitHub Codespaces:** *Code → Codespaces → Create codespace*. It uses the same files.

## Use it

| What | How |
|---|---|
| QGIS desktop | Open the forwarded port **6080** (`http://localhost:6080` locally), password `vscode`, then run `qgis` in the desktop's terminal |
| What the fork fixes, headless | `python scripts/demo_enmapbox_resampling.py` |
| Notebooks | `jupyter lab --ip 0.0.0.0 --no-browser` (port 8888) |
| EnMAP-Box tests for the changed code | `cd ~/enmap-box && QT_QPA_PLATFORM=offscreen pytest tests/enmap-box/enmapboxprocessing/algorithm/test_SpectralResamplingByResponseFunctionConvolutionAlgorithmBase.py` |

In QGIS: *Processing Toolbox → EnMAP-Box → Spectral resampling → (to EnMAP / to Sentinel-2A / …)*
→ *Advanced Parameters* shows the two new options:

* **Use exact source band wavelengths:** no rounding of source band centres to whole nanometres.
* **Account for source band FWHM:** Gaussian targets are narrowed by the source FWHM in
  quadrature, so hyperspectral → hyperspectral doesn't blur twice.

Both default to off, so existing results are unchanged unless you opt in.

Try them on `examples/cuprite_small_emit_l2a_v002.tif`, a 61 × 61 px EMIT L2A V002 crop from
Cuprite, NV (2023-08-04). It needs no login.

## Try another EnMAP-Box branch

```bash
ENMAPBOX_REF=main bash .devcontainer/setup-enmapbox.sh          # upstream behaviour
ENMAPBOX_REF=resampling-exact-wavelength-source-fwhm bash .devcontainer/setup-enmapbox.sh
```
