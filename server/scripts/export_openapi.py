"""Write the API description that the client's types are generated from.

uv run python -m scripts.export_openapi
"""

import json
from pathlib import Path

from app.main import create_app

TARGET = Path(__file__).parents[2] / "client" / "openapi.json"

if __name__ == "__main__":
    text = json.dumps(create_app().openapi(), indent=2, ensure_ascii=False)
    TARGET.write_text(text + "\n", encoding="utf-8", newline="\n")
