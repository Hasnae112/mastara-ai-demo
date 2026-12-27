"""Catalogue central : statuts, corrections tracées et publication vers les citoyens."""
import hashlib
import secrets
from pathlib import Path

import pytest

from backend import accounts, facade, official
from backend.contracts import ConflictError

ROOT = Path(__file__).resolve().parents[2]
PERMIT = "IDR_a7efb3a8-1ef0-4e36-a0b2-cc1bc1482127"  # trois lignes à confirmer
FAMILY = "IDR_bfd52dfd-339b-427d-8896-49516557c79c"  # prête à valider


@pytest.fixture
def roles(monkeypatch, tmp_path):
    monkeypatch.setenv("MASTARA_DB", str(tmp_path / "comptes.sqlite"))
    monkeypatch.setenv("MASTARA_DATA_DIR", str(tmp_path / "data"))
    password = secrets.token_urlsafe(18)
    accounts._create("admin@example.test", password, "Admin Essai", "admin")
    facade.register("user@example.test", password, "Citoyen Essai")
    return facade.login("admin@example.test", password), facade.login("user@example.test", password)


def visible(token):
    return {p.procedure_id for p in facade.load_catalog(token).procedures}


def change(admin, key, changes, note="Vérifié", reference="Courrier du service", revision=None):
    if revision is None:
        revision = facade.correction(admin, key)["revision"]
    return facade.correct(admin, key, changes, note=note, reference=reference, expected_revision=revision)


def test_citizen_sees_only_validated_sheets(roles):
    admin, citizen = roles
    assert len(visible(admin)) == 20 and visible(citizen) == set()
    assert len(facade.pending_procedures(citizen)) == 20
    facade.review(admin, FAMILY, "validated", "Contrôlée")
    assert visible(citizen) == {FAMILY}
    assert FAMILY not in {p["procedure_id"] for p in facade.pending_procedures(citizen)}
    facade.review(admin, FAMILY, "rejected", "Obsolète")
    assert visible(citizen) == set()
    assert FAMILY not in {p["procedure_id"] for p in facade.pending_procedures(citizen)}
    facade.review(admin, FAMILY, "draft", "À revoir")
    assert len(facade.pending_procedures(citizen)) == 20 and len(visible(admin)) == 20


def test_fourteen_can_be_validated_and_six_stay_pending(roles):
    admin, citizen = roles
    facade.review(admin, FAMILY, "rejected", "Écartée volontairement")
    ready = facade.validate_ready(admin, "Contrôle des pièces à la source")
    assert len(ready) == 13 and FAMILY not in ready
    facade.review(admin, FAMILY, "validated", "Finalement conforme")
    assert len(visible(citizen)) == 14
    waiting = {p["procedure_id"] for p in facade.pending_procedures(citizen)}
    assert len(waiting) == 6 and PERMIT in waiting
    for key in waiting:
        assert facade.review_blockers(admin, key)
        with pytest.raises(ValueError, match="confirmer"):
            facade.review(admin, key, "validated", "Tentative")
    assert facade.validate_ready(admin, "Second passage") == []


def test_correction_is_traced_unpublishes_and_can_be_restored(roles):
    admin, citizen = roles
    facade.review(admin, FAMILY, "validated", "Contrôlée")
    original = facade.correction(admin, FAMILY)["original"]
    document = original.documents[0].document_id
    item = change(admin, FAMILY, {"fields": {"delay": "2 jours"}, "documents": {document: {"validity_days": 90}}})
    assert item.delay == "2 jours" and item.status == "draft" and visible(citizen) == set()
    assert item.documents[0].validity_days == 90
    facade.review(admin, FAMILY, "validated", "Revalidée")
    assert facade.load_catalog(citizen).procedures[0].delay == "2 jours"
    assert facade.official_m1(admin, FAMILY)["required_documents"][0]["validity_days"] == 90
    events = facade.journal(admin, FAMILY)
    assert {e["action"] for e in events} == {"validated", "corrected"}
    trace = next(e for e in events if e["action"] == "corrected")
    assert trace["author"] == "Admin Essai" and trace["reference"] == "Courrier du service"
    assert ["delay", original.delay, "2 jours"] in trace["detail"]["changes"] and trace["detail"]["unpublished"]
    back = change(admin, FAMILY, {}, note="Retour à la source")
    assert back.delay == original.delay and facade.correction(admin, FAMILY)["revision"] == ""
    assert facade.journal(admin, FAMILY)[0]["action"] == "restored"
    assert back.status == "draft" and visible(citizen) == set()  # pas de republication silencieuse


def test_citizen_cannot_read_an_unpublished_sheet(roles):
    admin, citizen = roles
    with pytest.raises(KeyError):
        facade.official_record(citizen, PERMIT)
    facade.review(admin, FAMILY, "validated", "Contrôlée")
    assert facade.official_record(citizen, FAMILY)["verified"]


def test_concurrent_or_unjustified_correction_is_refused(roles):
    admin, _ = roles
    change(admin, FAMILY, {"fields": {"fees": "Gratuit, sans timbre"}})
    with pytest.raises(ConflictError):
        change(admin, FAMILY, {"fields": {"fees": "Autre"}}, revision="")
    for note, reference in (("", "x"), ("x", " ")):
        with pytest.raises(ValueError):
            change(admin, FAMILY, {"fields": {"fees": "Autre"}}, note=note, reference=reference)


@pytest.mark.parametrize("changes", [
    {"fields": {"source_url": "https://exemple.test"}}, {"fields": {"procedure_id": "X"}},
    {"fields": {"administration": " "}}, {"fields": {"delay": 3}}, {"documents": {"inconnue": {"name": "X"}}},
    {"documents": {"doc_448b174d7de0": {"name": ""}}}, {"documents": {"doc_448b174d7de0": {"validity_days": 0}}},
    {"documents": {"doc_448b174d7de0": {"condition": None}}}, {"unconfirmed": []}, {}])
def test_source_identity_and_bad_values_cannot_be_changed(roles, changes):
    admin, _ = roles
    with pytest.raises(ValueError):
        change(admin, FAMILY, changes)
    assert facade.journal(admin) == []


def test_correction_never_hides_what_is_unconfirmed(roles):
    admin, _ = roles
    change(admin, PERMIT, {"fields": {"delay": "30 jours"}})
    assert facade.review_blockers(admin, PERMIT)


def test_decision_lapses_when_the_content_changes(roles, monkeypatch):
    admin, citizen = roles
    facade.review(admin, FAMILY, "validated", "Contrôlée")
    merge = official._merge

    def newer(item, *rest):
        result = merge(item, *rest)
        result.description += " Nouvelle version."
        return result
    monkeypatch.setattr(official, "_merge", newer)
    assert visible(citizen) == set()


def test_citizen_cannot_manage(roles):
    _, citizen = roles
    for call in (lambda: facade.correction(citizen, FAMILY), lambda: facade.journal(citizen),
                 lambda: facade.validate_ready(citizen, "x"), lambda: facade.review(citizen, FAMILY, "validated", "x"),
                 lambda: facade.correct(citizen, FAMILY, {}, note="x", reference="x", expected_revision="")):
        with pytest.raises(PermissionError):
            call()


def test_links_appear_in_the_journal(roles):
    admin, _ = roles
    facade.record_link(admin, FAMILY, PERMIT, reference="Note", excerpt="Exigence")
    assert facade.journal(admin, FAMILY)[0]["action"] == "link_attest"


def test_original_files_never_change(roles):
    admin, _ = roles
    paths = [*(ROOT / "data/catalog_complet").glob("*.json"), *(ROOT / "data/idarati_complements").glob("*.json")]
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    change(admin, FAMILY, {"fields": {"delay": "9 jours"}})
    facade.validate_ready(admin, "Contrôle")
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]


# ------------------------------------------------------------------ plusieurs personnes à la fois

def test_sheets_are_read_before_the_database_is_locked(roles, monkeypatch):
    """Pendant le contrôle des fiches, un citoyen peut encore s'inscrire et se connecter."""
    admin, _ = roles
    real, password, done = official.snapshot, secrets.token_urlsafe(18), []

    def snapshot(*args, **kwargs):
        if not done:
            done.append(True)
            facade.register("pendant@example.test", password, "Pendant")
            done.append(facade.login("pendant@example.test", password))
        return real(*args, **kwargs)
    monkeypatch.setattr(official, "snapshot", snapshot)
    assert len(facade.validate_ready(admin, "Contrôle")) == 14
    assert len(visible(done[1])) == 14


@pytest.mark.parametrize("action", [
    lambda admin: facade.validate_ready(admin, "Contrôle"),
    lambda admin: facade.review(admin, FAMILY, "validated", "Contrôle"),
    lambda admin: facade.correct(admin, FAMILY, {"fields": {"fees": "10 DH"}}, note="n", reference="r",
                                 expected_revision="")])
def test_a_change_made_during_the_reading_is_never_overwritten(roles, monkeypatch, action):
    admin, citizen = roles
    real, busy = official.snapshot, []

    def snapshot(*args, **kwargs):
        found = real(*args, **kwargs)
        if not busy:
            busy.append(True)
            facade.review(admin, FAMILY, "rejected", "Autre administrateur")
        return found
    monkeypatch.setattr(official, "snapshot", snapshot)
    with pytest.raises(ConflictError):
        action(admin)
    monkeypatch.undo()


def test_reading_needs_no_write_lock(roles):
    """Une écriture en cours ailleurs ne bloque ni la session ni la lecture du catalogue."""
    admin, citizen = roles
    with accounts.database() as db:
        db.execute("BEGIN IMMEDIATE")
        assert facade.require(citizen)["role"] == "citizen"
        assert visible(citizen) == set() and len(visible(admin)) == 20
