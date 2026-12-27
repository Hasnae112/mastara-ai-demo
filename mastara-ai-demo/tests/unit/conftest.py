import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.m3_verification.catalog import load_demo  # noqa: E402


@pytest.fixture
def today() -> date:
    return date(2026, 12, 19)


@pytest.fixture
def procedures() -> dict:
    return {p.procedure_id: p for p in load_demo().procedures}


@pytest.fixture
def tax(procedures):
    """Attestation de non-imposition TH/TSC, exemple adapté."""
    return procedures["DEMO_TH_TSC"]


@pytest.fixture(autouse=True)
def local_mode(monkeypatch):
    """Les tests ne dépendent pas d'un .env personnel ; test_cloud.py active le mode cloud."""
    monkeypatch.setenv("MASTARA_MODE", "local")


@pytest.fixture(autouse=True)
def without_ocr(monkeypatch):
    """Les tests historiques portent sur la lecture PDF ; test_ocr.py réactive l'OCR."""
    monkeypatch.setenv("MASTARA_M3_OCR", "0")


@pytest.fixture(autouse=True)
def without_llm(monkeypatch, tmp_path):
    """Aucun test ordinaire ne dépend d'un modèle ; l'évaluation réelle est dans m3_ai_eval."""
    from modules.m3_verification.ai.llm_provider import local_llm
    monkeypatch.setenv("MASTARA_LLM", "0")
    monkeypatch.setenv("MASTARA_M3_INDEX", str(tmp_path / "index"))
    local_llm().status(refresh=True)
