"""US6 no secrets in the repository (REQ-BF-064)."""

import re
import shutil
import subprocess

import pytest

from febio_platform.core.config import Settings
from tests.conftest import REPO_ROOT

ENV_EXAMPLE = REPO_ROOT / ".env.example"


def _variables() -> dict[str, str]:
    pairs = (
        line.split("=", 1)
        for line in ENV_EXAMPLE.read_text().splitlines()
        if line and not line.startswith("#")
    )
    return {k.strip(): v.strip() for k, v in pairs}


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_req_bf_064_dotenv_is_git_ignored() -> None:
    result = subprocess.run(
        ["git", "check-ignore", "-q", ".env"], cwd=REPO_ROOT, check=False, capture_output=True
    )
    assert result.returncode == 0


def test_req_bf_064_example_lists_every_setting() -> None:
    names = set(_variables())
    for field in Settings.model_fields:
        assert field.upper() in names, f".env.example is missing {field.upper()}"


def test_req_bf_064_example_contains_only_placeholder_passwords() -> None:
    variables = _variables()
    assert variables["POSTGRES_PASSWORD"].startswith("local-dev-only-")
    for match in re.finditer(r"://[^:/@]+:([^@]+)@", ENV_EXAMPLE.read_text()):
        assert match.group(1).startswith("local-dev-only-")
