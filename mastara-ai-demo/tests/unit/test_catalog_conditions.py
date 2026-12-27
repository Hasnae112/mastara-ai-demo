"""Formats d'entrée, catalogue et questionnaire dynamique."""
import json

import pytest

from modules.m3_verification import catalog as catalog_module
from modules.m3_verification.adapters import (adapt_procedure, find_procedures,
                                              to_shared_procedure)
from modules.m3_verification.classifier import resolve_type
from modules.m3_verification.conditions import (active_notices, evaluate, split_documents,
                                                visible_questions)
from modules.m3_verification.models import M3Condition


def ids(documents):
    return [d.document_id for d in documents]


# --------------------------------------------------------------- questionnaire dynamique

@pytest.mark.parametrize("answers, expected", [
    ({"nationalite": "marocaine", "adresse_differente": "non", "bien_vendu": "non"},
     ["carte_identite"]),
    ({"nationalite": "marocaine", "adresse_differente": "oui", "bien_vendu": "oui"},
     ["carte_identite", "justificatif_domicile", "contrat_vente"]),
    ({"nationalite": "etrangere", "residence_maroc": "oui", "bien_vendu": "non"},
     ["carte_sejour"]),
])
def test_applicable_documents_follow_the_profile(tax, answers, expected):
    applicable, _, pending = split_documents(tax, answers)
    assert ids(applicable) == expected and pending == []


def test_missing_answer_stays_to_clarify(tax):
    applicable, excluded, pending = split_documents(tax, {"nationalite": "marocaine"})
    assert ids(applicable) == ["carte_identite"]
    assert ids(excluded) == ["carte_sejour"]
    assert ids(pending) == ["justificatif_domicile", "contrat_vente"]


def test_conditional_questions_appear_only_when_relevant(tax):
    def shown(answers):
        return [q.id for q in visible_questions(tax, answers)]
    assert shown({}) == ["nationalite", "bien_vendu"]
    assert "adresse_differente" in shown({"nationalite": "marocaine"})
    assert "residence_maroc" in shown({"nationalite": "etrangere"})


def test_stale_answer_of_a_hidden_question_is_ignored(tax):
    answers = {"nationalite": "etrangere", "residence_maroc": "oui", "bien_vendu": "non",
               "adresse_differente": "oui"}
    assert ids(split_documents(tax, answers)[0]) == ["carte_sejour"]


def test_situation_outside_the_source_is_flagged(tax):
    notices = active_notices(tax, {"nationalite": "etrangere", "residence_maroc": "non"})
    assert any(n.blocking for n in notices)


@pytest.mark.parametrize("operator, value, answer, expected", [
    ("eq", "marocaine", "Marocaine", True), ("equals", True, "oui", True),
    ("ne", "a", "b", True), ("in", ["a", "b"], "b", True), ("not_in", ["a"], "a", False),
    ("gte", 18, "18", True), ("lt", 18, "vingt", None), ("inconnu", "a", "a", None),
    ("eq", "a", "", None), ("eq", "a", None, None),
])
def test_operators(tax, operator, value, answer, expected):
    condition = M3Condition(field="x", operator=operator, value=value)
    assert evaluate(condition, {"x": answer}, tax) is expected


# ----------------------------------------------------------------------------- formats

SAMPLE = {"procedures": [{
    "procedure_id": "PROC_001", "name": "Procédure", "description": "", "administration": "",
    "source": "demo", "source_url": None, "status": "draft",
    "questions": [{"id": "nationalite", "label": "Votre nationalité",
                   "options": ["marocaine", "etrangere"]}],
    "documents": [{"document_id": "CIN", "name": "Carte nationale", "mandatory": True,
                   "condition": {"field": "nationalite", "operator": "eq", "value": "marocaine"},
                   "validity_days": None}]}]}


def test_exchange_format_from_the_brief():
    procedure = adapt_procedure(find_procedures(SAMPLE)[0])
    assert procedure.documents[0].doc_type == "carte_identite"
    assert ids(split_documents(procedure, {"nationalite": "marocaine"})[0]) == ["CIN"]


def test_condition_without_question_creates_one():
    raw = json.loads(json.dumps(SAMPLE))["procedures"][0]
    raw["questions"] = []
    procedure = adapt_procedure(raw)
    assert procedure.questions[0].options == ["marocaine", "autre"]


def m1_output():
    """Sortie réelle de backend/extractor.py (M1) pour administratif_arabe.pdf."""
    def source(excerpt):
        return {"filename": "administratif_arabe.pdf", "pages": [1], "excerpt": excerpt}
    identity = ("Une copie de la CNI pour les marocains résidant au Maroc ou à l’étranger ou une "
                "copie de la carte de séjour pour les étrangers")
    home = "Un certificat de résidence dans le cas où l’adresse d’habitation est différente"
    sale = "Une copie du contrat de vente pour les contribuables ayant cédé le bien"
    return {
        "id": "PROC_001", "name": "Attestation de non imposition", "description": None,
        "organism": None, "prerequisites": [], "processing_days": None, "deadline_days": None,
        "status": "draft", "source": source("attestation de non imposition"),
        "required_documents": [
            {"id": "carte_identite", "name": "Copie de la CNI pour les demandeurs marocains",
             "mandatory": True, "validity_days": None, "source": source(identity)},
            {"id": "carte_sejour",
             "name": "Copie de la carte de séjour pour les demandeurs étrangers",
             "mandatory": True, "validity_days": None, "source": source(identity)},
            {"id": "justificatif_domicile", "name": "Certificat de résidence",
             "mandatory": False, "validity_days": None, "source": source(home)},
            {"id": "contrat_vente", "name": "Contrat de vente",
             "mandatory": False, "validity_days": None, "source": source(sale)}],
        "conditions": [
            {"field": "Adresse du demandeur", "operator": "different_from",
             "value": "L'adresse d'habitation est différente de celle figurant sur la CNI.",
             "explanation": "Le certificat de résidence est demandé si l'adresse d'habitation "
                            "diffère de celle de la CNI.", "source": source(home)},
            {"field": "Cession du bien", "operator": "equals",
             "value": "Le contribuable a cédé le bien pendant l'année.",
             "explanation": "Le contrat de vente est demandé lorsque le contribuable a cédé le "
                            "bien pendant l'année.", "source": source(sale)}]}


def test_m1_output_becomes_a_usable_questionnaire():
    from shared.models import Procedure
    procedure = adapt_procedure(Procedure.model_validate(m1_output()))
    assert [q.id for q in procedure.questions] == [
        "adresse_du_demandeur", "cession_du_bien", "nationalite"]
    assert procedure.warnings == []
    answers = {"nationalite": "marocaine", "adresse_du_demandeur": "oui", "cession_du_bien": "non"}
    applicable, excluded, _ = split_documents(procedure, answers)
    assert ids(applicable) == ["carte_identite", "justificatif_domicile"]
    assert all(d.mandatory for d in applicable)
    assert ids(excluded) == ["carte_sejour", "contrat_vente"]


def test_m1_condition_without_document_is_reported_not_guessed():
    raw = m1_output()
    raw["conditions"] = [{"field": "age", "operator": "eq", "value": "majeur"}]
    procedure = adapt_procedure(raw)
    assert any("non rattachée" in w for w in procedure.warnings)


def test_round_trip_to_the_shared_model(tax):
    shared = to_shared_procedure(tax)
    assert shared.id == tax.procedure_id
    assert len(shared.required_documents) == 4 and len(shared.conditions) == 4
    assert len(adapt_procedure(shared).documents) == 4


@pytest.mark.parametrize("document_id, name, expected", [
    ("CIN", "Carte nationale", "carte_identite"),
    ("DOC_001", "Copie CIN", "carte_identite"),
    ("DOC_002", "Certificat de résidence", "justificatif_domicile"),
    ("x", "نسخة من بطاقة الإقامة", "carte_sejour"),
    ("photo_identite", "Photographies d'identité", "custom:photo_identite"),
])
def test_requirement_labels_resolve_to_known_types(document_id, name, expected):
    assert resolve_type(document_id, name) == expected


# ---------------------------------------------------------------------------- catalogue

def test_catalog_is_loaded_when_it_appears(tmp_path, monkeypatch):
    path = tmp_path / "procedures.json"
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(path))
    assert not catalog_module.load_catalog().has_external
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    loaded = catalog_module.load_catalog()
    assert loaded.get("catalog:PROC_001") is not None
    assert loaded.get("demo:DEMO_TH_TSC") is not None


def test_broken_catalog_does_not_break_the_application(tmp_path, monkeypatch):
    path = tmp_path / "procedures.json"
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(path))
    path.write_text("{ pas du json", encoding="utf-8")
    loaded = catalog_module.load_catalog()
    assert loaded.messages and loaded.get("demo:DEMO_TH_TSC")
    good = SAMPLE["procedures"][0]
    path.write_text(json.dumps({"procedures": [
        good, {"procedure_id": "X", "name": "Sans identifiant", "documents": [{"name": "?"}]}]}),
        encoding="utf-8")
    loaded = catalog_module.load_catalog()
    assert loaded.get("catalog:PROC_001") and any("« X »" in m for m in loaded.messages)
