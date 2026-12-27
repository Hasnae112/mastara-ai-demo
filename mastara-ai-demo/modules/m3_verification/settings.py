"""Réglages de déploiement : mode d'exécution et limites de ressources.

- mode `local` : modèles Ollama de la machine, catalogue complet s'il est présent ;
- mode `cloud` : aucun modèle génératif, limites de mémoire réduites.

MASTARA_MODE vaut `auto` (par défaut), `local` ou `cloud`. En automatique, seul
l'environnement de Streamlit Community Cloud active le mode cloud.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
FONTS = DATA / "fonts"


@lru_cache(maxsize=1)
def _env_file() -> dict[str, str]:
    """Réglages facultatifs du fichier .env (clés MASTARA_ seulement)."""
    values = {}
    try:
        lines = (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    for line in lines:
        key, separator, value = line.strip().partition("=")
        if separator and key.strip().startswith("MASTARA_"):
            values[key.strip()] = value.strip().strip("\"'")
    return values


def setting(name: str, default: str = "") -> str:
    return os.environ.get(name) or _env_file().get(name) or default


def _on_streamlit_cloud() -> bool:
    return ROOT.as_posix().startswith("/mount/src/")


def is_cloud() -> bool:
    mode = setting("MASTARA_MODE", "auto").strip().lower()
    return mode == "cloud" or (mode != "local" and _on_streamlit_cloud())


def links_only() -> bool:
    """MASTARA_CATALOGUE=liens : remplace les fiches détaillées par des liens officiels."""
    return setting("MASTARA_CATALOGUE", "complet").strip().lower() == "liens"


def max_files() -> int:
    """Les fichiers restent en mémoire : moins nombreux sur un serveur partagé."""
    return 8 if is_cloud() else 25


def limit_megabytes(reader_limit: int) -> int:
    return min(reader_limit, 5) if is_cloud() else reader_limit
