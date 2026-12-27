"""Chaîne complète sur un vrai PDF : M1 (extraction, correction, validation) → M2 → M3."""

from datetime import date
from pathlib import Path

import pytest

from backend.extractor import verify_raw_procedures
from backend.pdf_parser import extract_text_from_pdf
from modules.m1_extraction import catalog
from modules.m1_extraction.review import apply_edits
from modules.m2_analyse.analyzer import run_analysis
from modules.m2_analyse.data_loader import load_procedures_from_json
from modules.m3_verification import catalog as m3_catalog
from modules.m3_verification import verify_dossier
from modules.m3_verification.adapters import to_team_result
from shared.models import Procedure, VerificationResult

PDF = Path(__file__).parent / "fixtures" / "m1" / "fiche_certificat_residence.pdf"
FILENAME = PDF.name


@pytest.fixture
def published(tmp_path, monkeypatch):
    """M1 : PDF réel → vérification des sources → correction admin → catalogue validé."""

    monkeypatch.setenv("MASTARA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(
        m3_catalog, "M1_PATH", tmp_path / "processed" / "procedures.json"
    )

    text = extract_text_from_pdf(PDF.read_bytes())["text"]

    # Proposition de LLM enregistrée ; la vérification contre le PDF est réelle.
    proposal = {
        "name": "Certificat de résidence",
        "source": {
            "filename": FILENAME, "pages": [1],
            "excerpt": "Le certificat de résidence atteste le domicile du demandeur.",
        },
    }
    draft = verify_raw_procedures([proposal], text, FILENAME)["procedures"][0]
    reviewed = apply_edits(draft, {"organism": "Commune urbaine"})

    return catalog.publish_procedure(reviewed)


def test_m1_output_is_a_valid_shared_procedure(published):
    procedure = Procedure.model_validate(published)

    assert procedure.status.value == "validated"
    assert {d.id for d in procedure.required_documents} >= {
        "carte_identite", "justificatif_domicile",
    }
    assert procedure.source.pages == [1]


def test_m2_analyses_the_m1_catalog(published):
    procedures = load_procedures_from_json(catalog.catalog_path())

    result = run_analysis(procedures)

    assert [p.id for p in procedures] == [published["id"]]
    assert result.graph.number_of_nodes() == 1
    assert result.anomalies == [] and result.unresolved_prerequisites == []


def test_m3_reads_the_m1_catalog(published):
    loaded = m3_catalog.load_catalog()

    m1_procedures = [p for p in loaded.procedures if p.origin == "m1"]

    assert [p.name for p in m1_procedures] == ["Certificat de résidence"]
    assert {d.document_id for d in m1_procedures[0].documents} >= {
        "carte_identite", "justificatif_domicile",
    }


def test_m3_verifies_a_dossier_for_the_m1_procedure(published):
    # Dossier vide : toutes les pièces obligatoires sont signalées manquantes.
    result = verify_dossier(published, {}, [], date(2026, 12, 20))

    statuses = {d.document_id: d.status for d in result.documents}
    assert statuses["carte_identite"] == "missing"
    assert statuses["justificatif_domicile"] == "missing"
    assert result.completeness == 0

    # Le résultat respecte le contrat commun v2.
    team = to_team_result(result)
    assert isinstance(team, VerificationResult)
    assert team.procedure_id == published["id"]
