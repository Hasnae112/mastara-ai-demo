"""Intégration du composant OCR. Ignoré sans Tesseract ni modèles."""
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from streamlit.testing.v1 import AppTest

from modules.m3_verification import demo_data as demo
from modules.m3_verification import engine, ocr_reader, verify_dossier
from modules.m3_verification.catalog import FULL_CATALOG_PATH

SAMPLES = Path(__file__).resolve().parents[1] / "fixtures" / "ocr_samples"
APP = Path(__file__).with_name("m3_app.py")
pytestmark = pytest.mark.skipif(ocr_reader.create() is None, reason="OCR non installé")
MOVED = {"nationalite": "marocaine", "adresse_differente": "oui", "bien_vendu": "non"}


@pytest.fixture(autouse=True)
def with_ocr(monkeypatch, without_ocr):
    monkeypatch.setenv("MASTARA_M3_OCR", "1")


def picture(pdf: bytes, dpi: int = 250, rotate: int = 0) -> bytes:
    with pymupdf.open(stream=pdf) as document:
        document[0].set_rotation(rotate)
        return document[0].get_pixmap(dpi=dpi).tobytes("png")


def statuses(result):
    return {d.document_id: d.status for d in result.documents}


def test_formats_follow_the_switch(monkeypatch):
    assert engine.format_names() == "PDF, JPG, PNG" and engine.max_megabytes() == 12
    monkeypatch.setenv("MASTARA_M3_OCR", "0")
    assert engine.format_names() == "PDF"


def test_missing_tesseract_falls_back_to_pdf_only(monkeypatch):
    from modules.m3_ocr import engine as component
    monkeypatch.setattr(component, "executable", lambda: None)
    assert ocr_reader.create() is None


def test_digital_pdf_keeps_the_builtin_reading(today):
    content = demo.identity_card(today)
    with_ocr, builtin = engine.read_document(content, "a.pdf"), ocr_reader.read_pdf(content)
    assert with_ocr.method == "texte"
    assert (with_ocr.text, with_ocr.title) == (builtin.text, builtin.title)


def test_photos_complete_a_dossier(tax, today):
    """CIN photographiée de côté et certificat en PNG : lus, datés, rattachés, contrôlés."""
    files = [{"filename": "a.png", "content": picture(demo.identity_card(today), rotate=90)},
             {"filename": "b.png", "content": picture(demo.residence_certificate(today))}]
    result = verify_dossier(tax, {"last_name": "ZAHRAOUI", "first_name": "Nadia",
                                  "id_number": "ZZ000123", "answers": MOVED}, files, today)
    assert statuses(result) == {"carte_identite": "valid", "justificatif_domicile": "valid"}
    assert result.ready
    assert "reconnaissance optique" in result.documents[0].checks[0].detail


def test_a_doubtful_word_is_enough_to_withhold_validation(tax, today):
    """À 170 ppp, un mot du titre est mal reconnu : M3 demande une relecture."""
    result = verify_dossier(tax, {**MOVED, "adresse_differente": "non"}, [
        {"filename": "a.png", "content": picture(demo.identity_card(today), dpi=170)}], today)
    assert statuses(result) == {"carte_identite": "unverifiable"}
    assert "incertaine" in result.documents[0].reason


def test_rules_still_apply_to_pictures(tax, today):
    files = [{"filename": "a.png", "content": picture(demo.identity_card(today, expired=True))},
             {"filename": "b.png", "content": picture(demo.residence_certificate(
                 today, person=demo.OTHER, id_number="ZZ000999"))}]
    result = verify_dossier(tax, {"last_name": "ZAHRAOUI", "first_name": "Nadia",
                                  "answers": MOVED}, files, today)
    assert statuses(result) == {"carte_identite": "expired",
                                "justificatif_domicile": "inconsistent"}


def test_demo_scenarios_give_the_same_results_with_ocr(procedures, today):
    for scenario in [*demo.SCENARIOS, demo.OCR_SCENARIO]:
        result = verify_dossier(procedures[scenario.procedure_id], scenario.profile,
                                scenario.documents(today), today)
        assert statuses(result) == scenario.expected_statuses, scenario.id


def test_uncertain_reading_is_never_valid(tax, today, monkeypatch):
    from modules.m3_ocr import analyze as real
    reader = ocr_reader.create()

    class Doubtful:
        @staticmethod
        def analyze(content):
            result = real(content)
            result.pages[0].warnings.append("uncertain_word")
            return result

    reader._ocr = Doubtful
    engine.register_reader(reader)
    try:
        result = verify_dossier(
            tax, {**MOVED, "adresse_differente": "non"},
            [{"filename": "a.png", "content": picture(demo.identity_card(today))}], today)
    finally:
        engine.register_reader(None)
    assert statuses(result) == {"carte_identite": "unverifiable"} and not result.ready


# -------------------------------------------------------------- recette du composant

needs_samples = pytest.mark.skipif(not SAMPLES.is_dir(), reason="échantillons absents")


@needs_samples
@pytest.mark.parametrize("name, method, doc_type", [
    ("01_natif.pdf", "texte", "carte_identite"),
    ("02_scan.pdf", "ocr", "justificatif_domicile"),
    ("03_fr.jpg", "ocr", "carte_sejour"),
    ("04_rotation.png", "ocr", "carte_identite"),
    ("05_ar.png", "ocr", "justificatif_domicile"),
    ("06_bilingue.png", "ocr", "carte_sejour"),
    ("10_illisible.png", "ocr", None),
    ("12_sans_date.pdf", "texte", "carte_identite"),
])
def test_samples(name, method, doc_type):
    document = engine.read_document((SAMPLES / name).read_bytes(), name)
    assert document.method == method
    found = engine.classify_document(document, []) if document.readable else None
    assert (found.doc_type if found else None) == doc_type


@needs_samples
def test_multiple_duplicate_and_invalid_files(tax, today):
    read = {p.name: p.read_bytes() for p in SAMPLES.iterdir()}
    several = engine.read_document(read["08_multiple.pdf"], "x.pdf")
    assert any("plusieurs documents (page 2)" in w for w in several.warnings)
    result = verify_dossier(tax, {**MOVED, "adresse_differente": "non"}, [
        {"filename": "1.pdf", "content": read["01_natif.pdf"]},
        {"filename": "2.pdf", "content": read["01_natif.pdf"]}], today)
    assert result.files[1].duplicate_of == "1.pdf"
    undated = verify_dossier(tax, {**MOVED, "adresse_differente": "non"},
                             [{"filename": "1.pdf", "content": read["12_sans_date.pdf"]}], today)
    assert statuses(undated) == {"carte_identite": "unverifiable"}
    for name in ("13_incorrect.bin", "14_invalide.pdf"):
        document = engine.read_document(read[name], name)
        assert not document.readable and document.error


def test_unread_file_is_mentioned_next_to_the_missing_document(tax, today):
    result = verify_dossier(tax, {**MOVED, "adresse_differente": "non"},
                            [{"filename": "x.png", "content": b"pas une image"}], today)
    assert "peut-être de cette pièce" in result.documents[0].reason


def test_interface_end_to_end_with_pictures(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(tmp_path / "absent.json"))
    today = date.today()
    at = AppTest.from_file(str(APP), default_timeout=60).run()

    def html():
        return " ".join(str(e.proto.body) for e in at.get("html"))

    def click(key):
        at.button(key=key).click().run()
        assert not at.exception

    click("m3_start")
    click("m3_select_demo:DEMO_TH_TSC")
    for value in ("marocaine", "oui", "non"):
        at.radio[0].set_value(value).run()
        click("m3_question_next")
    click("m3_next_4")
    assert "PDF, JPG, PNG, 12 Mo" in html()
    at.file_uploader[0].upload("cin.png", picture(demo.identity_card(today)), "image/png").run()
    at.file_uploader[0].upload("certificat.png", picture(demo.residence_certificate(today)),
                               "image/png").run()
    assert not at.exception and "Lu par reconnaissance optique" in html()
    assert "Nom ZAHRAOUI" in html()
    click("m3_next_5")
    assert "Votre dossier est complet" in html() and "100 %" in html()
