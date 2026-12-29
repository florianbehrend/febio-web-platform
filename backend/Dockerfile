# syntax=docker/dockerfile:1
# One image for migrate, api, worker, scheduler and solver-worker (research R15; ADR-015).
# Netgen 6.2.2608: PyPI wheel on Linux x86-64; source build on Linux arm64 (R8, #99, #128).
# An emulated amd64 container on Apple silicon is not supported: import netgen hangs.

# FEBio 4.13 from a pinned commit, without Intel MKL (Skyline solver only; ADR-015, spec 008
# research R1). Placed first so the layer cache keeps it while Python dependencies change.
FROM python:3.13-slim AS febio-build
ARG FEBIO_TAG=v4.13
ARG FEBIO_COMMIT=32ae206ff4881dfb54f62296cd1558e58ed9fcc6
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential cmake git ca-certificates zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*
# REQ-SR-002: the build fails unless the tag still points at the pinned commit.
RUN git clone --depth 1 --branch "${FEBIO_TAG}" https://github.com/febiosoftware/FEBio.git /src \
    && test "$(git -C /src rev-parse HEAD)" = "${FEBIO_COMMIT}"
WORKDIR /src
# GCC 14 (Debian trixie) no longer pulls in <algorithm> transitively; FEBio 4.13 relies on it
# in febcode/types.cpp, so it is force-included instead of patching the source.
RUN cmake . -B cmbuild \
       -DCMAKE_BUILD_TYPE=Release \
       "-DCMAKE_CXX_FLAGS=-include algorithm -include cstdint" \
       -DUSE_MKL=OFF -DUSE_HYPRE=OFF -DUSE_MMG=OFF -DUSE_LEVMAR=OFF \
       -DUSE_NLOPT=OFF -DUSE_FFTW=OFF -DUSE_ZLIB=ON \
       -DCMAKE_EXE_LINKER_FLAGS=-fopenmp -DCMAKE_SHARED_LINKER_FLAGS=-fopenmp \
    && cmake --build cmbuild -j"$(nproc)"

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
# libgomp1: OpenMP runtime of FEBio (ADR-015). zlib1g is already in the base image.
# Linux arm64 Netgen is built against Debian OCCT 7.8.1 (the wheel's netgen-occt version).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libgomp1 \
    && if [ "$TARGETARCH" = "arm64" ]; then \
         apt-get install -y --no-install-recommends \
           libocct-foundation-7.8 libocct-modeling-data-7.8 libocct-modeling-algorithms-7.8 \
           libocct-data-exchange-7.8 libocct-ocaf-7.8 zlib1g libtbb12; \
       fi \
    && rm -rf /var/lib/apt/lists/*
# FEBio with its licence (REQ-SR-003); VERSION is read by the solver worker's startup check
# (REQ-SR-054). libgomp1 and zlib1g licences: /usr/share/doc/<package>/copyright.
ARG FEBIO_VERSION=4.13.0
COPY --from=febio-build /src/cmbuild/bin/ /opt/febio/bin/
COPY --from=febio-build /src/cmbuild/lib/ /opt/febio/lib/
COPY --from=febio-build /src/LICENSE /opt/febio/LICENSE
RUN echo "${FEBIO_VERSION}" > /opt/febio/VERSION
RUN useradd --create-home --uid 1000 app \
    && mkdir /data && chown app:app /data
WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /opt/netgen /opt/netgen
COPY --chown=app:app src ./src
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app alembic.ini ./
# LD_LIBRARY_PATH holds only Netgen's libraries (ADR-013). The solver adapter sets it to
# /opt/febio/lib for FEBio alone, so the API and the CAD kernel never load FEBio's libraries
# (REQ-SR-077).
ENV PATH="/app/.venv/bin:/opt/febio/bin:$PATH" PYTHONUNBUFFERED=1 \
    PYTHONPATH="/opt/netgen/lib/python" LD_LIBRARY_PATH="/opt/netgen/lib"
USER app
EXPOSE 8000
CMD ["uvicorn", "febio_platform.app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers"]
