# Spike for issue #99: the mesher on Linux arm64

**Date**: 2026-12-17 · **Time box**: half a day · **Machine**: Apple-silicon laptop, Docker
Desktop 4.48 (Linux arm64 containers; amd64 containers are emulated)

ADR-013 chooses Netgen (`netgen-mesher` 6.2.2608 from PyPI). The wheel exists for Linux
x86-64 only, so the backend image cannot be built on an Apple-silicon laptop once the mesher
is a dependency. Issue #99 lists four ways out. This spike tried three of them and answers
part of the open risk of ADR-013 (two OCCT copies in one process on Linux).

## The check

`check_mesher.py` does what the mesh job will do, in one Python process:

1. build the section of an O-ring with the backend's CAD kernel (`cadquery-ocp`, ADR-007):
   a disc of radius 0.75 mm at r = 8.2 mm (overall sizes only, no partner geometry);
2. write it as a BREP file and load it into Netgen;
3. mesh it with triangles of 0.2 mm, twice the requested 0.1 mm (ADR-013).

With `--no-ocp` the section is made by Netgen itself, so the CAD kernel is not loaded.

## Results

| Variant | Builds | Netgen alone | With the CAD kernel in one process | Mesh |
|---|---|---|---|---|
| A. PyPI wheel, arm64 (`Dockerfile.pypi`) | **no**: "no wheels with a matching platform tag" | – | – | – |
| B. PyPI wheel, amd64 emulated (`Dockerfile.pypi`) | yes, 137 s | **hangs** at `import netgen` | hangs | – |
| C. Debian's `python3-netgen` 6.2.2501, arm64 (`Dockerfile.debian`) | yes, 103 s | works | **fails**: `generic_type: type "gp_Pnt" is already registered!` | 90 triangles, 9 ms |
| D. Netgen 6.2.2608 from source, arm64 (`Dockerfile.source`) | yes, 321 s (compile 195 s) | works | **works** | 90 triangles, 8 ms |

Details:

- **B hangs.** The process stays at 100 % CPU inside the import of `pyngcore` (traceback from
  `faulthandler`); two runs were stopped after 5 and 11 minutes. Not found out: whether Docker
  Desktop used Rosetta or QEMU, and whether the other one behaves differently. So "build for
  amd64 everywhere" (option 1 of the issue) is not something to rely on.
- **C fails with the CAD kernel**, whichever is imported first. Debian's Netgen and
  `cadquery-ocp` are both built with the same generation of pybind11, so they share one
  registry of C++ types, and both register OCCT's types. Without the CAD kernel it works.
- **Why D and the wheel do not clash.** The name of the registry is in the binaries:

  | Binary | pybind11 registry |
  |---|---|
  | `cadquery-ocp` 8.0.1 (arm64 and x86-64) | `__pybind11_internals_v5_gcc_libstdcpp_cxxabi1019__` |
  | Debian `python3-netgen` 6.2.2501 | the same → clash |
  | `netgen-mesher` 6.2.2608 wheel (x86-64) | `__pybind11_internals_v12_system_libstdcpp_gxx_abi_1xxx_use_cxx11_abi_1__` |
  | Netgen 6.2.2608 from source (D) | the same as the wheel → no clash |

  Netgen 6.2.2608 brings its own, newer pybind11. This is read from the files; on x86-64 the
  wheel was **not run** with the CAD kernel, because of the hang in B.
- **D needed two fixes** to build with GCC on arm64: the flag `-flax-vector-conversions`
  (GCC refuses implicit conversions between NEON types in Netgen's `simd_arm64.hpp`; clang on
  macOS accepts them), and the packages `libfontconfig-dev` and `libtbb-dev` for linking
  against Debian's OCCT. The build has no GUI, no MPI and no video libraries.
- **Same mesh.** C and D give the same 90 triangles and 58 nodes for the disc, in 8 to 9 ms.
  (Spike 2 reports 84 triangles, 252 hex8, for the partner's section, which is not an exact
  circle; the two numbers are not comparable.)
- **Size.** D adds about 18 MB for Netgen and about 170 MB for Debian's OCCT 7.8.1 runtime
  packages, close to the wheel (29 MB plus about 140 MB, ADR-013). C installs about 390 MB
  more system packages than D (GUI, video and MPI libraries that `python3-netgen` depends on).
- **OCCT versions.** D links Netgen against Debian's OCCT 7.8.1, the version the wheel brings
  as `netgen-occt`. `cadquery-ocp` keeps its own OCCT 8.0 in the same process, as on macOS in
  spike 2.

## Proposal

1. **x86-64 (CI, staging)**: the wheel from PyPI, as ADR-013 says.
2. **arm64 (Apple-silicon laptops)**: a build stage in the backend Dockerfile that compiles
   the same Netgen version from source (`Dockerfile.source` is the pattern), chosen by
   `TARGETARCH`. In `pyproject.toml` the dependency gets the marker
   `sys_platform != "linux" or platform_machine != "aarch64"`, which leaves out Linux arm64
   only (checked with `packaging`: true for Linux x86-64, macOS arm64 and Windows, false for
   Linux arm64), so `uv sync` does not fail there.
3. Not option 1 (emulation hangs here), not option 3 (cannot share a process with the CAD
   kernel, older version, larger), and not option 2 (a mesher worker for x86-64 only would
   leave arm64 laptops without meshing).

The alternative is the source build on both architectures: one way to install, at the price
of about 3 minutes of compiling on a cold cache in CI. It was not built on x86-64 in this
spike.

## Not done

- The wheel was not run on real x86-64 Linux with the CAD kernel in one process. The first CI
  run of the mesh job (#101) answers it; the registry names above say it should work.
- `Dockerfile.source` was not built for x86-64.
- No model was solved: the check stops at the mesh. Whether the arm64 build gives the same
  mesh as the x86-64 wheel for the reference section is for the reference test (#76).
- The LGPL obligations of ADR-013 are unchanged; a source build makes "naming the exact
  upstream version" simple (tag and commit are in the Dockerfile).

## Files

| File | Purpose |
|---|---|
| `check_mesher.py` | the check, prints one JSON line |
| `Dockerfile.pypi` | variants A and B |
| `Dockerfile.debian` | variant C |
| `Dockerfile.source` | variant D |

```bash
docker build --platform linux/arm64 -f Dockerfile.source -t spike099:source-arm64 .
docker run --rm spike099:source-arm64                              # with the CAD kernel
docker run --rm spike099:source-arm64 python /check_mesher.py --no-ocp
```
