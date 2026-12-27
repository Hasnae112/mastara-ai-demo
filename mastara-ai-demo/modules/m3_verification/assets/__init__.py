"""Identité visuelle (SVG originaux), chargée depuis le disque : aucun accès réseau."""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def svg_data_uri(name: str) -> str:
    data = base64.b64encode((FOLDER / name).read_bytes()).decode()
    return f"data:image/svg+xml;base64,{data}"
