"""Export deterministic OpenAPI 3.1 schema to frontend/contracts/openapi.json."""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import REPO_ROOT, Settings  # noqa: E402
from app.factory import create_app  # noqa: E402


def build_openapi_json() -> str:
    """Generate deterministic, formatted OpenAPI JSON without touching local .env."""
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite://",
        secret_key="openapi-export-secret-key",  # noqa: S106
        auto_migrate=False,
    )
    application = create_app(settings)
    schema = application.openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> None:
    """Write OpenAPI schema to frontend/contracts/openapi.json."""
    output_path: Path = REPO_ROOT / "frontend" / "contracts" / "openapi.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(build_openapi_json(), encoding="utf-8")
    print(f"Exported OpenAPI schema to {output_path}")


if __name__ == "__main__":
    main()
