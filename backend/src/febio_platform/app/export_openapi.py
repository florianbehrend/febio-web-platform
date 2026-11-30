"""Print the OpenAPI description generated with default settings (REQ-BF-003).

    uv run python -m febio_platform.app.export_openapi > openapi.json

CI regenerates it and fails if the committed ``backend/openapi.json`` differs.
"""

import json
import sys

from pydantic import SecretStr

from febio_platform.app.main import create_app
from febio_platform.core.config import Settings

#: Placeholders only: building the app never connects to the database or broker.
_EXPORT_SETTINGS = Settings(
    database_url=SecretStr("postgresql+psycopg://export:export@localhost/export"),
    broker_url=SecretStr("redis://localhost:6379/0"),
    dummy_jobs_enabled=True,  # the committed description always includes the dummy endpoint
)


def main() -> None:
    schema = create_app(_EXPORT_SETTINGS).openapi()
    sys.stdout.write(json.dumps(schema, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
