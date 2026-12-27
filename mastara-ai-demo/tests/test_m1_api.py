"""Tests de l'API FastAPI de M1 (client HTTP de test, vrais PDF)."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.extractor as extractor
from backend.main import app

FIXTURES = Path(__file__).parent / "fixtures" / "m1"
PDF = (FIXTURES / "fiche_certificat_residence.pdf").read_bytes()

client = TestClient(app)


@pytest.fixture(autouse=True)
def authorized(tmp_path_factory, isolated_storage):
    from backend import accounts
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("MASTARA_DB", str(tmp_path_factory.mktemp("api") / "test.db"))
        accounts._create("admin@example.org", "fictif-pour-tests", "Test", "admin")
        client.headers["Authorization"] = "Bearer " + accounts.login("admin@example.org", "fictif-pour-tests")
        yield
        client.headers.pop("Authorization")


def upload(name, content, field="file"):
    return {field: (name, io.BytesIO(content), "application/pdf")}


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["model"] == extractor.OLLAMA_MODEL


def test_extract_text_from_real_pdf():
    response = client.post("/extract-text", files=upload("fiche.pdf", PDF))

    body = response.json()
    assert response.status_code == 200
    assert body["extraction_method"] == "native"
    assert body["pages_processed"] == 2
    assert "Pièces à fournir" in body["text"]


def test_extract_text_rejects_non_pdf():
    response = client.post("/extract-text", files=upload("notes.txt", b"texte"))

    assert response.status_code == 400


def test_extract_rejects_non_pdf():
    response = client.post("/extract", files=upload("notes.txt", b"texte"))

    assert response.status_code == 400
    assert "only PDF" in response.json()["detail"]


def test_extract_reports_unreachable_llm(monkeypatch):
    # Port fermé : le comportement réel quand Ollama n'est pas lancé.
    monkeypatch.setattr(extractor, "OLLAMA_HOST", "http://127.0.0.1:9")

    response = client.post("/extract", files=upload("fiche.pdf", PDF))

    assert response.status_code == 500
    assert "Extraction failed" in response.json()["detail"]


def test_batch_is_limited_to_20_files():
    files = [("files", (f"f{i}.pdf", io.BytesIO(PDF), "application/pdf")) for i in range(21)]

    assert client.post("/extract-batch", files=files).status_code == 400


def test_batch_reports_each_failure(monkeypatch):
    monkeypatch.setattr(extractor, "OLLAMA_HOST", "http://127.0.0.1:9")
    files = [
        ("files", ("a.pdf", io.BytesIO(PDF), "application/pdf")),
        ("files", ("b.txt", io.BytesIO(b"x"), "text/plain")),
    ]

    body = client.post("/extract-batch", files=files).json()

    assert body["total_files"] == 2 and body["failed"] == 2 and body["successful"] == 0


# ---------- Test réel avec Ollama (ignoré si Ollama n'est pas lancé) ----------

def _ollama_ready():
    try:
        import ollama
        models = ollama.Client(host=extractor.OLLAMA_HOST, timeout=2).list()
        names = [getattr(m, "model", "") for m in models.models]
        return any(n.split(":")[0] == extractor.OLLAMA_MODEL.split(":")[0] for n in names)
    except Exception:
        return False


@pytest.mark.skipif(not _ollama_ready(), reason="Ollama ou son modèle indisponible")
def test_real_llm_extraction_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTARA_DATA_DIR", str(tmp_path))

    response = client.post("/extract", files=upload("fiche_certificat_residence.pdf", PDF))

    body = response.json()
    assert response.status_code == 200 and body["success"]
    assert body["validation"]["total"] == len(body["extraction"]["procedures"])
