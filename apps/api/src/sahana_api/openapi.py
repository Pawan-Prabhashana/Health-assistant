"""Write the OpenAPI document the web client's types are generated from.

Run with ``python -m sahana_api.openapi ../web/openapi.json``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sahana_api.config import Settings
from sahana_api.main import create_app

if __name__ == "__main__":
    document = create_app(Settings(llm_mode="demo")).openapi()
    Path(sys.argv[1]).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
