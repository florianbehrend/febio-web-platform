"""Print the OpenAPI description generated with default settings (REQ-BF-003).

With default settings the dev-only dummy endpoint is off, so it is not in the committed
description (REQ-BF-046).

    uv run python -m febio_platform.app.export_openapi > openapi.json

CI regenerates it and fails if the committed ``backend/openapi.json`` differs.
"""

import io
import json
import sys

from pydantic import SecretStr

from febio_platform.app.main import create_app
from febio_platform.core.config import Settings

#: Placeholders only: building the app never connects to the database or broker.
_EXPORT_SETTINGS = Settings(
    database_url=SecretStr("postgresql+psycopg://export:export@localhost/export"),
    broker_url=SecretStr("redis://localhost:6379/0"),
    dummy_jobs_enabled=False,  # the default; set explicitly so the shell env cannot change it
)


def main() -> None:
    schema = create_app(_EXPORT_SETTINGS).openapi()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")  # LF on Windows too, see .gitattributes
    sys.stdout.write(json.dumps(schema, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
