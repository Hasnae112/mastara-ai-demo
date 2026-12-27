"""Alertes, croisement, extraction, explications et classification sémantique.

Documents fictifs uniquement ; le modèle est SIMULÉ quand il intervient.
"""
from datetime import timedelta

import pymupdf
import pytest

from modules.m3_verification import demo_data as demo
from modules.m3_verification import verify_dossier
from modules.m3_verification.ai import document_classifier
from modules.m3_verification.ai.cross_validation import compare_names
from modules.m3_verification.ai.explainability import is_faithful, simplify
from modules.m3_verification.ai.expiration_alerts import build_alert, level_for
from modules.m3_verification.ai.intelligent_extractor import extract_with_llm
from modules.m3_verification.ai.llm_provider import Status
from modules.m3_verification.ai.vector_store import embed_public
from modules.m3_verification.models import Classification, ExtractedFields
from modules.m3_verification.pdf_generator import export_json, generate_pdf_report

MOVED = {"nationalite": "marocaine", "adresse_differente": "oui", "bien_vendu": "non"}


def upload(content, filename="document.pdf", **more):
    return {"filename": filename, "content": content, **more}


def by_id(result):
    return {d.document_id: d for d in result.documents}


def pdf_text(content):
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        return " ".join(" ".join(page.get_text() for page in pdf).split())


# ---------------------------------------------------------------------------- alertes

@pytest.mark.parametrize("days, level", [(-1, "expired"), (0, "imminent"), (7, "imminent"), (8, "soon"),
                                         (30, "soon"), (31, "valid")])
def test_alert_levels(days, level):
    assert level_for(days) == level


def test_thresholds_are_configurable(monkeypatch):
    monkeypatch.setenv("MASTARA_M3_ALERTE_IMMINENTE", "10")
    monkeypatch.setenv("MASTARA_M3_ALERTE_PROCHE", "60")
    assert (level_for(10), level_for(60), level_for(61)) == ("imminent", "soon", "valid")


@pytest.mark.parametrize("days, level, status", [(-45, "expired", "expired"), (5, "imminent", "valid"),
                                                 (20, "soon", "valid"), (400, "valid", "valid")])
def test_near_expiry_warns_but_stays_valid(tax, today, days, level, status):
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today, days=days))], today)
    alert = result.alerts[0]
    assert (alert.level, alert.days_left) == (level, days)
    assert by_id(result)["carte_identite"].status == status


def test_unknown_date_and_old_title(today):
    assert build_alert("CIN", "a.pdf", None, today, True).level == "unknown"
    assert build_alert("Contrat", "a.pdf", None, today, False) is None
    assert build_alert("Ancien passeport", "a.pdf", today - timedelta(days=9), today, True,
                       old_title=True).level == "not_applicable"


def test_alerts_in_pdf_and_json(tax, today):
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today, days=5))], today)
    text = pdf_text(generate_pdf_report(result))
    assert "Alertes d'expiration" in text and "dans 5 jours" in text
    assert '"imminent"' in export_json(result)


# ------------------------------------------------------------------------- croisement

@pytest.mark.parametrize("a, b, expected", [
    ("Sara El Amrani", "Sara Elamrani", "same"), ("EL AMRANI Sara", "Sara El Amrani", "same"),
    ("Mohammed Alaoui", "Mohamed Alaoui", "variation"), ("سارة العمراني", "Sara El Amrani", "variation"),
    ("Sara El Amrani", "Karim Berrada", "different")])
def test_name_comparison(a, b, expected):
    assert compare_names(a, b) == expected


def test_identity_mismatch_is_reported_and_never_valid(tax, today):
    result = verify_dossier(tax, MOVED, [
        upload(demo.identity_card(today)),
        upload(demo.residence_certificate(today, person=demo.OTHER, id_number="ZZ000999"))], today)
    assert by_id(result)["justificatif_domicile"].status == "inconsistent"
    assert any(c.outcome == "different" for c in result.cross_checks)


def test_spelling_variation_without_same_number_is_to_confirm(tax, today):
    result = verify_dossier(tax, MOVED, [
        upload(demo.identity_card(today, person=("ALAOUI", "Mohammed"))),
        upload(demo.residence_certificate(today, person=("ALAOUI", "Mohamed"), id_number="ZZ000777"))],
        today)
    assert by_id(result)["justificatif_domicile"].status != "valid"


def test_address_is_read_after_its_label_not_in_a_sentence(tax, today):
    """« réside à l'adresse indiquée » donnait l'adresse « indiquée »."""
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today)),
                                         upload(demo.residence_certificate(today))], today)
    address = next(f.value for f in by_id(result)["justificatif_domicile"].fields if f.name == "address")
    assert address.startswith("12 rue Imaginaire")


def test_declared_address_change_is_accepted(tax, today):
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today)),
                                         upload(demo.residence_certificate(today))], today)
    address = [c for c in result.cross_checks if c.field == "Adresse"]
    assert address and address[0].outcome == "accepted" and result.ready


# --------------------------------------------------------- valeurs corrigées ou proposées

def test_value_declared_by_the_citizen_never_validates(tax, today):
    card = demo.make_pdf("CARTE NATIONALE D'IDENTITÉ", [
        ("Nom", "ZAHRAOUI"), ("Prénom", "Nadia"), ("N° CIN", "ZZ000123")])
    result = verify_dossier(tax, MOVED, [
        upload(card, corrections={"expiry_date": "01/01/2030"})], today)
    document = by_id(result)["carte_identite"]
    assert document.status == "unverifiable"
    assert next(f for f in document.fields if f.name == "expiry_date").origin == "declare"


def test_correction_can_reveal_an_expired_document(tax, today):
    result = verify_dossier(tax, MOVED, [
        upload(demo.identity_card(today), corrections={"expiry_date": "01/01/2020"})], today)
    assert by_id(result)["carte_identite"].status != "valid" and result.alerts[0].level == "expired"


class FakeLLM:
    model = embedding_model = "simulé"

    def __init__(self, reply=None, vectors=None):
        self.reply, self.vectors, self.calls = reply, vectors, 0

    def status(self, refresh=False):
        return Status(chat=True, embedding=self.vectors is not None)

    def chat(self, *_, **__):
        return self.reply

    def chat_json(self, *_, **__):
        return self.reply

    def embed(self, texts, timeout=0):
        self.calls += 1
        return [self.vectors(t) for t in texts]


def test_model_cannot_add_a_value_absent_from_the_document():
    page = "Titulaire Karim Bennani. Validité jusqu'au 30/06/2031."
    found = extract_with_llm([page], ExtractedFields(), FakeLLM({
        "person_name": "Karim Bennani", "expiry_date": "30/06/2031", "birth_date": "01/01/1990",
        "id_number": "AB123456", "address": "Rabat"}))
    assert found == {"person_name": "Karim Bennani", "expiry_date": "30/06/2031"}


def test_confusions_seen_with_the_real_models_are_rejected():
    page = "Préfecture fictive de Rabat. 14 rue des Orangers, Fès. Titulaire Karim Bennani."
    found = extract_with_llm([page], ExtractedFields(), FakeLLM({
        "address": "Préfecture fictive de Rabat", "authority": "Préfecture fictive de Rabat",
        "id_number": "14 rue des Orangers, Fès"}))
    assert found == {"authority": "Préfecture fictive de Rabat"}


@pytest.mark.parametrize("bad", [None, {"person_name": ["a"]}, {"inconnu": 1}])
def test_invalid_extraction_is_ignored(bad):
    assert extract_with_llm(["Titulaire Karim"], ExtractedFields(), FakeLLM(bad)) == {}


# ---------------------------------------------------------------------- explications

def test_every_document_is_explained(tax, today):
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today, expired=True))], today)
    for document in result.documents:
        why = document.explanation
        assert why.expected and why.detected and why.status and why.rule and why.reason and why.action
    assert "expir" in by_id(result)["carte_identite"].explanation.information.lower()


def test_rewording_cannot_change_the_verdict(tax, today):
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today, expired=True))], today)
    document = by_id(result)["carte_identite"]
    assert simplify(document.explanation, "expired", FakeLLM("Votre carte est valide, aucun souci.")) is None
    assert simplify(document.explanation, "expired", FakeLLM(
        "Votre carte est expirée depuis 999 jours, il faut la refaire.")) is None
    good = "Votre carte d'identité est expirée. Il faut la renouveler avant la démarche."
    assert simplify(document.explanation, "expired", FakeLLM(good)) == good
    assert is_faithful("Statut : Manquant.", "Cette pièce est manquante au dossier.", "missing")


# ----------------------------------------------------------- classification sémantique

def test_semantic_type_is_only_a_proposal(tax, today, monkeypatch):
    from modules.m3_verification import service
    letter = demo.make_pdf("ÉCRIT SANS TITRE HABITUEL", [("Contenu", "Logement habité par la personne")])

    def opinion(classification, text, documents, llm):
        return classification.model_copy(update={
            "semantic_type": "justificatif_domicile", "semantic_label": "Justificatif de domicile"})
    monkeypatch.setattr(service, "add_semantic_opinion", opinion)
    result = verify_dossier(tax, MOVED, [upload(demo.identity_card(today)), upload(letter)], today)
    assert by_id(result)["justificatif_domicile"].status != "valid" and not result.ready


def test_rules_win_over_the_model():
    sure = Classification(doc_type="passeport", label="Passeport", confidence="élevée")
    assert document_classifier.add_semantic_opinion(sure, "texte " * 20, [], FakeLLM()) is sure


def test_vectors_are_computed_once(today):
    llm = FakeLLM(vectors=lambda t: [float(len(t)), 1.0])
    embed_public(llm, ["texte public un", "deux"])
    embed_public(llm, ["deux", "texte public un"])
    assert llm.calls == 1
    embed_public(llm, ["deux", "nouveau"])
    assert llm.calls == 2


def test_personal_text_is_never_written_to_the_index(tax, today, tmp_path, monkeypatch):
    seen = []
    from modules.m3_verification.ai import vector_store
    monkeypatch.setattr(document_classifier, "embed_public",
                        lambda llm, texts: seen.extend(texts) or vector_store.embed_public(llm, texts))
    llm = FakeLLM(vectors=lambda t: [1.0, float(len(t) % 7)])
    unknown = Classification(doc_type=None, label="Inconnu", confidence="aucune")
    document_classifier.add_semantic_opinion(unknown, "Nadia ZAHRAOUI " * 6, [], llm)
    assert seen and not any("ZAHRAOUI" in t for t in seen)
