# Throwaway FEBio image for solver spike 1 (#21). Not part of the product stack;
# the production image is decided in #43.
#
# Build:  docker build -t febio-spike:4.13 spikes/021-oring-febio/docker
# Run:    docker run --rm -v "$PWD/spikes/021-oring-febio/model:/work" febio-spike:4.13 -i model.feb
#
# Built from source without Intel MKL, so FEBio uses the Skyline linear solver
# (no Pardiso). Everything in this image is MIT (FEBio) or Ubuntu packages.

FROM ubuntu:24.04 AS build
ARG FEBIO_TAG=v4.13
ARG FEBIO_COMMIT=32ae206ff4881dfb54f62296cd1558e58ed9fcc6
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      build-essential cmake git ca-certificates zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch "${FEBIO_TAG}" https://github.com/febiosoftware/FEBio.git /src \
 && test "$(git -C /src rev-parse HEAD)" = "${FEBIO_COMMIT}"
WORKDIR /src
RUN cmake . -B cmbuild \
      -DCMAKE_BUILD_TYPE=Release \
      -DUSE_MKL=OFF -DUSE_HYPRE=OFF -DUSE_MMG=OFF -DUSE_LEVMAR=OFF \
      -DUSE_NLOPT=OFF -DUSE_FFTW=OFF -DUSE_ZLIB=ON \
      -DCMAKE_EXE_LINKER_FLAGS=-fopenmp -DCMAKE_SHARED_LINKER_FLAGS=-fopenmp \
 && cmake --build cmbuild -j"$(nproc)"

FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libgomp1 zlib1g \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/cmbuild/bin/ /opt/febio/bin/
COPY --from=build /src/cmbuild/lib/ /opt/febio/lib/
COPY --from=build /src/LICENSE /opt/febio/LICENSE
ENV PATH="/opt/febio/bin:${PATH}" \
    LD_LIBRARY_PATH="/opt/febio/lib"
WORKDIR /work
ENTRYPOINT ["febio4"]
