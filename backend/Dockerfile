# syntax=docker/dockerfile:1
# One image for migrate, api, worker and scheduler (research R15).
# Netgen 6.2.2608: PyPI wheel on Linux x86-64; source build on Linux arm64 (R8, #99, #128).
# An emulated amd64 container on Apple silicon is not supported: import netgen hangs.

FROM python:3.13-slim AS netgen-build
ARG TARGETARCH
ARG NETGEN_TAG=v6.2.2608
ARG NETGEN_COMMIT=96e5682f6ea43ba77ba3bb2ae4bb4bd1791f506e
# GCC on arm64 refuses implicit NEON conversions in Netgen's simd_arm64.hpp (#99).
ARG NETGEN_CXX_FLAGS=-flax-vector-conversions
RUN if [ "$TARGETARCH" = "arm64" ]; then \
      apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake git ca-certificates zlib1g-dev \
        libocct-foundation-dev libocct-modeling-data-dev libocct-modeling-algorithms-dev \
        libocct-data-exchange-dev libocct-ocaf-dev libfontconfig-dev libtbb-dev \
      && rm -rf /var/lib/apt/lists/* \
      && git clone --depth 1 --branch "$NETGEN_TAG" https://github.com/NGSolve/netgen /src \
      && test "$(git -C /src rev-parse HEAD)" = "$NETGEN_COMMIT" \
      && git -C /src submodule update --init --depth 1 external_dependencies/pybind11 \
      && cmake -S /src -B /build \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="$NETGEN_CXX_FLAGS" \
        -DCMAKE_INSTALL_PREFIX=/opt/netgen \
        -DUSE_SUPERBUILD=OFF -DUSE_GUI=OFF -DUSE_MPI=OFF -DUSE_NATIVE_ARCH=OFF \
        -DUSE_PYTHON=ON -DUSE_OCC=ON -DUSE_JPEG=OFF -DUSE_MPEG=OFF -DUSE_CGNS=OFF \
        -DBUILD_STUB_FILES=OFF -DENABLE_UNIT_TESTS=OFF \
        -DNG_INSTALL_DIR_PYTHON=lib/python \
        -DPython3_EXECUTABLE=/usr/local/bin/python \
      && cmake --build /build -j "$(nproc)" \
      && cmake --install /build; \
    else \
      mkdir -p /opt/netgen; \
    fi

FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
COPY --from=netgen-build /opt/netgen /opt/netgen

FROM python:3.13-slim AS runtime
ARG TARGETARCH
# libgl1: the CAD kernel wheel (cadquery-ocp, ADR-007) links against libGL.so.1 on import.
# Linux arm64 Netgen is built against Debian OCCT 7.8.1 (the wheel's netgen-occt version).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 \
    && if [ "$TARGETARCH" = "arm64" ]; then \
         apt-get install -y --no-install-recommends \
           libocct-foundation-7.8 libocct-modeling-data-7.8 libocct-modeling-algorithms-7.8 \
           libocct-data-exchange-7.8 libocct-ocaf-7.8 zlib1g libtbb12; \
       fi \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 1000 app \
    && mkdir /data && chown app:app /data
WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /opt/netgen /opt/netgen
COPY --chown=app:app src ./src
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app alembic.ini ./
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 \
    PYTHONPATH="/opt/netgen/lib/python" LD_LIBRARY_PATH="/opt/netgen/lib"
USER app
EXPOSE 8000
CMD ["uvicorn", "febio_platform.app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers"]
