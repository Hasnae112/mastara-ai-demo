"""Tests d'interface Streamlit (AppTest) : pages M1, M2, M3 et application commune."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules.m1_extraction import catalog

ROOT = Path(__file__).resolve().parents[1]

SOURCE = {"filename": "f.pdf", "pages": [1], "excerpt": "Extrait vérifiable."}


def page_script(tmp_path, body):
    path = tmp_path / "page_under_test.py"
    path.write_text(
        f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n"
        "import streamlit as st\nst.set_page_config(layout='wide')\n" + body,
        encoding="utf-8",
    )
    return str(path)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTARA_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


def publish_one():
    return catalog.publish_procedure({
        "id": "PROC_001", "name": "Certificat de résidence", "description": None,
        "organism": None, "prerequisites": [],
        "required_documents": [{
            "id": "carte_identite", "name": "Copie de la CIN", "mandatory": True,
            "validity_days": None, "issued_by_procedure_id": None,
            "issuing_authority": None, "source": SOURCE,
        }],
        "conditions": [], "processing_days": 5, "deadline_days": None,
        "status": "draft", "source": SOURCE,
    })


def test_home_page_loads():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()

    assert not at.exception
    assert any(b.label == "Se connecter" for b in at.button)
    assert any("Connectez-vous" in str(getattr(h, "body", "")) for h in at.get("html"))


def test_m1_page_with_empty_catalog(tmp_path, data_dir):
    at = AppTest.from_file(
        page_script(tmp_path, "from modules.m1_extraction.page import render_m1_page\nrender_m1_page()"),
        default_timeout=60,
    ).run()

    assert not at.exception
    assert any("Extraction des procédures" in t.value for t in at.title)
    assert [t.label for t in at.tabs] == [
        "Extraire depuis un PDF", "Importer un JSON", "Catalogue validé",
    ]
    # Sans Ollama (cas réel ici), la page explique quoi faire au lieu de planter.
    assert any("Ollama" in w.value for w in at.warning)
    assert any("catalogue validé est vide" in i.value for i in at.info)


def test_m1_page_lists_the_validated_catalog(tmp_path, data_dir):
    publish_one()

    at = AppTest.from_file(
        page_script(tmp_path, "from modules.m1_extraction.page import render_m1_page\nrender_m1_page()"),
        default_timeout=60,
    ).run()

    assert not at.exception
    assert any("1 procédure(s) validée(s)" in s.value for s in at.success)


def test_m2_page_defaults_to_the_m1_catalog(tmp_path, data_dir):
    publish_one()

    at = AppTest.from_file(
        page_script(tmp_path, "from modules.m2_analyse.page import render_m2_page\nrender_m2_page()"),
        default_timeout=90,
    ).run()

    assert not at.exception and not at.error
    assert at.sidebar.selectbox[0].value.name == "procedures.json"
    assert dict((m.label, m.value) for m in at.metric)["Procédures analysées"] == "1"


def test_m2_page_without_m1_catalog_uses_samples(tmp_path, data_dir):
    at = AppTest.from_file(
        page_script(tmp_path, "from modules.m2_analyse.page import render_m2_page\nrender_m2_page()"),
        default_timeout=90,
    ).run()

    assert not at.exception and not at.error
    assert at.sidebar.selectbox[0].value.name == "procedures_test.json"


def test_m3_page_embedded_loads(tmp_path):
    at = AppTest.from_file(
        page_script(tmp_path, "from modules.m3_verification.ui import render_m3_page\nrender_m3_page(embedded=True)"),
        default_timeout=90,
    ).run()

    assert not at.exception and not at.error
