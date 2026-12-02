#!/usr/bin/env bash
# Install the demo package and an EnMAP-Box checkout (default: jl-0 fork branch) as a QGIS plugin.
# Re-runnable. Override ENMAPBOX_REPO / ENMAPBOX_REF to try another fork or branch.
set -euo pipefail

REPO="${ENMAPBOX_REPO:-https://github.com/jl-0/enmap-box.git}"
REF="${ENMAPBOX_REF:-resampling-exact-wavelength-source-fwhm}"
SRC="${ENMAPBOX_SRC:-$HOME/enmap-box}"
PY=/opt/conda/envs/demo/bin/python
export QT_QPA_PLATFORM=offscreen

echo "== demo package"
"$PY" -m pip install -q --no-deps -e .
# existing resampling tools the notebooks use (ISOFIT without torch: see pyproject.toml)
"$PY" -m pip install -q spectral pyspectral ray xxhash numba threadpoolctl
"$PY" -m pip install -q --no-deps isofit

echo "== EnMAP-Box: $REPO @ $REF -> $SRC"
if [ ! -d "$SRC/.git" ]; then
  git clone --filter=blob:none --branch "$REF" --recurse-submodules "$REPO" "$SRC"
else
  # An existing checkout (e.g. bind-mounted from the host for local development) is used as-is.
  # Host-mounted repos have a different owner UID, which git refuses without this.
  git config --global --add safe.directory "$SRC"
  git config --global --add safe.directory "$SRC/enmapbox/qgispluginsupport"
  echo "   using existing checkout: $(git -C "$SRC" rev-parse --abbrev-ref HEAD) @ $(git -C "$SRC" rev-parse --short HEAD)"
  git -C "$SRC" submodule update --init --recursive
fi

echo "== compile resources and build plugin folder (no zip)"
( cd "$SRC" && export PYTHONPATH="$SRC:${PYTHONPATH:-}" \
  && "$PY" scripts/setup_repository.py && "$PY" scripts/create_plugin.py --skip_zip )

PLUGIN_BUILD="$SRC/deploy/enmapboxplugin"
[ -f "$PLUGIN_BUILD/metadata.txt" ] || { echo "plugin build failed: $PLUGIN_BUILD/metadata.txt missing"; exit 1; }

echo "== install into the QGIS profile"
# Default profile of the real QGIS app: ~/.local/share/QGIS/QGIS<major>/profiles/default
QGIS_MAJOR="$("$PY" -c 'from qgis.core import Qgis; print(Qgis.versionInt() // 10000)')"
PLUGINS_DIR="$HOME/.local/share/QGIS/QGIS${QGIS_MAJOR}/profiles/default/python/plugins"
mkdir -p "$PLUGINS_DIR"
ln -sfn "$PLUGIN_BUILD" "$PLUGINS_DIR/enmapboxplugin"
qgis_process plugins enable enmapboxplugin >/dev/null 2>&1 || true

echo "== check"
qgis_process plugins 2>&1 | grep -E "enmapbox|Error" || true
qgis_process help enmapbox:spectralresamplingtoenmap 2>/dev/null | grep -E "exactWavelength|accountForSourceFwhm" \
  && echo "OK: fork's resampling options are available" \
  || { echo "WARNING: fork options not found; is $REF the right branch?"; }
echo "Done. Open http://localhost:6080 (password: vscode), then run: qgis"
