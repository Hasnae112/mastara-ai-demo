"""Moteur complet : scénarios, score, recommandations, rapport PDF et JSON."""
import json
from datetime import date, timedelta

import pymupdf
import pytest

from modules.m3_verification import demo_data as demo
from modules.m3_verification import verify_dossier
from modules.m3_verification.models import DISCLAIMER, DocumentResult
from modules.m3_verification.pdf_generator import export_json, generate_pdf_report
from modules.m3_verification.scoring import compute_score

MOVED = {"nationalite": "marocaine", "adresse_differente": "oui", "bien_vendu": "non"}
STAYED = {**MOVED, "adresse_differente": "non"}


def statuses(result):
    return {d.document_id: d.status for d in result.documents}


def upload(content, filename="document.pdf", assigned_to=None):
    return {"filename": filename, "content": content, "assigned_to": assigned_to}


@pytest.mark.parametrize("day", [date(2026, 12, 19), date(2027, 1, 1), date(2028, 2, 29)])
@pytest.mark.parametrize("scenario", demo.SCENARIOS, ids=lambda s: s.id)
def test_demo_scenarios(procedures, scenario, day):
    result = verify_dossier(procedures[scenario.procedure_id], scenario.profile,
                            scenario.documents(day), day)
    assert statuses(result) == scenario.expected_statuses
    assert result.completeness == scenario.expected
    assert result.ready == (scenario.expected == 100)
    assert result.contains_fictional_documents


# ------------------------------------------------------------------- règles de contrôle

def test_filename_is_never_enough(tax, today):
    letter = demo.make_pdf("FACTURE", [("Montant", "Exemple sans rapport avec une pièce")])
    result = verify_dossier(tax, STAYED, [upload(letter, "CIN_carte_nationale.pdf")], today)
    assert statuses(result) == {"carte_identite": "missing"}
    assert "Type non reconnu" in result.files[0].note


def test_manual_choice_contradicted_by_content_is_not_valid(tax, today):
    certificate = demo.residence_certificate(today)
    result = verify_dossier(tax, STAYED, [upload(certificate, assigned_to="carte_identite")], today)
    assert statuses(result) == {"carte_identite": "unverifiable"} and result.completeness == 0


def test_document_expiring_today_is_still_valid(tax, today):
    card = demo.identity_card(today)
    expiry = today + timedelta(days=4 * 365)
    assert verify_dossier(tax, STAYED, [upload(card)], expiry).ready
    late = verify_dossier(tax, STAYED, [upload(card)], expiry + timedelta(days=1))
    assert statuses(late) == {"carte_identite": "expired"}


@pytest.mark.parametrize("age, status", [(90, "valid"), (91, "expired"), (-3, "inconsistent")])
def test_age_limit(procedures, today, age, status):
    result = verify_dossier(procedures["DEMO_PASSEPORT"], {}, [
        upload(demo.identity_card(today)), upload(demo.residence_certificate(today, age))], today)
    assert statuses(result)["justificatif_domicile"] == status


def test_no_age_limit_is_invented(tax, today):
    result = verify_dossier(tax, MOVED, [
        upload(demo.identity_card(today)), upload(demo.residence_certificate(today, 2000))], today)
    assert statuses(result)["justificatif_domicile"] == "valid"


def test_card_without_expiry_date_is_unverifiable(tax, today):
    card = demo.make_pdf("CARTE NATIONALE D'IDENTITÉ",
                         [("Nom", "ZAHRAOUI"), ("Prénom", "Nadia"), ("N° CIN", "ZZ000123")])
    result = verify_dossier(tax, STAYED, [upload(card)], today)
    assert statuses(result) == {"carte_identite": "unverifiable"}


def test_documents_contradict_each_other_without_a_profile(tax, today):
    result = verify_dossier(tax, MOVED, [
        upload(demo.identity_card(today)),
        upload(demo.residence_certificate(today, person=demo.OTHER, id_number="ZZ000999"))], today)
    assert statuses(result) == {"carte_identite": "valid", "justificatif_domicile": "inconsistent"}


def test_sale_contract_of_another_year_is_inconsistent(tax, today):
    answers = {**STAYED, "bien_vendu": "oui"}
    old = demo.sale_contract(today.replace(year=2024))
    result = verify_dossier(tax, answers, [upload(demo.identity_card(today)), upload(old)], today)
    assert statuses(result)["contrat_vente"] == "inconsistent"


def test_duplicates_count_once_and_are_reported(tax, today):
    card = demo.identity_card(today)
    result = verify_dossier(tax, MOVED, [upload(card, "a.pdf"), upload(card, "b.pdf")], today)
    assert result.files[1].duplicate_of == "a.pdf" and result.completeness == 50
    assert any("double emploi" in r for r in result.recommendations)


def test_not_applicable_document_never_counts(tax, today):
    result = verify_dossier(tax, STAYED, [
        upload(demo.identity_card(today)), upload(demo.residence_certificate(today))], today)
    assert result.mandatory_total == 1 and result.completeness == 100
    assert "Certificat de résidence" in result.not_applicable
    assert "non exigée" in result.files[1].note


def test_single_word_requirement_is_recognised_by_title(today):
    procedure = {"procedure_id": "P", "name": "Archives", "source": "demo", "documents": [
        {"document_id": "mandat", "name": "Mandat", "mandatory": True, "condition": None,
         "validity_days": None}]}
    good = demo.make_pdf("MANDAT", [("Objet", "Représentation fictive aux archives")])
    other = demo.make_pdf("NOTE", [("Objet", "Le mandat sera envoyé plus tard")])
    found = verify_dossier(procedure, {}, [upload(good)], today).documents[0]
    # Reconnue par son titre, mais aucun contenu contrôlé : une personne doit la vérifier.
    assert found.filename and found.status == "unverifiable" and found.human_check
    assert verify_dossier(procedure, {}, [upload(other)], today).completeness == 0


# --------------------------------------------------------------------------------- score

def result_of(status, mandatory=True):
    return DocumentResult(document_id="x", name="x", status=status, mandatory=mandatory)


def test_score_formula():
    documents = [result_of(s) for s in ("valid", "valid", "unverifiable")]
    assert compute_score(documents).completeness == 67
    assert compute_score(documents + [result_of("missing", False)]).completeness == 67


def test_no_division_by_zero():
    assert compute_score([]).completeness == 100  # convention de l'équipe, avec mention
    assert "Aucune pièce" in compute_score([]).note
    assert not compute_score([], pending=2).computable
    assert not compute_score([], uncovered=True).computable


def test_unanswered_questionnaire_never_says_ready(tax, today):
    empty = verify_dossier(tax, {}, [], today)
    assert not empty.computable and not empty.ready and len(empty.to_clarify) == 4
    partial = verify_dossier(tax, {"nationalite": "marocaine"},
                             [upload(demo.identity_card(today))], today)
    assert not partial.ready and "provisoire" in partial.completeness_note


def test_situation_not_covered_by_the_source(tax, today):
    result = verify_dossier(tax, {"nationalite": "etrangere", "residence_maroc": "non",
                                  "bien_vendu": "non"}, [], today)
    assert not result.ready and not result.computable


# -------------------------------------------------------------------------------- exports

def test_pdf_report_content(procedures, today):
    scenario = next(s for s in demo.SCENARIOS if s.id == "incoherent")
    result = verify_dossier(procedures[scenario.procedure_id], scenario.profile,
                            scenario.documents(today), today)
    with pymupdf.open(stream=generate_pdf_report(result, demo=True)) as pdf:
        text = " ".join(" ".join(page.get_text() for page in pdf).split())
    for expected in ("MASTARA AI", "19/12/2026", "50 %", "Incohérent", "BERRADA Karim",
                     "Recommandations", "sans valeur officielle", "Page 1 /", "Référence M3-20261219-", "Action recommandée", DISCLAIMER,
                     "Attestation de non-imposition"):
        assert expected in text


def test_pdf_report_paginates_and_escapes_markup(tax, today):
    result = verify_dossier(tax, STAYED, [upload(demo.identity_card(today), "<b>a&b.pdf")], today)
    result.documents *= 30
    with pymupdf.open(stream=generate_pdf_report(result)) as pdf:
        assert pdf.page_count > 1
        assert f"Page {pdf.page_count} / {pdf.page_count}" in pdf[-1].get_text()
        assert "<b>a&b.pdf" in pdf[0].get_text()


def test_json_export_matches_the_team_contract(tax, today):
    data = json.loads(export_json(verify_dossier(tax, MOVED, [], today)))
    assert data["procedure_id"] == "DEMO_TH_TSC" and data["completeness"] == 0
    assert data["documents"][0]["document_id"] == "carte_identite"
    assert data["documents"][0]["status"] == "missing"
    assert len(data["recommendations"]) == 2


def test_json_uses_the_shared_model_once_the_team_adds_it(tax, today, monkeypatch):
    from pydantic import BaseModel
    from shared import models as shared_models

    class VerificationResult(BaseModel):
        procedure_id: str
        completeness: float

    monkeypatch.setattr(shared_models, "VerificationResult", VerificationResult, raising=False)
    data = json.loads(export_json(verify_dossier(tax, MOVED, [], today)))
    assert set(data) == {"procedure_id", "completeness"}
