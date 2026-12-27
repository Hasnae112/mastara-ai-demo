"""Contrat UI exercé avec les moteurs et des stockages temporaires."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from backend import accounts, facade
from backend.contracts import ConflictError, ExtractionError, PublicationError, StorageError
from modules.m1_extraction import catalog as m1, service
from modules.m3_verification import verify_dossier
from modules.m3_verification.catalog import load_demo
from modules.m3_verification.models import IDARATI_METADATA_WARNING

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "Fictif-pour-le-contrat"


@pytest.fixture
def clock(monkeypatch):
    ticks = [1_000_000]
    monkeypatch.setattr(accounts, "time", type("Clock", (), {"time": lambda: ticks[0]}))
    return ticks


@pytest.fixture
def users(clock, monkeypatch):
    monkeypatch.setenv("MASTARA_MODE", "local")
    monkeypatch.setenv("MASTARA_CATALOGUE", "complet")
    monkeypatch.delenv("MASTARA_M3_CATALOG", raising=False)
    for name, role in (("admin", "admin"), ("a", "citizen"), ("b", "citizen")):
        email = f"{name}@example.org"
        if role == "admin":
            accounts._create(email, PASSWORD, name, role)
        else:
            facade.register(email, PASSWORD, name)
    return {name: facade.login(f"{name}@example.org", PASSWORD) for name in ("admin", "a", "b")}


def procedure(key="FA1", name="Procédure de contrat"):
    source = {"filename": "f.pdf", "pages": [1], "excerpt": "Référence de test."}
    return {
        "id": key, "name": name, "status": "draft", "source": source,
        "required_documents": [{"id": "doc", "name": "Pièce", "mandatory": True, "source": source}],
    }


ADMIN_CALLS = [
    lambda t: facade.require(t, "admin"),
    facade.m1_status, lambda t: facade.extract_pdf(t, "f.pdf", b""),
    lambda t: facade.validate_procedures(t, []),
    facade.list_drafts, facade.list_published, lambda t: facade.add_drafts(t, []),
    lambda t: facade.apply_edits(t, {}, {}),
    lambda t: facade.publish(t, {}),
    lambda t: facade.update_published(t, "X", {}, expected_revision="r"),
    lambda t: facade.unpublish(t, "X", expected_revision="r"),
    lambda t: facade.remove_procedure(t, "X", expected_revision="r"),
    facade.inspect_catalog, facade.list_samples, lambda t: facade.inspect_sample(t, "X"),
    lambda t: facade.record_link(t, "X", "Y", reference="", excerpt=""),
    lambda t: facade.procedure_record(t, "X"), facade.list_review_lines,
    lambda t: facade.review_blockers(t, "X"), lambda t: facade.review(t, "X", "draft", ""),
]
CITIZEN_CALLS = [lambda t: facade.require(t, "citizen"), facade.history, facade.clear_history,
                 lambda t: facade.save_result(t, None)]
SHARED_CALLS = [facade.require, facade.load_catalog]


def test_all_protected_calls_reject_role_or_inactive_token(users, clock):
    for calls, token in ((ADMIN_CALLS, users["a"]), (CITIZEN_CALLS, users["admin"])):
        for call in calls:
            with pytest.raises(PermissionError):
                call(token)
    revoked = facade.login("admin@example.org", PASSWORD)
    facade.logout(revoked)
    facade.logout(revoked)
    clock[0] += accounts.IDLE_LIMIT
    for invalid in (None, "", "unknown", revoked, *users.values()):
        for call in [*ADMIN_CALLS, *CITIZEN_CALLS, *SHARED_CALLS]:
            with pytest.raises(PermissionError):
                call(invalid)


def test_history_isolation(users):
    a, b = users["a"], users["b"]
    draft = facade.load_catalog(users["admin"]).procedures[0]
    with pytest.raises(ValueError):  # fiche pas encore validée
        facade.save_result(a, verify_dossier(draft, {}, []))
    facade.validate_ready(users["admin"], "Contrôle d'essai")
    with pytest.raises(ValueError):
        facade.save_result(a, verify_dossier(load_demo().procedures[0], {}, []))
    facade.save_result(a, verify_dossier(facade.load_catalog(a).procedures[0], {}, []))
    assert len(facade.history(a)) == 1
    facade.clear_history(b)
    assert facade.history(b) == [] and len(facade.history(a)) == 1
    facade.clear_history(a)
    assert facade.history(a) == []


def test_idle_and_absolute_expiration(users, clock):
    token = users["a"]
    absolute = clock[0] + accounts.ABSOLUTE_LIMIT
    initial_expiry = facade.require(token, renew=False)["expires_at"]
    assert isinstance(initial_expiry, float) and initial_expiry == clock[0] + accounts.IDLE_LIMIT
    for _ in range(8):
        clock[0] += 3599
        user = facade.require(token)
        assert user["role"] == "citizen"
        assert user["expires_at"] == min(clock[0] + accounts.IDLE_LIMIT, absolute)
    clock[0] += 8
    with pytest.raises(PermissionError):
        facade.require(token)
    token = facade.login("a@example.org", PASSWORD)
    expiry = clock[0] + accounts.IDLE_LIMIT
    clock[0] += 3599
    assert facade.require(token, renew=False)["expires_at"] == expiry
    clock[0] += 1
    with pytest.raises(PermissionError):
        facade.require(token)


def test_apply_edits_preserves_provenance_and_validates_prerequisites(users):
    token = users["admin"]
    original = procedure()
    edited = facade.apply_edits(token, original, {
        "name": "  Corrigée  ", "documents": [{"id": "doc", "name": "Pièce corrigée"}],
        "prerequisites": ["P2"],
    })
    assert edited["name"] == "Corrigée" and edited["prerequisites"] == ["P2"]
    assert edited["required_documents"][0]["source"] == original["source"]
    assert original == procedure() and facade.list_published(token) == []
    assert facade.apply_edits(token, edited, {"prerequisites": []})["prerequisites"] == []
    for invalid in ({"name": " "}, {"prerequisites": "P2"}, {"prerequisites": [1]},
                    {"prerequisites": [" "]}, {"documents": [1]}):
        with pytest.raises(ValueError):
            facade.apply_edits(token, original, invalid)


@pytest.mark.parametrize("bad_metadata", [None, "{", '{"records":[]}',
                                          '{"records":[{"procedure_id":"A","documents":[1]}]}'])
def test_inaccessible_idarati_metadata_blocks_review_and_completeness(
    users, tmp_path, monkeypatch, bad_metadata,
):
    admin, citizen = users["admin"], users["a"]
    catalogue = tmp_path / "procedures_v2.json"
    catalogue.write_text(json.dumps({"procedures": [{
        "procedure_id": "A", "name": "Fiche Idarati de test", "source": "idarati", "documents": [],
    }]}), encoding="utf-8")
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(catalogue))
    metadata = tmp_path / "metadata_v2.json"
    metadata.write_text('{"records":[{"procedure_id":"A","documents":[]}]}', encoding="utf-8")
    from modules.m3_verification.catalog import load_catalog
    assert facade.load_catalog(citizen).get("catalog:A") is None
    with pytest.raises(ValueError):
        facade.review(admin, "A", "validated", "Source non officielle")
    assert verify_dossier(load_catalog().get("catalog:A"), {}, []).ready

    if bad_metadata is None:
        metadata.unlink()
    else:
        metadata.write_text(bad_metadata, encoding="utf-8")
    with pytest.raises(ValueError):
        facade.review(admin, "A", "validated", "Source indisponible")
    for token in (admin, citizen):
        loaded = facade.load_catalog(token)
        assert any(IDARATI_METADATA_WARNING in message for message in loaded.messages)
        assert loaded.get("catalog:A") is None
        item = load_catalog().get("catalog:A")
        assert IDARATI_METADATA_WARNING in item.warnings
        result = verify_dossier(item, {}, [])
        assert not result.ready and not result.computable
        assert result.completeness_note == IDARATI_METADATA_WARNING


def test_login_attempt_limits_include_unknown_accounts(users, clock, monkeypatch):
    monkeypatch.setattr(accounts, "LOGIN_ACCOUNT_LIMIT", 2)
    monkeypatch.setattr(accounts, "LOGIN_GLOBAL_LIMIT", 3)
    for _ in range(2):
        with pytest.raises(PermissionError):
            facade.login("absent@example.org", PASSWORD)
    with pytest.raises(PermissionError):
        facade.login("a@example.org", "incorrect")
    with pytest.raises(PermissionError):
        facade.login("a@example.org", PASSWORD)
    with pytest.raises(PermissionError):
        facade.login("b@example.org", PASSWORD)
    clock[0] += accounts.LOGIN_WINDOW
    assert facade.login("a@example.org", PASSWORD)


def test_login_success_clears_only_its_failures_and_releases_global_quota(users, monkeypatch):
    monkeypatch.setattr(accounts, "LOGIN_ACCOUNT_LIMIT", 2)
    monkeypatch.setattr(accounts, "LOGIN_GLOBAL_LIMIT", 3)
    with pytest.raises(PermissionError):
        facade.login("b@example.org", "incorrect")
    for _ in range(6):
        with pytest.raises(PermissionError):
            facade.login("a@example.org", "incorrect")
        facade.logout(facade.login("a@example.org", PASSWORD))
    with pytest.raises(PermissionError):
        facade.login("b@example.org", "incorrect")
    with pytest.raises(PermissionError):
        facade.login("b@example.org", PASSWORD)


def test_m1_batch_and_revision_lifecycle(users):
    token = users["admin"]
    first, second = facade.add_drafts(token, [procedure(), procedure("FA2")])
    assert first["draft_id"] != second["draft_id"]
    with pytest.raises(ValueError):
        facade.add_drafts(token, [procedure("FA3"), "pas un objet"])
    assert facade.list_drafts(token) == [first, second]
    with pytest.raises(ConflictError):
        facade.publish(token, procedure(), draft_id=first["draft_id"], expected_revision="stale")
    with pytest.raises(PublicationError):
        facade.publish(token, {}, draft_id=first["draft_id"], expected_revision=first["revision"])
    assert facade.list_drafts(token) == [first, second]
    original = facade.publish(token, procedure(), draft_id=first["draft_id"], expected_revision=first["revision"])
    key = original["procedure"]["id"]
    changed = facade.update_published(token, key, procedure("other", "Renommée"),
                                      expected_revision=original["revision"])
    restored = facade.update_published(token, key, original["procedure"], expected_revision=changed["revision"])
    assert restored["procedure"] == original["procedure"] and restored["revision"] != original["revision"]
    with pytest.raises(ConflictError):
        facade.remove_procedure(token, key, expected_revision=original["revision"])
    draft = facade.unpublish(token, key, expected_revision=restored["revision"])
    assert facade.list_published(token) == [] and facade.list_drafts(token) == [second, draft]
    competing = facade.publish(token, procedure())
    assert competing["procedure"]["id"] != key
    final = facade.publish(token, procedure("ignored"), draft_id=draft["draft_id"],
                           expected_revision=draft["revision"])
    assert final["procedure"]["id"] == key
    assert facade.remove_procedure(token, key, expected_revision=final["revision"])
    assert not facade.remove_procedure(token, key, expected_revision=final["revision"])
    assert facade.publish(token, procedure())["procedure"]["id"] != key


@pytest.mark.parametrize("direction", ["publish", "unpublish"])
def test_recovers_interruption_between_catalogue_and_drafts(users, monkeypatch, direction):
    token = users["admin"]
    if direction == "publish":
        draft, = facade.add_drafts(token, [procedure()])

        def transition():
            facade.publish(token, draft["procedure"], draft_id=draft["draft_id"],
                           expected_revision=draft["revision"])
    else:
        stored = facade.publish(token, procedure())

        def transition():
            facade.unpublish(token, stored["procedure"]["id"], expected_revision=stored["revision"])

    write = m1.write_list

    def interrupt(path, rows):
        if path == m1.drafts_path():
            raise OSError("interruption simulée")
        return write(path, rows)

    with monkeypatch.context() as failure:
        failure.setattr(m1, "write_list", interrupt)
        with pytest.raises(StorageError):
            transition()
        assert m1._journal_path().exists()
    assert len(facade.list_published(token)) == (direction == "publish")
    assert len(facade.list_drafts(token)) == (direction == "unpublish")
    assert not m1._journal_path().exists()


def test_reextraction_appends(users, monkeypatch):
    token = users["admin"]
    previous, = facade.add_drafts(token, [procedure()])
    monkeypatch.setattr(service, "extract_text_from_pdf", lambda _: {
        "text": "document", "pages_processed": 1, "pages_ocr": 0,
        "character_count": 8, "extraction_method": "text", "page_methods": [],
    })
    monkeypatch.setattr(service, "extract_information", lambda **_: {"procedures": [procedure()]})
    pdf = (ROOT / "tests/fixtures/m1/fiche_certificat_residence.pdf").read_bytes()
    assert facade.extract_pdf(token, "f.pdf", pdf)["success"]
    assert facade.extract_pdf(token, "f.pdf", pdf)["success"]
    assert len(facade.list_drafts(token)) == 3
    assert facade.list_drafts(token)[0] == previous
    with pytest.raises(ExtractionError):
        facade.extract_pdf(token, "f.pdf", b"faux")


def test_real_and_sample_graphs_remain_separate(users):
    token = users["admin"]
    real = facade.inspect_catalog(token)
    assert not real.fictional and not real.partial and real.messages == []
    assert len(real.result.graph) == 20 and not real.summary["cycles"]
    assert len(real.summary["rapprochements"]) == 10 and "PROC_006" not in real.result.graph
    assert facade.list_samples(token) == []
    with pytest.raises(KeyError):
        facade.inspect_sample(token, "procedures_cycle_test")
    with pytest.raises(KeyError):
        facade.inspect_sample(token, "../procedures")


def test_non_official_publications_are_isolated_even_when_corrupt(users):
    token = users["admin"]
    m1.write_list(m1.catalog_path(), [
        {**procedure(), "status": "validated"}, {"id": "BAD"}, None,
        {**procedure("PROC_006", "[Fictif] ajout"), "status": "validated"},
        {**procedure(), "status": "validated"},
    ])
    current = facade.inspect_catalog(token)
    assert not current.partial and len(current.result.graph) == 20 and "FA1" not in current.result.graph
    m1.catalog_path().write_text("[{", encoding="utf-8")
    current = facade.inspect_catalog(token)
    assert not current.partial and len(current.result.graph) == 20


def test_review_annexes_and_link_audit(users):
    token = users["admin"]
    catalog = facade.load_catalog(token)
    pending = next(p for p in catalog.procedures if p.source == "idarati" and p.unconfirmed)
    ready = next(p for p in catalog.procedures if p.source == "idarati" and not p.unconfirmed and not p.warnings)
    blockers = facade.review_blockers(token, pending.procedure_id)
    with pytest.raises(ValueError) as error:
        facade.review(token, pending.procedure_id, "validated", "Test")
    assert blockers and all(message in str(error.value) for message in blockers)
    with pytest.raises(ValueError):
        facade.review(token, "PROC_006", "draft", "Test")
    assert facade.review(token, ready.procedure_id, "validated", "Test").status == "validated"
    lines = facade.list_review_lines(token, pending.procedure_id)
    assert lines and lines == facade.list_review_lines(token, pending.procedure_id)
    assert facade.procedure_record(token, ready.procedure_id)["fingerprint"]
    facade.record_link(token, pending.procedure_id, ready.procedure_id, reference="p.1", excerpt="Exigence")
    facade.record_link(token, pending.procedure_id, ready.procedure_id, reference="", excerpt="", withdraw=True)
    assert not facade.inspect_catalog(token).result.graph.has_edge(ready.procedure_id, pending.procedure_id)
    with accounts.database() as db:
        rows = db.execute("SELECT action,reference,excerpt FROM link_events ORDER BY id").fetchall()
    assert [tuple(row) for row in rows] == [("attest", "p.1", "Exigence"), ("withdraw", "p.1", "Exigence")]


def test_idarati_hashes_and_import_boundary():
    sums = (ROOT / "docs/IDARATI.sha256").read_text(encoding="utf-8").splitlines()
    assert sums
    for line in sums:
        digest, filename = line.split("  ", 1)
        assert hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == digest, filename
    subprocess.run([sys.executable, "-B", "-c",
                    "import sys; import backend.contracts; import backend.facade; "
                    "assert 'streamlit' not in sys.modules"], cwd=ROOT, check=True)
