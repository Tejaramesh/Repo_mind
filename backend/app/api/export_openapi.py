"""Print the OpenAPI schema as JSON for the frontend type-generation check (T048)."""

import json
import os
import sys

# Schema generation needs no secrets. Set placeholders so settings load without a real environment.
os.environ.setdefault("APP_ENV", "development")


def main() -> int:
    from app.main import create_app

    schema = create_app().openapi()
    json.dump(schema, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
