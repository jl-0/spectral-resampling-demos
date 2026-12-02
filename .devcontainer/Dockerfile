# QGIS 4.4 + EnMAP-Box (jl-0 fork) + spectral-resampling demos.
# Multi-arch: builds natively on linux/amd64 (Codespaces) and linux/arm64 (Apple Silicon).
FROM mcr.microsoft.com/devcontainers/base:ubuntu-24.04

ARG MAMBA_VERSION=2.3.3
ENV MAMBA_ROOT_PREFIX=/opt/conda \
    PATH=/opt/conda/envs/demo/bin:/opt/conda/bin:$PATH \
    PYQTGRAPH_QT_LIB=PyQt6

# micromamba static binary for the container's architecture
RUN set -eux; \
    arch="$(uname -m)"; case "$arch" in x86_64) a=linux-64;; aarch64) a=linux-aarch64;; *) echo "unsupported $arch"; exit 1;; esac; \
    curl -fsSL "https://github.com/mamba-org/micromamba-releases/releases/download/${MAMBA_VERSION}-0/micromamba-${a}" -o /usr/local/bin/micromamba; \
    chmod +x /usr/local/bin/micromamba

# Libraries Qt needs to draw on the desktop-lite X display, plus fonts.
RUN apt-get update && export DEBIAN_FRONTEND=noninteractive && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
        libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libdbus-1-3 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY environment.yml /tmp/environment.yml
RUN micromamba create -y -f /tmp/environment.yml && micromamba clean -afy \
    && chown -R vscode:vscode /opt/conda

# What `micromamba activate demo` would set, baked in so every process (VS Code, qgis_process,
# non-login shells) sees the QGIS Python bindings, Qt plugins and GDAL/PROJ data.
ENV CONDA_PREFIX=/opt/conda/envs/demo \
    PYTHONPATH=/opt/conda/envs/demo/share/qgis/python/plugins:/opt/conda/envs/demo/share/qgis/python \
    QT_PLUGIN_PATH=/opt/conda/envs/demo/plugins \
    QGIS_PREFIX_PATH=/opt/conda/envs/demo \
    GDAL_DATA=/opt/conda/envs/demo/share/gdal \
    GDAL_DRIVER_PATH=/opt/conda/envs/demo/lib/gdalplugins \
    PROJ_DATA=/opt/conda/envs/demo/share/proj
RUN echo 'export PATH=/opt/conda/envs/demo/bin:$PATH' >> /etc/bash.bashrc
