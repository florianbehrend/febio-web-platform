"""Netgen packaging: wheel on Linux x86-64, source build on Linux arm64 (T001, R8, #99)."""

import tomllib

from tests.conftest import BACKEND_DIR

MARKER = "sys_platform != 'linux' or platform_machine != 'aarch64'"
REPO_ROOT = BACKEND_DIR.parent


def test_t001_netgen_mesher_has_linux_arm64_platform_marker() -> None:
    config = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = config["project"]["dependencies"]
    matching = [dep for dep in deps if dep.startswith("netgen-mesher")]
    assert matching, "netgen-mesher must stay pinned"
    assert any(MARKER in dep and "6.2.2608" in dep for dep in matching)


def test_t001_dockerfile_builds_netgen_from_source_on_arm64() -> None:
    dockerfile = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "TARGETARCH" in dockerfile
    assert "v6.2.2608" in dockerfile
    assert "96e5682f6ea43ba77ba3bb2ae4bb4bd1791f506e" in dockerfile
    assert "NGSolve/netgen" in dockerfile


def test_t001_packaging_docs_do_not_recommend_emulated_amd64() -> None:
    packaging = (BACKEND_DIR / "PACKAGING.md").read_text(encoding="utf-8")
    compose = (REPO_ROOT / "compose.yaml").read_text(encoding="utf-8")
    for text in (packaging, compose):
        lowered = text.lower()
        assert "emulated" in lowered or "apple silicon" in lowered
        assert "blocked until #99" not in lowered
        assert "must target `linux/amd64`" not in lowered
        assert "linux arm64 is blocked" not in lowered


def test_t001_lockfile_records_the_netgen_marker() -> None:
    lock = (BACKEND_DIR / "uv.lock").read_text(encoding="utf-8")
    assert "netgen-mesher" in lock
    assert "platform_machine != 'aarch64'" in lock or 'platform_machine != "aarch64"' in lock
