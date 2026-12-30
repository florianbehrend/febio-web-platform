# Throwaway FEBio image for solver spike 3 (#122): FEBio 4.13 with the SuperLU_MT linear
# solver next to Skyline. Not part of the product stack (that image is backend/Dockerfile).
#
# Build:  docker build -t febio-spike:4.13-slu spikes/122-linear-solver/docker
# Run:    docker run --rm -v "$PWD:/work" febio-spike:4.13-slu -i model.feb -cnf superlu.xml
#
# Same base and FEBio options as spikes/021-oring-febio/docker/Dockerfile, so the two images
# differ only in the linear solver. Licences: FEBio MIT, SuperLU_MT BSD-3-Clause (LBNL); its
# bundled CBLAS is the reference BLAS (public domain style, see the SuperLU_MT licence file).

FROM ubuntu:24.04 AS build
ARG FEBIO_TAG=v4.13
ARG FEBIO_COMMIT=32ae206ff4881dfb54f62296cd1558e58ed9fcc6
ARG SUPERLU_MT_TAG=v4.1.0
ARG SUPERLU_MT_COMMIT=f2e50bfcbb7b20ef304c84cf92c038c283019863
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      build-essential cmake git ca-certificates zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*

# SuperLU_MT with OpenMP threads (FEBio's wrapper defines __OPENMP) and its own CBLAS.
RUN git clone --depth 1 --branch "${SUPERLU_MT_TAG}" https://github.com/xiaoyeli/superlu_mt.git /slu \
 && test "$(git -C /slu rev-parse HEAD)" = "${SUPERLU_MT_COMMIT}"
RUN cmake -S /slu -B /slu/build \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/superlu_mt \
      -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
      -DTHREAD_API=OPENMP -DBUILD_SHARED_LIBS=ON -Denable_internal_blaslib=ON \
      -Denable_single=OFF -Denable_complex=OFF -Denable_complex16=OFF \
      -Denable_examples=OFF -Denable_tests=OFF -Denable_fortran=OFF \
 && cmake --build /slu/build -j"$(nproc)" && cmake --install /slu/build

RUN git clone --depth 1 --branch "${FEBIO_TAG}" https://github.com/febiosoftware/FEBio.git /src \
 && test "$(git -C /src rev-parse HEAD)" = "${FEBIO_COMMIT}"
WORKDIR /src
RUN cmake . -B cmbuild \
      -DCMAKE_BUILD_TYPE=Release \
      -DUSE_MKL=OFF -DUSE_HYPRE=OFF -DUSE_MMG=OFF -DUSE_LEVMAR=OFF \
      -DUSE_NLOPT=OFF -DUSE_FFTW=OFF -DUSE_ZLIB=ON \
      -DUSE_SUPERLU_MT=ON \
      -DSUPERLU_MT_INC=/opt/superlu_mt/include/superlu_mt \
      -DSUPERLU_MT_LIB=/opt/superlu_mt/lib/libsuperlu_mt_OPENMP.so \
      -DCMAKE_EXE_LINKER_FLAGS=-fopenmp -DCMAKE_SHARED_LINKER_FLAGS=-fopenmp \
 && cmake --build cmbuild -j"$(nproc)"

FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libgomp1 zlib1g time \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/cmbuild/bin/ /opt/febio/bin/
COPY --from=build /src/cmbuild/lib/ /opt/febio/lib/
COPY --from=build /opt/superlu_mt/lib/ /opt/febio/lib/
COPY --from=build /src/LICENSE /opt/febio/LICENSE
COPY --from=build /slu/License.txt /opt/febio/LICENSE.superlu_mt
ENV PATH="/opt/febio/bin:${PATH}" \
    LD_LIBRARY_PATH="/opt/febio/lib"
WORKDIR /work
ENTRYPOINT ["febio4"]
