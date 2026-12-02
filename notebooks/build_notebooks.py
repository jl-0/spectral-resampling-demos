"""Build (and optionally execute) the demo notebooks from this one source file.

    python notebooks/build_notebooks.py            # write .ipynb files
    python notebooks/build_notebooks.py --execute  # write and run them, saving outputs

Keeping the source here makes the notebooks reviewable as plain diffs; the
committed .ipynb files are executed so GitHub shows the figures.
"""

import argparse
import html
import re
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).parent
REPO = "jl-0/spectral-resampling-demos"
BRANCH = "main"


def colab_badge(name):
    url = f"https://colab.research.google.com/github/{REPO}/blob/{BRANCH}/notebooks/{name}"
    return f"[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)]({url})"


# First code cell of every notebook: on Colab, install this repo's package (local runs skip it).
COLAB_SETUP = f'''
import sys
if "google.colab" in sys.modules:
    # keep Colab's preinstalled fsspec (its gcsfs/datasets pin it); s3fs then resolves to match
    from importlib.metadata import version
    fsspec_pin = "fsspec==" + version("fsspec")
    %pip install -q "srfdemo @ git+https://github.com/{REPO}@{BRANCH}" "{{fsspec_pin}}"
    # ISOFIT for its resampler only: --no-deps skips torch and its h5py/netCDF4 pins
    # (srfdemo already installs the few runtime deps ISOFIT's import needs)
    %pip install -q --no-deps isofit
'''


# Hover definitions. The first use of each term in a markdown cell is wrapped as
# <abbr title=..><span title=..>term</span></abbr>: Jupyter/Colab show abbr's dotted underline;
# GitHub strips <abbr> but keeps the <span> tooltip. Code, maths, links, HTML and headings are skipped.
GLOSSARY = {
    "FWHM": "Full width at half maximum: the width of a channel's response where it is half its peak",
    "SRF": "Spectral response function: how strongly one channel responds to light at each wavelength",
    "lineshape": "The shape of a channel's spectral response function (Gaussian, flat-topped, skewed, ...)",
    "smile": "Variation of a channel's centre wavelength across the detector columns of a pushbroom spectrometer",
    "keystone": "Spatial counterpart of smile: a ground pixel lands in slightly different columns at different wavelengths",
    "pushbroom": "A spectrometer that images one cross-track line at a time; each detector column sees its own spectrum",
    "centroid": "Response-weighted mean wavelength of an SRF; equals the peak only for symmetric shapes",
    "quadrature": "Widths add in quadrature: to reach a target FWHM t from source FWHM s, apply an SRF of width sqrt(t^2 - s^2)",
    "double blur": "Applying the full target SRF to data the source sensor already blurred, so the result is too wide",
    "band depth": "1 - (reflectance at a feature's centre / continuum there): the strength of an absorption feature",
    "continuum": "The smooth background reflectance an absorption feature is measured against",
    "crosstrack": "Across the flight direction; for EMIT, the 1242 samples across each image line",
    "cross-track": "Across the flight direction; for EMIT, the 1242 samples across each image line",
    "GLT": "Geometry lookup table: for each map pixel, which sensor-geometry pixel (line, sample) to take",
    "L2A": "EMIT Level 2A: surface reflectance after atmospheric correction",
    "TVAC": "Thermal-vacuum test: pre-flight calibration in a chamber simulating space",
    "REE": "Rare-earth elements",
    "Nd": "Neodymium, a rare-earth element with narrow absorption lines in the VNIR",
    "coverage": "Fraction of a target band's SRF that falls on valid source data",
}
_PROTECT = re.compile(r"`[^`]*`|\$[^$]*\$|\]\([^)]*\)|<[^>]+>|https?://\S+")


def gloss(text):
    out, wrapped = [], []
    seen = set()
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            out.append(line)
            continue
        parts = _PROTECT.split(line)
        kept = _PROTECT.findall(line)
        for i, part in enumerate(parts):
            for term, definition in GLOSSARY.items():
                if term.lower() in seen:
                    continue
                flags = 0 if term.isupper() or term[:1].isupper() else re.IGNORECASE
                m = re.search(rf"(?<![\w-]){re.escape(term)}s?(?![\w-])", part, flags)
                if m:
                    t = html.escape(definition, quote=True)
                    wrapped.append(f'<abbr title="{t}"><span title="{t}">{m.group(0)}</span></abbr>')
                    # placeholder, so later terms can't match inside this tooltip's text
                    part = part[:m.start()] + f"\x00{len(wrapped) - 1}\x00" + part[m.end():]
                    seen.add(term.lower())
            parts[i] = part
        line = parts[0] + "".join(k + p for k, p in zip(kept, parts[1:]))
        out.append(line)
    return re.sub("\x00(\\d+)\x00", lambda m: wrapped[int(m.group(1))], "\n".join(out))


def md(s):
    return nbf.v4.new_markdown_cell(gloss(s.strip("\n")))


def code(s):
    return nbf.v4.new_code_cell(s.strip("\n"))


# =========================================================================
# 01 - Smile and lineshape
# =========================================================================
NB01 = [
md(colab_badge("01_smile_and_lineshape.ipynb") + r"""

# 01 · Spectral smile and lineshape: what they are and why they matter

**Context.** Future VSWIR imaging spectrometers (e.g. EAGLE-VSWIR) will be combined with
EMIT, AVIRIS-3, EnMAP, PRISMA, Tanager and multispectral sensors. Getting the *best*
answer from that mix means knowing exactly what spectral response each measurement had:
where each channel is centred (**wavelength calibration**, including **smile**) and what
shape its response has (**lineshape**, a.k.a. the spectral response function, **SRF**).
EMIT stands in for the future sensor here.

This notebook needs **no data download**. It uses a synthetic, finely sampled spectrum
(`srfdemo.toy`) and EMIT's real per-column wavelength calibration (bundled, derived from
`emit-sds-l1b/data/emit/EMIT_WavelengthCenters_20220421`).

| Term | Meaning |
|---|---|
| **SRF / lineshape** | How strongly one channel responds to light at each wavelength. Usually *assumed* Gaussian with a given FWHM. |
| **FWHM** | Full width at half maximum of the SRF (EMIT: ~8.5 nm). |
| **Smile** | In a pushbroom spectrometer each cross-track detector column records its own spectrum; optical distortion makes a channel's centre wavelength vary slightly from column to column, typically a curve that "smiles" across the array. |
| **Keystone** | The spatial counterpart: a given ground pixel lands in slightly different columns at different wavelengths. Not covered here. |

### Existing tools used here, and what this repo adds

| Tool | What it does | Used in |
|---|---|---|
| [ISOFIT](https://github.com/isofit/isofit) `isofit.core.common.resample_spectrum` | Convolves a fine spectrum with Gaussian (or tabulated) SRFs. EMIT's own L1B/L2A code calls it. | §3 (simulate EMIT), §7 (truth and the shortcut) |
| [Spectral Python (SPy)](https://github.com/spectralpython/spectral) `spectral.BandResampler` | Sensor-to-sensor resampling between Gaussian band sets | §7 |
| [pyspectral](https://github.com/pytroll/pyspectral) | Official tabulated SRFs for many sensors (ESA's Sentinel-2 MSI here) | §7, notebook 02 |
| [EnMAP-Box](https://github.com/EnMAP-Box/enmap-box) | QGIS plugin with spectral resampling to sensors | The QGIS container ([README](https://github.com/jl-0/spectral-resampling-demos#resampling-demo-with-qgis)) |
| [emit-sds-l1b](https://github.com/emit-sds/emit-sds-l1b) `data/emit/EMIT_WavelengthCenters_20220421` | EMIT's per-column wavelength calibration | §2 (bundled as `emit_smile_20220421.npz`) |

`srfdemo` (this repo) only does what we didn't find in those tools: parametric non-Gaussian
lineshapes, sensor-to-sensor resampling with the quadrature rule, per-detector-column (smile)
matrices, and coverage QA. If one of these already exists somewhere, please
[open an issue](https://github.com/jl-0/spectral-resampling-demos/issues).
"""),
code(COLAB_SETUP),
code(r"""
import numpy as np
import matplotlib.pyplot as plt
from importlib.resources import files

from isofit.core.common import resample_spectrum      # ISOFIT
from spectral import BandResampler                    # Spectral Python (SPy)
from srfdemo import sensors, srf, toy                 # this repo

plt.rcParams.update({"figure.figsize": (10, 3.6), "axes.grid": True, "grid.alpha": 0.3})
EMIT_FWHM = 8.5      # nm, typical EMIT channel width
EMIT_STEP = 7.4      # nm, typical EMIT channel spacing
"""),
md(r"""
## 1. Lineshapes with the *same* FWHM can still differ

Processing chains (ISOFIT, EnMAP-Box resampling, most published band conversions) assume a
Gaussian SRF defined only by centre and FWHM. Real spectrometer SRFs can be flatter-topped
or asymmetric. Below, three shapes share one centre and one FWHM, so any difference
downstream is due to *shape alone*.
"""),
code(r"""
wl = np.arange(2170, 2230, 0.01)
fig, ax = plt.subplots()
for name, kw in [("gaussian", {}), ("super_gaussian", {"order": 4}), ("skewed_gaussian", {"asymmetry": 0.3})]:
    r = srf.LINESHAPES[name](wl, 2200, EMIT_FWHM, **kw)
    ax.plot(wl, r, label=f"{name}  (centroid {srf.srf_centroid(wl, r):.2f} nm)")
ax.axhline(0.5, color="k", lw=0.6, ls=":")
# label the FWHM: the width of the curves at half their peak
ax.annotate("", xy=(2200 - EMIT_FWHM / 2, 0.5), xytext=(2200 + EMIT_FWHM / 2, 0.5),
            arrowprops=dict(arrowstyle="<->", color="k", lw=1.2, shrinkA=0, shrinkB=0))
ax.text(2200, 0.53, f"FWHM = {EMIT_FWHM} nm", ha="center", va="bottom", fontsize=9,
        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))
ax.text(2171, 0.51, "half maximum", fontsize=8, va="bottom")
ax.set(xlabel="wavelength (nm)", ylabel="relative response", title="Three SRFs, all centred at 2200 nm with FWHM 8.5 nm")
ax.legend(); plt.show()
"""),
md(r"""
Note the skewed SRF: its *peak* is at 2200 nm but its *centroid* is not. Which of the two
a calibration report calls "the centre wavelength" matters when you resample.

## 2. Smile in EMIT, measured

The bundled table holds the pre-flight (TVAC, 2022-04-21) per-column centre wavelengths for
all 328 detector rows × 1280 columns, expressed as offsets from column 640 (the column whose
wavelengths are written into every EMIT product).
"""),
code(r"""
res = np.load(files("srfdemo") / "resources" / "emit_smile_20220421.npz")
centers640, offset = res["center_col640_nm"], res["offset_nm"]     # offset: (1280 columns, 328 channels)
in_range = (centers640 > 380) & (centers640 < 2500)
spread = offset.max(axis=0) - offset.min(axis=0)
print(f"per-channel centre spread across all 1280 columns: median {np.median(spread[in_range]):.3f} nm, "
      f"max {spread[in_range].max():.3f} nm  (channel spacing ~{EMIT_STEP} nm)")

fig, ax = plt.subplots()
cols = np.arange(offset.shape[0])
for target in (500, 1000, 1600, 2200):
    i = np.argmin(np.abs(centers640 - target))
    ax.plot(cols, offset[:, i], label=f"channel at {centers640[i]:.0f} nm")
ax.plot(cols, srf.synthetic_smile([0.0], 1280, peak_nm=0.5)[:, 0], "k--",
        label="hypothetical sensor: 0.5 nm edge smile")
ax.set(xlabel="detector column", ylabel="centre offset vs column 640 (nm)",
       title="EMIT smile is tiny; the dashed line shows what a 'visible' smile looks like")
ax.legend(fontsize=8); plt.show()
"""),
md(r"""
EMIT was designed for spectral uniformity (Dyson spectrometer, >98 % uniformity per
Thompson et al. 2024). On-orbit work from the team (Ahlebæk et al. 2026 preprint,
*Beyond Spectral Smile*) retrieves cross-track variations "on the order of 1 % of a spectral
channel width" from atmospheric features: tens of picometres. **A new sensor will not
necessarily be this clean**, which is why the experiments below sweep larger values.

## 3. A finely sampled scene spectrum

To see what an instrument does to a spectrum we need the spectrum *before* the
instrument: something sampled far finer than one channel. The toy spectrum has broad
mineral features (kaolinite, alunite, calcite), narrow neodymium (REE) lines and two bands of
very narrow atmospheric-style lines.
"""),
code(r"""
wl_fine, scene = toy.scene()
centers = np.arange(400, 2490, EMIT_STEP)          # an EMIT-like channel grid
emit_f = np.full(centers.size, EMIT_FWHM)
obs = resample_spectrum(scene, wl_fine, centers, emit_f)            # ISOFIT: fine spectrum -> EMIT-like channels
ours = srf.response_matrix(wl_fine, centers, EMIT_FWHM) @ scene     # srfdemo, same Gaussian SRFs
print(f"ISOFIT vs srfdemo for Gaussian SRFs: max relative difference {np.max(np.abs(ours / obs - 1)):.1e}")

fig, ax = plt.subplots()
ax.plot(wl_fine, scene, lw=0.5, color="0.6", label="scene (0.05 nm)")
ax.plot(centers, obs, ".-", ms=3, label="seen by EMIT-like channels (Gaussian, 8.5 nm)")
for name, (c, *_ ) in toy.MINERAL_FEATURES.items():
    ax.annotate(name, (c, 0.02), rotation=90, fontsize=7, ha="center")
ax.set(xlabel="wavelength (nm)", ylabel="reflectance-like", ylim=(0, 0.55)); ax.legend(); plt.show()
"""),
md(r"""
ISOFIT's resampler takes a Gaussian or a tabulated SRF file. §4–6 sweep parametric
non-Gaussian shapes, so they use `srf.response_matrix`, which matches ISOFIT for the
Gaussian case (checked above).

## 4. Experiment: lineshape mismatch

Suppose the instrument's true SRF is flat-topped (or skewed), but processing assumes a
Gaussian of the same centre and FWHM. A retrieval's forward model then predicts the wrong
measurement. The error is the difference between what the instrument really recorded and
what the Gaussian assumption predicts.
"""),
code(r"""
model_gauss = obs
cases = {"super-Gaussian (order 4)": dict(shape="super_gaussian", order=4),
         "skewed (asymmetry 0.3)": dict(shape="skewed_gaussian", asymmetry=0.3)}

def between(lo, hi):
    return (centers > lo) & (centers < hi)

regions = {
    "Nd (REE) lines": between(733, 752) | between(788, 812) | between(858, 878),
    "atmospheric bands": between(755, 775) | between(918, 965),
    "SWIR minerals": between(2100, 2400),
}
regions["smooth continuum"] = ~np.any(list(regions.values()), axis=0)

fig, ax = plt.subplots()
print(f"{'max |error| (%)':26s}" + "".join(f"{k:>20s}" for k in regions))
for label, kw in cases.items():
    true_obs = srf.response_matrix(wl_fine, centers, EMIT_FWHM, **kw) @ scene
    err = 100 * (true_obs - model_gauss) / model_gauss
    ax.plot(centers, err, label=label)
    print(f"{label:26s}" + "".join(f"{np.abs(err[m]).max():20.2f}" for m in regions.values()))
ax.set(xlabel="wavelength (nm)", ylabel="error vs Gaussian assumption (%)",
       title="Lineshape mismatch at fixed centre and FWHM"); ax.legend(); plt.show()
"""),
md(r"""
The errors follow **curvature within one channel width**. A symmetric shape change
(super-Gaussian) is largest on the narrow Nd lines. An asymmetric SRF also moves the
*centroid*, so it acts partly like a wavelength shift and is largest on the steep flanks of
the 2.2 µm features. Smooth continuum is affected least.

Two caveats about the toy. Its atmospheric "lines" are packed so densely that, at 8.5 nm,
they behave like one broad band. Real radiance has isolated lines far narrower than a
channel (O₂-A, water, solar Fraunhofer lines), and that's where retrievals leave
lineshape residuals. To quantify that, run this notebook on a real high-resolution radiance
(MODTRAN/libRadtran or the TSIS-1 HSRS solar spectrum) instead of `toy.scene()`.

## 5. Experiment: centre-wavelength error (smile)

Now keep the Gaussian shape but shift every centre by δλ, the effect of uncorrected smile at
one column. To first order the error is the spectrum's slope times the shift.
"""),
code(r"""
fig, ax = plt.subplots()
for shift in (0.02, 0.1, 0.5, 1.0):
    shifted = srf.response_matrix(wl_fine, centers + shift, EMIT_FWHM) @ scene
    err = 100 * (shifted - obs) / obs
    ax.plot(centers, err, label=f"δλ = {shift} nm  (max {np.abs(err).max():.2f} %)")
ax.set(xlabel="wavelength (nm)", ylabel="error (%)",
       title="Error from an unmodelled centre shift (EMIT's own smile is ~0.02 nm)")
ax.legend(fontsize=8); plt.show()

slope = np.gradient(obs, centers)
first_order = 100 * slope * 0.5 / obs
exact = 100 * (srf.response_matrix(wl_fine, centers + 0.5, EMIT_FWHM) @ scene - obs) / obs
print(f"first-order (slope x shift) vs exact for 0.5 nm: correlation {np.corrcoef(first_order, exact)[0, 1]:.3f}")
"""),
md(r"""
## 6. Does it change a mineral answer?

Mineral mapping keys on band depth after continuum removal. Measure the kaolinite
2206 nm and Nd 800 nm depths under each assumption.
"""),
code(r"""
def band_depth(wl, s, left, center, right):
    # Linear continuum between two shoulders, depth at the centre channel.
    sl, sc, sr = (np.interp(x, wl, s) for x in (left, center, right))
    cont = sl + (sr - sl) * (center - left) / (right - left)
    return 1 - sc / cont

features = {"kaolinite 2206": (2120, 2206, 2250), "Nd 800": (780, 800, 820)}
variants = {
    "Gaussian (reference)": srf.response_matrix(wl_fine, centers, EMIT_FWHM),
    "super-Gaussian": srf.response_matrix(wl_fine, centers, EMIT_FWHM, shape="super_gaussian", order=4),
    "skewed": srf.response_matrix(wl_fine, centers, EMIT_FWHM, shape="skewed_gaussian", asymmetry=0.3),
    "shift +0.5 nm": srf.response_matrix(wl_fine, centers + 0.5, EMIT_FWHM),
    "FWHM +10 %": srf.response_matrix(wl_fine, centers, EMIT_FWHM * 1.1),
}
print(f"{'variant':22s}" + "".join(f"{k:>18s}" for k in features))
ref = {k: band_depth(centers, variants['Gaussian (reference)'] @ scene, *v) for k, v in features.items()}
for name, W in variants.items():
    s = W @ scene
    row = "".join(f"{band_depth(centers, s, *v):10.4f} ({100*(band_depth(centers, s, *v)/ref[k]-1):+5.1f}%)" for k, v in features.items())
    print(f"{name:22s}{row}")
"""),
md(r"""
A small centre shift barely moves band depth, because a symmetric feature measured at its
centre is insensitive to shifts to first order. Shifts show up instead as the slope errors in
§5, and in feature *position* fits. **Shape and FWHM change band depth directly**, and the
narrow Nd line is 2–4× more sensitive than the broad kaolinite feature. That's why REE
mapping (the critical-minerals case) is where SRF knowledge pays off first.

## 7. Cross-sensor resampling: existing tools vs the double blur

To move EMIT data to another sensor's bands, the common shortcut applies the target SRF to
EMIT's samples. But EMIT's channels already blurred the spectrum by 8.5 nm. Gaussian widths
add in quadrature, so the extra blur needed is only √(FWHM²_target − FWHM²_EMIT).

Three ways to go from EMIT-like channels to Gaussian target channels every 10 nm, each compared
with the truth (the fine spectrum convolved with the target SRF directly, by ISOFIT):

* **ISOFIT `resample_spectrum` on EMIT's samples:** the shortcut. The function is meant for fine
  spectra; this shows what happens when it's reused on sensor data.
* **SPy `BandResampler`:** weights the target Gaussian over each source band's ±FWHM/2 window.
* **`srf.hyperspectral_matrix` (this repo):** the quadrature rule, applied to a cubic spline
  through EMIT's samples, because the extra-blur kernel is often narrower than EMIT's 7.4 nm
  channel spacing.
"""),
code(r"""
tgt_c = np.arange(905, 2440, 10.0)
widths = [9, 10, 11, 15, 20, 30]
methods = {
    "ISOFIT on EMIT samples (blurs twice)": lambda f: resample_spectrum(obs, centers, tgt_c, f),
    "SPy BandResampler": lambda f: BandResampler(centers, tgt_c, emit_f, f)(obs),
    "srfdemo quadrature": lambda f: srf.hyperspectral_matrix(centers, emit_f, tgt_c, f)[0] @ obs,
}
worst = {name: [] for name in methods}
print(f"{'target FWHM':>11s}" + "".join(f"{n:>40s}" for n in methods) + "   (max |error| %, median |error| %)")
for w in widths:
    f = np.full(tgt_c.size, float(w))
    truth = resample_spectrum(scene, wl_fine, tgt_c, f)
    row = f"{w:9d} nm"
    for name, run in methods.items():
        e = 100 * np.abs(run(f) / truth - 1)
        worst[name].append(e.max())
        row += f"{e.max():30.2f} / {np.median(e):7.4f}"
    print(row)

fig, ax = plt.subplots()
for name, v in worst.items():
    ax.semilogy(widths, v, "o-", label=name)
ax.set(xlabel="target FWHM (nm)", ylabel="max |error| (%)",
       title="EMIT (8.5 nm) to a Gaussian target sensor, worst channel")
ax.legend(); plt.show()
"""),
md(r"""
Medians are tiny for every method because the toy is smooth almost everywhere. The worst
channels, on the narrow Nd lines and steep feature edges, tell them apart:

* the **shortcut** is off by 0.6–3 %, less as the target gets wider;
* **SPy** does better than the shortcut near EMIT's width, but gets *worse* for wide targets
  (3–4 % at 20–30 nm) because it drops the target SRF's tails outside each band's window;
* the **quadrature rule** stays under 0.6 % at every width.

### Sentinel-2, with its real SRFs

Multispectral bands aren't Gaussian. `pyspectral` supplies ESA's tabulated Sentinel-2A
curves (`srfdemo.sensors.sentinel2`; the first call downloads them, ~14 MB). B10 (cirrus,
1375 nm) sits in a water band and is skipped.
"""),
code(r"""
s2 = sensors.sentinel2()
names = [b for b in s2 if b != "B10"]
tab = [(s2[b]["wl"], s2[b]["response"]) for b in names]
s2_c = np.array([s2[b]["center"] for b in names])
s2_f = np.array([s2[b]["fwhm"] for b in names])

truth = srf.tabulated_response(wl_fine, tab) @ scene                   # ESA SRFs on the fine spectrum
results = {
    "Gaussian shape, perfect data": resample_spectrum(scene, wl_fine, s2_c, s2_f),
    "ESA SRF on EMIT (srfdemo)": srf.tabulated_matrix(centers, tab) @ obs,
    "Gaussian on EMIT (SPy)": BandResampler(centers, s2_c, emit_f, s2_f)(obs),
}
print(f"{'band':5s}{'centre':>8s}{'FWHM':>6s}" + "".join(f"{k:>30s}" for k in results) + "   (error vs truth, %)")
for i, b in enumerate(names):
    print(f"{b:5s}{s2_c[i]:8.1f}{s2_f[i]:6.0f}" + "".join(f"{100 * (v[i] / truth[i] - 1):+30.2f}" for v in results.values()))

fig, ax = plt.subplots()
for b in ("B05", "B06", "B07", "B8A"):
    line, = ax.plot(s2[b]["wl"], s2[b]["response"] / s2[b]["response"].max(), label=f"{b} (ESA)")
    gw = np.linspace(s2[b]["center"] - 2 * s2[b]["fwhm"], s2[b]["center"] + 2 * s2[b]["fwhm"], 400)
    ax.plot(gw, srf.gaussian(gw, s2[b]["center"], s2[b]["fwhm"]) / srf.gaussian(0, 0, s2[b]["fwhm"]),
            "--", color=line.get_color(), lw=1)
ax.set(xlim=(680, 940), xlabel="wavelength (nm)", ylabel="relative response",
       title="Sentinel-2 red-edge bands: ESA's curves (solid) vs Gaussians of the same centre and FWHM (dashed)")
ax.legend(fontsize=8, loc="center right"); plt.show()

narrow_c = np.arange(700, 900, 2.0)
_, sharpened = srf.hyperspectral_matrix(centers, emit_f, narrow_c, 5.0)
print(f"EMIT -> hypothetical 5 nm sensor: {sharpened.sum()} of {sharpened.size} target channels flagged "
      "as needing more resolution than EMIT has.")
"""),
md(r"""
Replacing ESA's curve with a Gaussian of the same centre and FWHM costs up to ~2 % (B07) even
with *perfect* data: §4's lineshape lesson again, now for a real sensor. Applying the official
curve to EMIT data is closest on most bands, and SPy's window cut-off shows up again on the
widest band (B12, 173 nm). B06 stays off by ~2 % with every method, and B07 by 0.7–1.9 %:
the toy's Nd lines and 760 nm band sit on their edges, detail EMIT's 8.5 nm channels have
already smoothed away. (SPy's smaller B07 and B8A errors come from its Gaussian and its window
cut-off happening to cancel, not from a better shape.)

So the lesson flips with the target. For **multispectral** targets the SRF *shape* matters
more than the double blur, and tabulated curves exist (pyspectral covers many sensors). For
**hyperspectral** targets near EMIT's own width, the double blur dominates, which is the case a
multi-sensor EAGLE-era product depends on.

## Takeaways

1. **Lineshape errors** follow spectral curvature within a channel: narrow REE lines, steep
   feature flanks, and (in real radiance) isolated atmospheric and solar lines.
2. **Smile** is a per-column centre error. EMIT's is ~0.02 nm and negligible; a sensor with
   0.5–1 nm smile produces percent-level errors wherever the spectrum is sloped.
3. **Band depth** is most sensitive to SRF shape and FWHM, and narrow features are the most
   sensitive of all.
4. **Cross-sensor** resampling should remove the source's own blur (quadrature rule, resolved
   on a fine grid), use the target's *real* SRF where it's published (pyspectral), and flag
   channels it can't honestly produce.
5. Correcting smile needs the **detector column** for every pixel. That lives in the GLT,
   which notebook 02 uses on real EMIT data.

**References.** Thompson, D. R., et al. (2024), *On-orbit calibration and performance of the
EMIT imaging spectrometer*, RSE 303, 113986, doi:10.1016/j.rse.2023.113986. ·
Ahlebæk, M. J., Thompson, D. R., Eckert, R. F., Brodrick, P. G., Frandsen, M. T., Green, R. O.
(2026), *Beyond Spectral Smile: Comprehensive Imaging Spectrometer Wavelength Calibration from
Atmospheric Features*, EGUsphere preprint, doi:10.5194/egusphere-2026-4701.

**Software.** [ISOFIT](https://github.com/isofit/isofit) ·
[Spectral Python](https://github.com/spectralpython/spectral) ·
[pyspectral](https://github.com/pytroll/pyspectral) ·
[EnMAP-Box](https://github.com/EnMAP-Box/enmap-box) ·
[emit-sds-l1b](https://github.com/emit-sds/emit-sds-l1b)
"""),
]


# =========================================================================
# 02 - Real EMIT L2A V002 data
# =========================================================================
NB02 = [
md(colab_badge("02_real_emit_l2a.ipynb") + r"""

# 02 · Real data: EMIT L2A reflectance (V002, 2023) at Cuprite, Nevada

This notebook downloads **one** EMIT L2A reflectance granule from collection version **002**
(~1.8 GB), looks at what spectral information the product carries, and then:

1. shows the scene and a mineral spectrum,
2. maps the **detector column** of every pixel through the GLT (the hook for smile correction),
3. estimates what an uncorrected smile *would* do to this scene,
4. resamples a subset to Sentinel-2 with ESA's tabulated SRFs (via pyspectral), and
5. writes GeoTIFFs with proper per-band wavelength metadata for QGIS / EnMAP-Box
   (see `docs/QGIS-setup.md`).

**Login.** Downloading needs a free [Earthdata Login](https://urs.earthdata.nasa.gov/).
`earthaccess` uses `~/.netrc` if present, then `EARTHDATA_USERNAME`/`EARTHDATA_PASSWORD`, and
otherwise prompts. Searching needs no login.
"""),
code(COLAB_SETUP),
code(r"""
import numpy as np
import matplotlib.pyplot as plt
import rasterio
from rasterio.transform import Affine

from srfdemo import data, sensors, srf

plt.rcParams.update({"figure.figsize": (10, 3.6), "axes.grid": True, "grid.alpha": 0.3})
"""),
md(r"""
## 1. Find 2023 V002 granules over Cuprite (no login needed)
"""),
code(r"""
results = data.search(bbox=(-117.25, 37.45, -117.10, 37.60), max_cloud=10)
for g in results:
    umm = g["umm"]
    print(umm["GranuleUR"], " cloud", umm.get("CloudCover"), "%")
print("\nusing:", data.DEFAULT_GRANULE)
"""),
md(r"""
## 2. Download and open
"""),
code(r"""
path = data.fetch()                     # skipped if already in ./data
ds = data.open_l2a(path)
print(path.name, f"{path.stat().st_size/1e9:.2f} GB")
print(dict(ds.sizes))
print("wavelengths shape:", ds["wavelengths"].shape, " fwhm shape:", ds["fwhm"].shape)
print(f"range {float(ds.wavelengths.min()):.1f}-{float(ds.wavelengths.max()):.1f} nm, "
      f"FWHM {float(ds.fwhm.min()):.2f}-{float(ds.fwhm.max()):.2f} nm")
"""),
md(r"""
**What the product does *not* carry:** `wavelengths` and `fwhm` are a single 1-D vector
(285 channels) for the whole scene. That's the calibration of detector column 640. There
is no per-column (smile) table in the product, and no SRF shape beyond "Gaussian with this
FWHM". Per-column resampling therefore needs an external calibration file, which is why
notebook 01 bundles one.
"""),
md(r"""
Two more geometry facts matter for per-column work:

* The product has **1242 crosstrack samples**, but EMIT's focal plane (and its calibration
  files) has **1280 columns**. Turning a product sample into a physical column needs the L1B
  subframe offset and orientation, which come from the instrument team, not the product.
* The data are in **sensor geometry** (downtrack × crosstrack). The `location/glt_x`,
  `glt_y` arrays say, for every map pixel, which sensor pixel to take. That's also the only
  place a map pixel's crosstrack sample survives.
"""),
code(r"""
wl = ds["wavelengths"].values.astype(float)
fwhm = ds["fwhm"].values.astype(float)
good = ds["good_wavelengths"].values.astype(bool)
print(f"{(~good).sum()} of {good.size} channels flagged bad (water bands etc.)")

# Cuprite window (~22 x 17 km), orthorectified with the GLT
BBOX = (-117.30, 37.45, -117.08, 37.60)
cube, gt, columns = data.ortho_crop(ds, BBOX)
cube[..., ~good] = np.nan
print("crop:", cube.shape, " geotransform:", gt)
"""),
md(r"""
## 3. The scene, and the crosstrack sample behind every map pixel
"""),
code(r"""
def band(x):
    return int(np.argmin(np.abs(wl - x)))

def stretch(a):
    lo, hi = np.nanpercentile(a, (2, 98))
    return np.clip((a - lo) / (hi - lo), 0, 1)

extent = (gt[0], gt[0] + gt[1] * cube.shape[1], gt[3] + gt[5] * cube.shape[0], gt[3])
rgb = np.dstack([stretch(cube[..., band(x)]) for x in (650, 560, 470)])
fig, axs = plt.subplots(1, 2, figsize=(12, 4.5))
axs[0].imshow(np.nan_to_num(rgb), extent=extent); axs[0].set_title("True colour (650/560/470 nm)")
im = axs[1].imshow(np.where(columns >= 0, columns, np.nan), extent=extent, cmap="viridis")
axs[1].set_title("crosstrack sample per map pixel (GLT)")
plt.colorbar(im, ax=axs[1], shrink=0.8)
for a in axs:
    a.grid(False); a.xaxis.set_major_locator(plt.MaxNLocator(4))
plt.show()
"""),
md(r"""
## 4. A mineral spectrum

The 2.1–2.4 µm SWIR holds Cuprite's alteration minerals (alunite, kaolinite, buddingtonite).
Below: the brightest spectrum with the deepest 2.16–2.21 µm absorption in the window,
picked automatically by a simple band-depth index.
"""),
code(r"""
def depth(c, left, center, right):
    l, m, r = c[..., band(left)], c[..., band(center)], c[..., band(right)]
    cont = l + (r - l) * (wl[band(center)] - wl[band(left)]) / (wl[band(right)] - wl[band(left)])
    return 1 - m / cont

d2180 = depth(cube, 2120, 2180, 2250)
iy, ix = np.unravel_index(np.nanargmax(np.where(np.isfinite(d2180), d2180, -1)), d2180.shape)
spec = cube[iy, ix]
lon, lat = gt[0] + (ix + 0.5) * gt[1], gt[3] + (iy + 0.5) * gt[5]
print(f"pixel ({iy}, {ix})  lon {lon:.4f}  lat {lat:.4f}  2.18 um band depth {d2180[iy, ix]:.3f}  "
      f"crosstrack sample {columns[iy, ix]}")

fig, axs = plt.subplots(1, 2, figsize=(12, 3.6), gridspec_kw={"width_ratios": [2, 1]})
axs[0].plot(wl, spec); axs[0].set(xlabel="wavelength (nm)", ylabel="reflectance", title="EMIT L2A V002 spectrum")
sw = (wl > 2050) & (wl < 2400)
axs[1].plot(wl[sw], spec[sw], ".-"); axs[1].set(xlabel="wavelength (nm)", title="SWIR detail")
plt.show()
"""),
md(r"""
## 5. What would an uncorrected smile do to this scene?

EMIT's smile is negligible (~0.02 nm, notebook 01). Suppose instead a sensor had a 1 nm edge
smile that processing ignored. To first order, the reflectance error at each pixel is the
spectrum's slope × that pixel's centre shift, and the shift depends on the crosstrack
position from the GLT. This is the error a per-column resampler removes.
"""),
code(r"""
n_cols = int(ds.sizes["crosstrack"])
shift_by_col = srf.synthetic_smile([0.0], n_cols, peak_nm=1.0)[:, 0]      # nm, per crosstrack sample
shift = np.where(columns >= 0, shift_by_col[np.clip(columns, 0, None)], np.nan)
slope = np.gradient(cube, wl, axis=-1)
err_pct = 100 * slope * shift[..., None] / cube

b = band(2200)
fig, axs = plt.subplots(1, 2, figsize=(12, 4.5))
im0 = axs[0].imshow(shift, extent=extent, cmap="magma"); axs[0].set_title("assumed centre shift (nm)")
plt.colorbar(im0, ax=axs[0], shrink=0.8)
im1 = axs[1].imshow(np.abs(err_pct[..., b]), extent=extent, cmap="magma", vmax=np.nanpercentile(np.abs(err_pct[..., b]), 99))
axs[1].set_title(f"|reflectance error| at {wl[b]:.0f} nm (%)"); plt.colorbar(im1, ax=axs[1], shrink=0.8)
for a in axs:
    a.grid(False); a.xaxis.set_major_locator(plt.MaxNLocator(4))
plt.show()
print(f"scene 99th-percentile |error| over all good channels: {np.nanpercentile(np.abs(err_pct), 99):.2f} %")
"""),
md(r"""
The error tracks **swath position × spectral slope**: it grows toward the swath edges, and
it's largest where the surface spectrum is steep, on absorption-feature flanks. In a mosaic
that shows up as across-track striping. Per-column resampling (`srf.per_column_matrices` +
`srf.apply_per_column`, driven by the `columns` array above) removes it, given the
sensor's true per-column centres.

## 6. Resample the crop to Sentinel-2 (ESA's SRFs, with coverage QA)

The Sentinel-2 curves come from [pyspectral](https://github.com/pytroll/pyspectral) (see notebook 01 §7 for
why the real shape matters more than the double blur for these broad bands). Coverage is the
fraction of each band's SRF that falls on valid EMIT channels. It's 1 for every band here; it
would drop for a band touching the masked water bands (like B10, which is skipped).
"""),
code(r"""
s2_srfs = sensors.sentinel2()
s2_names = [b for b in s2_srfs if b != "B10"]          # B10 (1375 nm cirrus) is inside a water band
s2_c = np.array([s2_srfs[b]["center"] for b in s2_names])
s2_f = np.array([s2_srfs[b]["fwhm"] for b in s2_names])
W = srf.tabulated_matrix(wl, [(s2_srfs[b]["wl"], s2_srfs[b]["response"]) for b in s2_names])
s2, coverage = srf.apply(W, cube, valid=good)
print("min SRF coverage per band:", {n: round(float(np.nanmin(c)), 3) for n, c in zip(s2_names, np.moveaxis(coverage, -1, 0))})

fig, ax = plt.subplots()
ax.plot(wl, spec, color="0.6", label="EMIT")
ax.plot(s2_c, s2[iy, ix], "o", label="as Sentinel-2 (ESA SRFs via pyspectral)")
ax.set(xlabel="wavelength (nm)", ylabel="reflectance"); ax.legend(); plt.show()
"""),
md(r"""
## 7. Write GeoTIFFs for QGIS / EnMAP-Box

Both files carry per-band centre wavelength and FWHM in GDAL's standard `IMAGERY` domain,
so EnMAP-Box treats them as spectral rasters (spectral profiles, resampling algorithms).
The crosstrack-sample raster is written too, so per-column tools have what they need.
"""),
code(r"""
out = data.DATA_DIR
emit_tif = data.write_spectral_geotiff(out / "cuprite_emit_l2a_v002.tif", cube, gt, wl, fwhm)
s2_tif = data.write_spectral_geotiff(out / "cuprite_as_sentinel2.tif", s2, gt, s2_c, s2_f, band_names=s2_names)
with rasterio.open(out / "cuprite_crosstrack_sample.tif", "w", driver="GTiff", height=columns.shape[0],
                   width=columns.shape[1], count=1, dtype="int16", crs="EPSG:4326",
                   transform=Affine.from_gdal(*gt), nodata=-1) as dst:
    dst.write(columns.astype("int16"), 1)

with rasterio.open(emit_tif) as src:      # read back what QGIS will see
    print(src.count, "bands;", "band 50:", src.descriptions[49], src.tags(50, ns="IMAGERY"))
for p in sorted(out.glob("cuprite_*.tif")):
    print(f"{p.name:34s} {p.stat().st_size/1e6:7.1f} MB")
"""),
md(r"""
Open `data/cuprite_emit_l2a_v002.tif` in QGIS (see `docs/QGIS-setup.md`). With EnMAP-Box,
the Spectral Profile tool will plot real wavelengths on the x-axis.
"""),
]


NOTEBOOKS = {"01_smile_and_lineshape.ipynb": NB01, "02_real_emit_l2a.ipynb": NB02}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("only", nargs="*")
    args = ap.parse_args()
    for name, cells in NOTEBOOKS.items():
        if args.only and not any(o in name for o in args.only):
            continue
        nb = nbf.v4.new_notebook(cells=cells)
        nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
        path = HERE / name
        if args.execute:
            from nbclient import NotebookClient
            NotebookClient(nb, timeout=1800, resources={"metadata": {"path": str(HERE)}}).execute()
            # drop stderr noise that embeds local paths (e.g. tqdm's IProgress warning)
            home = str(Path.home())
            for c in nb.cells:
                if c.cell_type == "code":
                    c.outputs = [o for o in c.outputs
                                 if not (o.output_type == "stream" and o.name == "stderr" and home in o.text)]
        nbf.write(nb, path)
        print("wrote", path)


if __name__ == "__main__":
    main()
