"""The default ASGI app must leave storage untouched until it is used."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def test_importing_api_does_not_create_a_database(tmp_path: Path) -> None:
    data_dir = tmp_path / "study-data"
    env = {**os.environ, "DATA_DIR": str(data_dir), "PYTHONPATH": str(ROOT / "backend")}
    probe = """
from pathlib import Path
import os
from fastapi.testclient import TestClient
from app.api import app, create_app, ChatRequest

data_dir = Path(os.environ["DATA_DIR"])
assert not data_dir.exists(), "import created the data directory"
assert callable(create_app) and ChatRequest.__name__ == "ChatRequest"
with TestClient(app, base_url="http://127.0.0.1:8765") as client:
    assert client.get("/api/health").status_code == 200
assert (data_dir / "app.db").exists(), "first ASGI use did not initialize storage"
"""
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (data_dir / "app.db").is_file()
