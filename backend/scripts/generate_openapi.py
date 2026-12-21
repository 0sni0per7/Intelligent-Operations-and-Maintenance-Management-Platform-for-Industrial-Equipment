import json
import sys

from app.api.openapi import create_openapi_app


def main() -> None:
    spec = json.dumps(create_openapi_app().openapi(), ensure_ascii=False)
    sys.stdout.write(spec)


if __name__ == "__main__":
    main()
