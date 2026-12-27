"""Tests : validateur M1, catalogue validé, corrections de l'administrateur."""

import json

import pytest

from modules.m1_extraction import catalog
from modules.m1_extraction.review import ReviewError, apply_edits
from modules.m1_extraction.validator import validate_procedure, validate_procedures


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Les tests écrivent dans un dossier temporaire, jamais dans data/."""
    monkeypatch.setenv("MASTARA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(tmp_path / "absent.json"))
    return tmp_path


SOURCE = {"filename": "f.pdf", "pages": [1], "excerpt": "Extrait vérifiable."}


def procedure(**overrides):
    base = {
        "id": "PROC_001",
        "name": "Certificat de résidence",
        "description": None,
        "organism": None,
        "prerequisites": [],
        "required_documents": [{
            "id": "carte_identite", "name": "Copie de la CIN", "mandatory": True,
            "validity_days": None, "issued_by_procedure_id": None,
            "issuing_authority": None, "source": SOURCE,
        }],
        "conditions": [],
        "processing_days": 5,
        "deadline_days": None,
        "status": "draft",
        "source": SOURCE,
    }
    base.update(overrides)
    return base


# ---------- Validateur ----------

def test_valid_procedure():
    report = validate_procedure(procedure())

    assert report["valid"] and report["errors"] == []


@pytest.mark.parametrize("change, fragment", [
    ({"name": ""}, "Nom"),
    ({"id": ""}, "Identifiant"),
    ({"status": "autre"}, "Statut"),
    ({"processing_days": -1}, "négative"),
    ({"processing_days": "5"}, "entière"),
])
def test_invalid_procedures(change, fragment):
    report = validate_procedure(procedure(**change))

    assert not report["valid"]
    assert any(fragment in error for error in report["errors"])


def test_condition_needs_text_and_value():
    condition = {"field": "age", "operator": ">=", "value": 18, "text": "Majeur", "source": SOURCE}

    assert validate_procedure(procedure(conditions=[condition]))["valid"]

    no_text = dict(condition, text="")
    report = validate_procedure(procedure(conditions=[no_text]))
    assert not report["valid"] and any("texte" in e for e in report["errors"])

    no_value = dict(condition, value="  ")
    assert not validate_procedure(procedure(conditions=[no_value]))["valid"]


def test_legacy_explanation_field_is_refused_by_the_contract():
    legacy = {"field": "age", "operator": ">=", "value": "18",
              "explanation": "Majeur", "source": SOURCE}

    assert not validate_procedure(procedure(conditions=[legacy]))["valid"]


def test_validate_procedures_summary():
    summary = validate_procedures([procedure(), procedure(name="")])

    assert (summary["total"], summary["valid"], summary["invalid"]) == (2, 1, 1)
    assert validate_procedures("pas une liste")["error"]


# ---------- Brouillons et catalogue ----------

def test_drafts_are_replaced_per_file():
    catalog.save_drafts([procedure()], "f.pdf")
    catalog.save_drafts([procedure(name="Nouvelle version")], "f.pdf")
    catalog.save_drafts([procedure(id="PROC_001")], "g.pdf")

    saved = catalog.read_list(catalog.drafts_path())

    assert [p["name"] for p in saved] == ["Nouvelle version", "Certificat de résidence"]


def test_publish_marks_validated_and_saves(data_dir):
    stored = catalog.publish_procedure(procedure())

    assert stored["status"] == "validated"
    file = data_dir / "processed" / "procedures.json"
    assert json.loads(file.read_text(encoding="utf-8"))[0]["id"] == "PROC_001"


def test_publish_refuses_invalid_procedure():
    with pytest.raises(catalog.PublicationError) as error:
        catalog.publish_procedure(procedure(name=""))

    assert error.value.errors
    assert catalog.load_catalog() == []


def test_ids_stay_unique_across_pdf_files():
    # M1 numérote par fichier : deux PDF produisent tous deux PROC_001.
    first = catalog.publish_procedure(procedure())
    other_source = dict(SOURCE, filename="autre.pdf")
    second = catalog.publish_procedure(
        procedure(name="Autre démarche", source=other_source)
    )

    assert first["id"] == "PROC_001"
    assert second["id"] != "PROC_001"
    assert len({p["id"] for p in catalog.load_catalog()}) == 2


def test_republishing_the_same_procedure_replaces_it():
    catalog.publish_procedure(procedure())
    catalog.publish_procedure(procedure(processing_days=9))

    stored = catalog.load_catalog()

    assert len(stored) == 1 and stored[0]["processing_days"] == 9


def test_remove_procedure():
    catalog.publish_procedure(procedure())

    assert catalog.remove_procedure("PROC_001") is True
    assert catalog.remove_procedure("PROC_001") is False
    assert catalog.load_catalog() == []


def test_unreadable_catalog_is_treated_as_empty(data_dir):
    path = data_dir / "processed" / "procedures.json"
    path.parent.mkdir(parents=True)
    path.write_text("{ pas du json", encoding="utf-8")

    assert catalog.load_catalog() == []


# ---------- Corrections de l'administrateur ----------

def test_apply_edits_keeps_sources_and_updates_fields():
    original = procedure()

    edited = apply_edits(original, {
        "name": "  Nouveau nom ",
        "processing_days": "7",
        "deadline_days": "",
        "documents": [{"id": "carte_identite", "name": "CIN", "mandatory": False,
                       "validity_days": 90.0}],
    })

    assert edited["name"] == "Nouveau nom"
    assert edited["processing_days"] == 7 and edited["deadline_days"] is None
    document = edited["required_documents"][0]
    assert document["mandatory"] is False and document["validity_days"] == 90
    assert document["source"] == SOURCE            # la preuve est conservée
    assert original["name"] == "Certificat de résidence"   # l'original n'est pas modifié


def test_apply_edits_can_remove_a_document():
    edited = apply_edits(procedure(), {"documents": []})

    assert edited["required_documents"] == []


@pytest.mark.parametrize("edits", [
    {"name": "   "},
    {"processing_days": "abc"},
    {"processing_days": -3},
    {"documents": [{"id": "x", "name": ""}]},
])
def test_apply_edits_rejects_invalid_values(edits):
    with pytest.raises(ReviewError):
        apply_edits(procedure(), edits)


def test_corrected_procedure_can_be_published():
    edited = apply_edits(procedure(name=""), {"name": "Nom corrigé"})

    assert catalog.publish_procedure(edited)["name"] == "Nom corrigé"
