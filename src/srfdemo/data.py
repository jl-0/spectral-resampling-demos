"""Finding and opening EMIT L2A reflectance (collection version 002) granules."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import xarray as xr

# Default demo granule: Cuprite, Nevada, 2023-08-04, 0 % cloud cover (CMR).
# Cuprite is a classic mineral-mapping site (alunite, kaolinite, buddingtonite,
# calcite), so its 2.1-2.4 um absorption features make lineshape effects visible.
DEFAULT_GRANULE = "EMIT_L2A_RFL_002_20230804T191650"
SHORT_NAME = "EMITL2ARFL"
VERSION = "002"

_REPO = Path(__file__).resolve().parents[2]
# repo checkout (editable install): <repo>/data; pip-installed (e.g. Colab): ./data
DATA_DIR = _REPO / "data" if (_REPO / "pyproject.toml").exists() else Path.cwd() / "data"


def granule_url(granule_ur: str = DEFAULT_GRANULE) -> str:
    """HTTPS URL of the reflectance NetCDF for a V002 L2A granule."""
    return (
        "https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/"
        f"{SHORT_NAME}.{VERSION}/{granule_ur}/{granule_ur}.nc"
    )


def search(bbox=None, temporal=("2023-01-01", "2023-12-31"), max_cloud=10, count=20):
    """Search CMR for 2023 V002 L2A reflectance granules (no login needed)."""
    import earthaccess

    kwargs = dict(short_name=SHORT_NAME, version=VERSION, temporal=temporal,
                  cloud_cover=(0, max_cloud), count=count)
    if bbox is not None:
        kwargs["bounding_box"] = tuple(bbox)
    return earthaccess.search_data(**kwargs)


def fetch(granule_ur: str = DEFAULT_GRANULE, data_dir: Path | str = DATA_DIR) -> Path:
    """Download one reflectance NetCDF (~1.8 GB) unless it is already present.

    Needs an Earthdata Login: ~/.netrc, EARTHDATA_USERNAME/PASSWORD env vars,
    or an interactive prompt (earthaccess tries them in that order).
    """
    import earthaccess

    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    target = data_dir / f"{granule_ur}.nc"
    if target.exists() and target.stat().st_size > 0:
        return target
    earthaccess.login(strategy="all")
    earthaccess.download([granule_url(granule_ur)], local_path=str(data_dir))
    return target


def open_l2a(path: Path | str) -> xr.Dataset:
    """Open an L2A RFL NetCDF as one Dataset in sensor (downtrack x crosstrack) geometry.

    Merges the root group (reflectance), ``sensor_band_parameters``
    (wavelengths, fwhm, good_wavelengths) and ``location`` (glt_x, glt_y, lat,
    lon, elev). Fill values (-9999) become NaN.
    """
    root = xr.open_dataset(path, engine="h5netcdf")
    bands = xr.open_dataset(path, engine="h5netcdf", group="sensor_band_parameters")
    loc = xr.open_dataset(path, engine="h5netcdf", group="location")
    ds = xr.merge([root, bands, loc], compat="override", combine_attrs="override")
    ds["reflectance"] = ds["reflectance"].where(ds["reflectance"] != -9999)
    return ds


def ortho(ds: xr.Dataset, var: str = "reflectance") -> tuple[np.ndarray, tuple]:
    """Project a sensor-geometry variable to the map grid with the granule's GLT.

    Returns ``(array[y, x, ...], geotransform)``. The GLT stores 1-based
    (crosstrack, downtrack) indices of the source pixel for every output
    pixel; 0 means no data. Keeping the GLT's ``glt_x`` band alongside the
    output is what preserves each pixel's original detector column.
    """
    glt_x = ds["glt_x"].values.astype(np.int64)
    glt_y = ds["glt_y"].values.astype(np.int64)
    valid = (glt_x > 0) & (glt_y > 0)
    src = ds[var].values
    out = np.full(glt_x.shape + src.shape[2:], np.nan, dtype=np.float32)
    out[valid] = src[glt_y[valid] - 1, glt_x[valid] - 1]
    return out, tuple(ds.attrs["geotransform"])


def column_map(ds: xr.Dataset) -> np.ndarray:
    """Map-grid array of the 0-based crosstrack sample each pixel came from (-1 = none).

    Note: this is the *product* crosstrack index (0..1241 for EMIT). The
    physical focal-plane column (0..1279, the index used by the L1B
    calibration files) differs by the L1B subframe offset/orientation, which
    must come from the instrument calibration, not the L2A product.
    """
    glt_x = ds["glt_x"].values.astype(np.int64)
    return np.where(glt_x > 0, glt_x - 1, -1)


def ortho_crop(ds: xr.Dataset, bbox, var: str = "reflectance"):
    """Orthorectify only the map-grid window covering ``bbox`` (lon/lat).

    Returns ``(cube[y, x, band], geotransform, columns[y, x])`` where
    ``columns`` is the crosstrack sample of each output pixel (-1 = no data).
    Reads just the source pixels the window needs.
    """
    gt = [float(v) for v in ds.attrs["geotransform"]]
    west, south, east, north = bbox
    c0 = int(np.floor((west - gt[0]) / gt[1]))
    c1 = int(np.ceil((east - gt[0]) / gt[1]))
    r0 = int(np.floor((north - gt[3]) / gt[5]))
    r1 = int(np.ceil((south - gt[3]) / gt[5]))
    ny, nx = ds.sizes["ortho_y"], ds.sizes["ortho_x"]
    r0, r1, c0, c1 = max(r0, 0), min(r1, ny), max(c0, 0), min(c1, nx)
    gx = ds["glt_x"].values[r0:r1, c0:c1].astype(np.int64)
    gy = ds["glt_y"].values[r0:r1, c0:c1].astype(np.int64)
    valid = (gx > 0) & (gy > 0)
    ys, xs = gy[valid] - 1, gx[valid] - 1
    y_lo, y_hi, x_lo, x_hi = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    block = ds[var].isel(downtrack=slice(y_lo, y_hi), crosstrack=slice(x_lo, x_hi)).values
    out = np.full(gx.shape + block.shape[2:], np.nan, dtype=np.float32)
    out[valid] = block[ys - y_lo, xs - x_lo]
    columns = np.where(valid, gx - 1, -1)
    crop_gt = (gt[0] + c0 * gt[1], gt[1], 0.0, gt[3] + r0 * gt[5], 0.0, gt[5])
    return out, crop_gt, columns


def write_spectral_geotiff(path, cube, geotransform, wavelengths_nm, fwhm_nm,
                           band_names=None, crs="EPSG:4326", nodata=np.nan):
    """Write a (y, x, band) cube as a GeoTIFF that QGIS/EnMAP-Box see as spectral.

    Per-band centre wavelength and FWHM go in GDAL's standard ``IMAGERY``
    metadata domain (``CENTRAL_WAVELENGTH_UM`` / ``FWHM_UM``, GDAL >= 3.10),
    plus the ENVI-style ``wavelength``/``fwhm`` keys older tools read.
    """
    import rasterio
    from rasterio.transform import Affine

    cube = np.asarray(cube, dtype=np.float32)
    h, w, n = cube.shape
    transform = Affine.from_gdal(*geotransform)
    with rasterio.open(path, "w", driver="GTiff", height=h, width=w, count=n,
                       dtype="float32", crs=crs, transform=transform, nodata=nodata,
                       compress="deflate", predictor=3, tiled=True, interleave="pixel") as dst:
        dst.write(np.moveaxis(cube, -1, 0))
        dst.update_tags(wavelength_units="Nanometers")
        for i in range(n):
            b = i + 1
            name = band_names[i] if band_names else f"{wavelengths_nm[i]:.2f} nm"
            dst.set_band_description(b, name)
            dst.update_tags(b, ns="IMAGERY",
                            CENTRAL_WAVELENGTH_UM=f"{wavelengths_nm[i] / 1000:.6f}",
                            FWHM_UM=f"{fwhm_nm[i] / 1000:.6f}")
            dst.update_tags(b, wavelength=f"{wavelengths_nm[i]:.4f}",
                            wavelength_units="Nanometers", fwhm=f"{fwhm_nm[i]:.4f}")
    return path
