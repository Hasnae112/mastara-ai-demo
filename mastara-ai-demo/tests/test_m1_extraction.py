"""Tests de M1 sur de vrais PDF (tests/fixtures/m1) : lecture, OCR, vérification des sources."""

import shutil
from pathlib import Path

import pytest

from backend.extractor import (
    extract_document_evidence,
    extract_verified_deadline_days,
    extract_verified_processing_days,
    find_source,
    identify_document,
    load_document_reference,
    normalize_text,
    split_pages,
    verify_raw_procedures,
)
from backend.pdf_parser import extract_text_from_pdf
from shared.models import Procedure

FIXTURES = Path(__file__).parent / "fixtures" / "m1"
NATIVE = "fiche_certificat_residence.pdf"


def read(name):
    return extract_text_from_pdf((FIXTURES / name).read_bytes())


@pytest.fixture(scope="module")
def native():
    return read(NATIVE)


# ---------- Lecture des PDF ----------

def test_native_pdf_is_read_without_ocr(native):
    assert native["extraction_method"] == "native"
    assert native["page_methods"] == ["native", "native"]
    assert native["pages_ocr"] == 0
    assert "--- Page 1 ---" in native["text"] and "--- Page 2 ---" in native["text"]
    assert "Certificat de résidence" in native["text"]


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract non installé")
def test_scanned_pdf_is_read_with_ocr():
    result = read("fiche_scannee.pdf")

    assert result["extraction_method"] == "ocr"
    assert result["pages_ocr"] == 1
    text = normalize_text(result["text"])
    assert "certificat" in text and "carte nationale" in text


def test_blank_page_is_reported_not_crashing():
    result = read("page_vide.pdf")

    assert result["page_methods"][0] in ("ocr_empty", "ocr_failed")
    assert result["pages_processed"] == 1


def test_invalid_pdf_bytes_raise():
    with pytest.raises(Exception):
        extract_text_from_pdf(b"ceci n'est pas un pdf")


# ---------- Pages, sources, référentiel ----------

def test_split_pages(native):
    pages = split_pages(native["text"])

    assert sorted(pages) == [1, 2]
    assert "Pièces à fournir" in pages[1]
    assert "Délai de traitement" in pages[2]


def test_find_source_returns_the_real_page(native):
    pages = split_pages(native["text"])

    source = find_source("Délai de traitement : 5 jours ouvrables.", NATIVE, pages)

    assert source["pages"] == [2]
    assert source["excerpt"].startswith("Délai de traitement")


def test_find_source_rejects_invented_quote(native):
    pages = split_pages(native["text"])

    source = find_source("Cette phrase n'existe absolument pas dans le PDF.", NATIVE, pages)

    assert source["pages"] == [] and source["excerpt"] is None


def test_identify_document_uses_shared_reference():
    reference = load_document_reference()

    assert identify_document("Copie de la CIN", reference) == "carte_identite"
    assert identify_document("Certificat de résidence", reference) == "justificatif_domicile"
    assert identify_document("Pièce inconnue du référentiel", reference) is None


# ---------- Extraction déterministe des pièces ----------

def test_documents_extracted_from_the_pdf_sections(native):
    pages = split_pages(native["text"])

    documents, conditions = extract_document_evidence(NATIVE, pages, load_document_reference())

    by_id = {doc["id"]: doc for doc in documents}
    assert "carte_identite" in by_id
    assert "justificatif_domicile" in by_id
    assert len(documents) == 3

    # la pièce demandée « si le demandeur est représenté » est facultative
    conditional = next(doc for doc in documents if "procuration" in doc["name"].lower())
    assert conditional["mandatory"] is False
    assert by_id["carte_identite"]["mandatory"] is True

    # chaque pièce pointe vers sa page et son extrait réels
    for doc in documents:
        assert doc["source"]["pages"] == [1] and doc["source"]["excerpt"]


def test_conditions_follow_the_v2_contract(native):
    pages = split_pages(native["text"])

    _, conditions = extract_document_evidence(NATIVE, pages, load_document_reference())

    assert len(conditions) == 1
    condition = conditions[0]
    assert condition["text"] and "explanation" not in condition


def test_delays_are_extracted_only_when_explicit(native):
    assert extract_verified_processing_days(native["text"]) == 5
    assert extract_verified_deadline_days(native["text"]) is None


# ---------- Vérification des propositions du LLM ----------
# Les réponses ci-dessous sont des propositions de LLM enregistrées ; la
# vérification contre le PDF est, elle, exécutée pour de vrai.

def llm_proposal():
    return {
        "id": None,
        "name": "Certificat de résidence",
        "description": "inventé par le LLM",
        "prerequisites": [],
        "required_documents": [],
        "conditions": [],
        "source": {
            "filename": NATIVE,
            "pages": [1],
            "excerpt": "Le certificat de résidence atteste le domicile du demandeur.",
        },
    }


def test_verified_procedure_respects_the_shared_contract(native):
    result = verify_raw_procedures([llm_proposal()], native["text"], NATIVE)

    assert len(result["procedures"]) == 1
    procedure = result["procedures"][0]

    Procedure.model_validate(procedure)            # contrat v2 (champs inconnus interdits)
    assert procedure["id"] == "PROC_001"
    assert procedure["status"] == "draft"
    assert procedure["processing_days"] == 5
    assert procedure["source"]["pages"] == [1]
    # la description du LLM n'est jamais conservée sans preuve
    assert procedure["description"] is None


def test_procedure_without_proof_in_the_pdf_is_rejected(native):
    invented = llm_proposal()
    invented["name"] = "Procédure totalement inventée"
    invented["source"]["excerpt"] = "Phrase absente du document."

    result = verify_raw_procedures([invented], native["text"], NATIVE)

    assert result["procedures"] == []


def test_llm_condition_with_legacy_explanation_is_converted(native):
    # Pas de section « Pièces à fournir » : on teste le chemin « conditions du LLM ».
    text = "--- Page 1 ---\nCertificat de résidence\nLe demandeur doit avoir plus de 18 ans révolus."
    proposal = {
        "name": "Certificat de résidence",
        "conditions": [{
            "field": "age", "operator": ">=", "value": "18",
            "explanation": "Majorité requise",
            "source": {"excerpt": "Le demandeur doit avoir plus de 18 ans révolus.", "pages": [1]},
        }],
        "source": {"excerpt": "Certificat de résidence", "pages": [1]},
    }

    procedure = verify_raw_procedures([proposal], text, "f.pdf")["procedures"][0]

    condition = procedure["conditions"][0]
    assert condition["text"] == "Majorité requise"
    assert "explanation" not in condition
    Procedure.model_validate(procedure)
