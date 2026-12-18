# Backend packaging notes (mesh generation)

## Architecture (amd64) — issue #99

`netgen-mesher==6.2.2608` (ADR-013) provides wheels for **Linux x86-64**, Windows amd64 and
macOS arm64. There is **no Linux arm64 wheel**. Backend and worker images used for mesh
generation must target `linux/amd64` until #99 is resolved (separate mesher image, Debian
`python3-netgen`, or another packaging path).

Do not claim arm64 support for the mesh feature in docs or release notes.

## Licence (LGPL-2.1)

Distributing Docker images that include `netgen-mesher` / `netgen-occt` requires shipping
the LGPL-2.1 text and offering corresponding source as described in ADR-013. The FEBio
runtime is separate and is not pulled in by the mesher.

## Dual OCCT — issue #101

`cadquery-ocp` (geometry) and `netgen-occt` (mesher) both ship Open CASCADE builds. Before
merging mesh generation to production images, confirm both import in the same Linux amd64
container. If they clash, follow research R8: a mesh worker image with Netgen that reads
BREP files already written under `STORAGE_DIR`, without importing OCP in that process.
