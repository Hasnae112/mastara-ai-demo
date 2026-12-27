"""Contrôles sur les fiches d'Aya et leurs preuves publiques, sans réseau."""
import json
import secrets
import shutil
from pathlib import Path

import pytest

from backend import accounts, facade, official
from modules.m1_extraction.validator import validate_procedure
from modules.m3_verification import verify_dossier
from modules.m3_verification.catalog import FULL_CATALOG_PATH
from modules.m3_verification.conditions import visible_questions
from modules.m3_verification.pdf_generator import generate_pdf_report

ROOT = Path(__file__).parents[1]
PROOFS = json.loads((ROOT/"data/idarati_complements/provenance.json").read_bytes())


@pytest.fixture
def roles(monkeypatch):
    monkeypatch.setenv("MASTARA_LLM", "0")
    password = secrets.token_urlsafe(18)
    accounts._create("admin@example.test", password, "Admin test", "admin")
    facade.register("user@example.test", password, "Utilisateur test")
    return (facade.login("admin@example.test", password), facade.login("user@example.test", password))


def test_sources_and_roles(roles):
    admin, citizen = roles
    assert len(PROOFS) == 20
    assert len({p["url"] for p in PROOFS.values()}) == 20
    assert sum(len(p["lines"]) for p in PROOFS.values()) == 127
    assert sum(line["heading"] for p in PROOFS.values() for line in p["lines"].values()) == 4
    assert facade.load_catalog(citizen).procedures == []  # rien n'est publié sans validation
    assert {p["procedure_id"] for p in facade.pending_procedures(citizen)} == set(PROOFS)
    for token in [admin]:
        catalog = facade.load_catalog(token)
        assert not catalog.messages
        assert {p.procedure_id for p in catalog.procedures} == set(PROOFS)
        assert all(p.source == "idarati" and not p.is_demo for p in catalog.procedures)
        with pytest.raises(KeyError):
            facade.official_record(token, "PROC_001")
    with pytest.raises(PermissionError):
        facade.official_m1(citizen, next(iter(PROOFS)))
    with pytest.raises(PermissionError):
        facade.official_record("", next(iter(PROOFS)))
    result = facade.inspect_catalog(admin)
    assert set(result.result.graph) == set(PROOFS)
    assert not result.summary["cycles"]
    assert len(result.summary["rapprochements"]) == 10
    assert not facade.list_samples(admin)
    lines = facade.list_review_lines(admin)
    assert len(lines) == 123
    assert sum(row["decision"] != "structuree" for row in lines) == 9


def test_each_official_sheet_from_m1_to_m3(roles):
    admin, citizen = roles
    catalog = facade.load_catalog(admin)
    graph = facade.inspect_catalog(admin).result.graph
    for key, proof in PROOFS.items():
        p = catalog.get("catalog:" + key)
        assert p and p.documents and p.administration, key
        record = facade.official_record(admin, key)
        assert record["verified"] and record["fingerprint"] == proof["fingerprint"]
        assert record["url"] == p.source_url == proof["url"]
        assert record["url"].endswith("/" + key[4:])
        assert record["title"] == p.name and record["delay"] == p.delay
        assert len(record["documents"]) == len(proof["lines"])
        assert all(d["text"] for d in record["documents"]), key
        for row in record["documents"]:
            if row["status"] == "structured":
                assert row["document_ids"]
            elif row["status"] == "confirm":
                assert row["reason"] and not row["document_ids"]
        assert record["name_ar"]
        assert len(p.unconfirmed) == sum(d["status"] == "confirm" for d in record["documents"])
        m1 = facade.official_m1(admin, key)
        assert validate_procedure(m1)["valid"], key
        assert m1["source"]["filename"] == p.source_url
        assert {d["id"] for d in m1["required_documents"]} == {d.document_id for d in p.documents}
        assert all(d["source"]["filename"] == p.source_url for d in m1["required_documents"])
        assert graph.nodes[key]["procedure"].organism == p.administration
        answers = {}
        for q in p.questions:
            if q in visible_questions(p, answers) and q.options:
                answers[q.id] = q.options[0]
        report = verify_dossier(p, {"answers": answers}, [])
        assert report.procedure_source_url == p.source_url
        assert not report.ready and not report.contains_fictional_documents, key
        assert generate_pdf_report(report).startswith(b"%PDF")


def test_modified_requirements_are_quarantined(tmp_path, monkeypatch, roles):
    for path in FULL_CATALOG_PATH.parent.glob("*_v2.json"):
        shutil.copyfile(path, tmp_path / path.name)
    path = tmp_path / FULL_CATALOG_PATH.name
    raw = json.loads(path.read_bytes())
    row = next(r for r in raw["procedures"] if r["source"] == "idarati")
    row["documents"][0]["mandatory"] = not row["documents"][0]["mandatory"]
    path.write_text(json.dumps(raw), encoding="utf8")
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(path))
    catalog = facade.load_catalog(roles[0])
    assert len(catalog.procedures) == 19 and catalog.messages
    assert row["procedure_id"] not in facade.inspect_catalog(roles[0]).result.graph


def test_reject_stale_overlay(tmp_path, monkeypatch):
    key = next(iter(PROOFS))
    (tmp_path / "provenance.json").write_text(json.dumps(PROOFS))
    (tmp_path / "pieces.json").write_text(json.dumps({
        "version": 1, "procedures": {key: {"source_fingerprint": "obsolete"}}}))
    monkeypatch.setattr(official, "EXTRA", tmp_path)
    catalog = official.catalog({})
    assert len(catalog.procedures) == 20 and "complément ignoré" in catalog.messages[0]



def test_m2_receives_the_published_data_and_tells_what_it_could_check(roles):
    admin, _ = roles
    analysis = facade.inspect_catalog(admin)
    items = [analysis.result.graph.nodes[n]["procedure"] for n in analysis.result.graph]
    sheets = {p.procedure_id: p for p in facade.load_catalog(admin).procedures}
    assert sum(len(p.conditions) for p in items) == sum(
        d.condition is not None for p in sheets.values() for d in p.documents) == 65
    assert {p.id: f"{p.deadline_days} jour" + "s" * (p.deadline_days > 1) for p in items} == {
        key: p.delay for key, p in sheets.items()}
    assert all(p.processing_days is None for p in items)  # jamais publiée, jamais inventée
    done = {c["controle"]: c["effectue"] for c in analysis.summary["controles"]}
    assert [name for name, ok in done.items() if ok] == ["Cohérence des conditions de pièces"] and len(done) == 5
    first, second = list(sheets)[:2]
    for pair in ((first, second), (second, first)):
        facade.record_link(admin, *pair, reference="Source d'essai", excerpt="Extrait d'essai")
    analysis = facade.inspect_catalog(admin)
    loops = analysis.summary["controles"][0]
    assert loops["effectue"] and loops["compares"] == 2 and len(analysis.summary["cycles"]) == 1
    with pytest.raises(ValueError):
        facade.record_link(admin, first, first, reference="r", excerpt="e")


def test_m2_controls_compare_only_existing_values():
    from backend.analysis import _condition_anomalies, _controls
    from modules.m2_analyse.analyzer import run_analysis
    from shared.models import Condition, Procedure
    age = [Condition(field="age", operator=o, value=v, text="t") for o, v in ((">=", 18), ("<", 16))]
    items = [Procedure(id="A", name="A", conditions=age, processing_days=30, deadline_days=10)]
    result = run_analysis(items)
    done = {c["controle"]: c["compares"] for c in _controls(result, items)}
    assert done["Conditions incompatibles"] == done["Délais dépassés"] == 1 and len(result.anomalies) == 2
    assert done["Boucles entre procédures"] == done["Durées de validité contradictoires"] == 0
    sheet = next(p for p in official.catalog({}).procedures if any(d.condition for d in p.documents)).model_copy(deep=True)
    assert not _condition_anomalies([sheet])
    next(d for d in sheet.documents if d.condition).condition.value = "réponse inexistante"
    assert len(_condition_anomalies([sheet])) == 1
