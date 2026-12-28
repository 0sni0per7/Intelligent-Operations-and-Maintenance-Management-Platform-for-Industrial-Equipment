import json
import os
import secrets
import sys
from pathlib import Path


def configure_generation_environment() -> None:
    os.environ.setdefault("PROJECT_NAME", "Industrial Equipment O&M Platform")
    os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe(48))
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:generation-only@127.0.0.1:5432/app",
    )
    os.environ.setdefault("FIRST_SUPERUSER", "openapi-generation@example.com")
    os.environ.setdefault("FIRST_SUPERUSER_PASSWORD", secrets.token_urlsafe(24))
    os.environ.setdefault("EMAILS_FROM_EMAIL", "openapi-generation@example.com")


def main() -> None:
    configure_generation_environment()
    backend_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend_dir))
    from app.api.openapi import create_openapi_app

    spec = json.dumps(create_openapi_app().openapi(), ensure_ascii=False)
    sys.stdout.write(spec)


if __name__ == "__main__":
    main()
