# Backend packaging notes (mesh generation)

## Architecture — issue #99

`netgen-mesher==6.2.2608` (ADR-013) provides wheels for **Linux x86-64**, Windows amd64 and
macOS arm64. There is **no Linux arm64 wheel**.

- **Linux x86-64** (CI, staging): install the PyPI wheel via `uv sync`.
- **Linux arm64** (Apple-silicon laptops, native containers): the dependency uses the
  platform marker `sys_platform != "linux" or platform_machine != "aarch64"`, so `uv sync`
  does not look for a missing wheel. The backend Dockerfile then builds the same Netgen
  version from source in a stage chosen by `TARGETARCH`.
- **Emulated amd64 on Apple silicon is not supported.** The #99 spike found that
  `import netgen` hangs in that setup.

Do not recommend building or running the backend as emulated `linux/amd64` on Apple silicon.

## Licence (LGPL-2.1)

Distributing Docker images that include `netgen-mesher` / `netgen-occt` requires shipping
the LGPL-2.1 text and offering corresponding source as described in ADR-013. The FEBio
runtime is separate and is not pulled in by the mesher.

## Dual OCCT — issue #101

`cadquery-ocp` (geometry) and `netgen-occt` (mesher) both ship Open CASCADE builds. The
#99 / #128 spikes ran both in one process on Linux x86-64 (wheel) and Linux arm64 (source
build). Confirm the pair again in the built backend image. If they ever clash, research R8
allows a mesh worker image with Netgen that reads BREP files already written under
`STORAGE_DIR`, without importing OCP in that process.
