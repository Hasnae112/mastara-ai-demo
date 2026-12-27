from pathlib import Path
import time

import pytest
from fastapi.testclient import TestClient

from backend import accounts as auth
from backend.analysis import inspect_catalog, summarize
from backend.main import app
from backend.uploads import validate
from modules.m1_extraction.catalog import publish_procedure
from modules.m2_analyse.analyzer import run_analysis
from modules.m3_verification import verify_dossier
from modules.m3_verification.catalog import load_catalog, load_demo
from shared.models import Procedure

PASSWORD = "Pour-tests-fictifs"


def account(name, role="citizen"):
    email = name + "@example.org"
    if role == "admin":
        auth._create(email, PASSWORD, name, role)
    else:
        auth.register(email, PASSWORD, name)
    return auth.login(email, PASSWORD)


def test_broken_catalog_is_preserved():
    from modules.m1_extraction.catalog import catalog_path, remove_procedure
    path = catalog_path()
    path.parent.mkdir(parents=True)
    path.write_bytes(b"[{")
    with pytest.raises(ValueError):
        remove_procedure("TEST")
    assert path.read_bytes() == b"[{"


def test_isolation():
    first, second, admin = account("a"), account("b"), account("c", "admin")
    result = verify_dossier(load_demo().procedures[0], {}, [])
    auth.save_result(first, result)
    assert len(auth.history(first)) == 1 and auth.history(second) == []
    auth.clear_history(second)
    assert auth.history(first)
    auth.clear_history(first)
    assert not auth.history(first)
    for fn, token in [(auth.history, admin), (inspect_catalog, first)]:
        with pytest.raises(PermissionError):
            fn(token)
    with pytest.raises(PermissionError):
        auth.login("a@example.org", "incorrect")
    with auth.database() as db:
        assert db.execute("SELECT digest FROM users").fetchone()[0] != PASSWORD.encode()
        db.execute("UPDATE sessions SET expires=?", (time.time()-1,))
    with pytest.raises(PermissionError):
        auth.history(first)


def test_api_permissions(monkeypatch):
    monkeypatch.setattr("backend.main.process_pdf", lambda content, filename: {"success": True})
    client = TestClient(app)
    pdf = Path(__file__).parent / "fixtures/m1/fiche_certificat_residence.pdf"
    content = pdf.read_bytes()
    active, expired, revoked = (account(name, "admin") for name in ("a", "expired", "revoked"))
    auth.logout(revoked)
    with auth.database() as db:
        db.execute("UPDATE sessions SET expires=? WHERE key=?", (time.time() - 1, auth._key(expired)))
    headers_and_status = [
        ({}, 403), ({"Authorization": "Basic invalid"}, 403),
        *[({"Authorization": "Bearer " + token}, status) for token, status in
          ((account("c"), 403), (expired, 403), (revoked, 403), (active, 200))],
    ]
    endpoints = {"/extract": "file", "/extract-batch": "files", "/extract-text": "file"}
    public = {"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
    assert {route.path for route in app.routes} - public == endpoints.keys()
    for path, field in endpoints.items():
        for headers, status in headers_and_status:
            response = client.post(path, files={field: (pdf.name, content)}, headers=headers)
            assert response.status_code == status, path


@pytest.mark.parametrize("name", ["../a.pdf", "f.pdf", "fake.jpg", "f.png", "f.exe"])
def test_reject_fake_upload(name):
    with pytest.raises(ValueError):
        validate(name, b"not a document")


def proc(key, agency, deps):
    return Procedure(id=key, name=key, organism=agency, prerequisites=deps,
                     source={"filename": "test.pdf", "pages": [1], "excerpt": "Exemple fictif"})


def test_agency_cycles():
    result = run_analysis([proc("A", "X", ["B"]), proc("B", "Y", ["A"]),
                           proc("C", "X", ["C"]), proc("D", None, ["D", "Z"])])
    summary, relations = summarize(result)
    assert sorted(c["type"] for c in summary["cycles"]) == ["indéterminé", "interadministratif", "interne"]
    assert len(summary["par_administration"]["X"]) == 2
    assert relations["X"]["Y"]["cycle"]
    assert result.unresolved_prerequisites == [("D", "Z")]
    assert all(c["preuves"] and c["chemin"][0] == c["chemin"][-1] for c in summary["cycles"])


def test_chain_is_not_a_cycle_even_if_agencies_repeat():
    result = run_analysis([proc("A", "X", []), proc("B", "Y", ["A"]), proc("C", "X", ["B"])])
    summary, relations = summarize(result)
    assert not summary["cycles"] and relations.number_of_edges() == 2


def test_reference_and_additions():
    token = account("a", "admin")
    cat = load_catalog()
    original = cat.path.read_bytes()
    result, summary, _ = inspect_catalog(token)
    assert len(summary["rapprochements"]) == 10
    assert len(result.graph) == 20 and not summary["cycles"]
    item = next(p for p in cat.procedures if p.source == "idarati" and not p.unconfirmed and not p.warnings)
    auth.review(token, item.procedure_id, "validated", "Exemple de revue fictive")
    assert load_catalog().get("catalog:" + item.procedure_id).status == "validated"
    assert cat.path.read_bytes() == original
    from backend.analysis import record_link
    a, b = list(result.graph)[:2]
    with pytest.raises(ValueError):
        record_link(token, a, b, "", "")
    record_link(token, a, b, "Exemple fictif", "Attestation pour test uniquement")
    graph, proof, _ = inspect_catalog(token)
    assert graph.graph.has_edge(b, a) and proof["justificatifs"][0]["reference"] == "Exemple fictif"
    record_link(token, a, b, "", "", withdraw=True)
    assert not inspect_catalog(token)[0].graph.has_edge(b, a)
    assert len(inspect_catalog(token, True)[0].graph) == 1
    for key, org, dep in [("TEST_A","X","TEST_B"), ("TEST_B","Y","TEST_A")]:
        data = proc(key, org, [dep]).model_dump(mode="json")
        data["required_documents"] = [{"id":"doc","name":"Pièce","mandatory":True,"source":data["source"]}]
        publish_procedure(data)
        assert load_catalog().get("m1:" + key)
    # Des ajouts M1 ne peuvent fabriquer une boucle Idarati.
    assert not inspect_catalog(token)[1]["cycles"]
    assert not {"TEST_A", "TEST_B"}.intersection(inspect_catalog(token)[0].graph)
