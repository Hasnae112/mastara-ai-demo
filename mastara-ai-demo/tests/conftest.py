"""Configuration pytest commune : le dépôt est ajouté au chemin d'import."""

import pytest
import sys


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTARA_LOCAL_DIR", str(tmp_path))
    monkeypatch.setenv("MASTARA_DB", str(tmp_path / "espaces_locaux.sqlite"))
    monkeypatch.setenv("MASTARA_DATA_DIR", str(tmp_path / "data"))

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
