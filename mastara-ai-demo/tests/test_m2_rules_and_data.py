"""Tests : alias d'operateurs, regle de validite, coherence des donnees de demo."""

import json
from pathlib import Path

import pytest

from shared.models import (
    AnomalyType,
    Condition,
    Procedure,
    RequiredDocument,
    Source,
)
from modules.m2_analyse.analyzer import analyze_procedures
from modules.m2_analyse.condition_detector import (
    detect_condition_conflicts,
    normalize_operator,
    to_number,
)
from modules.m2_analyse.data_loader import load_procedures_from_json
from modules.m2_analyse.validity_detector import detect_validity_conflicts

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = sorted((ROOT / "data" / "sample").glob("*.json"))


def cond(op, value, field="age"):
    return Condition(field=field, operator=op, value=value, text="t")


def doc(doc_id, validity, pages=None):
    source = Source(filename="f.pdf", pages=pages or []) if pages is not None else None
    return RequiredDocument(
        id=doc_id, name=doc_id, validity_days=validity, source=source
    )


# ---------- Operateurs en lettres et valeurs textuelles ----------

@pytest.mark.parametrize("raw, expected", [
    ("eq", "=="), ("EQUALS", "=="), ("=", "=="), ("gte", ">="),
    ("gt", ">"), ("lte", "<="), ("lt", "<"), (">=", ">="), (" < ", "<"),
])
def test_operator_aliases(raw, expected):
    assert normalize_operator(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    (18, 18), (18.5, 18.5), ("18", 18.0), ("18,5", 18.5), (" 7 ", 7.0),
    (True, None), ("marocaine", None), (None, None), ([1], None),
])
def test_to_number(raw, expected):
    assert to_number(raw) == expected


def test_word_operators_and_text_numbers_are_compared():
    a = Procedure(id="A", name="A", conditions=[cond("gte", "18")])
    b = Procedure(id="B", name="B", prerequisites=["A"], conditions=[cond("lt", "16")])

    anomalies, _ = analyze_procedures([a, b])

    assert [x.type for x in anomalies] == [AnomalyType.CONDITION_CONFLICT]


def test_categorical_conditions_are_still_ignored():
    a = Procedure(id="A", name="A", conditions=[cond("eq", "marocaine", "nationalite")])
    b = Procedure(id="B", name="B", conditions=[cond("eq", "etrangere", "nationalite")])

    assert detect_condition_conflicts([a, b]) == []


# ---------- Regle de validite ----------

def test_same_document_twice_with_different_validity_is_a_conflict():
    p = Procedure(id="P", name="P", required_documents=[
        doc("justificatif_domicile", 90, [2]), doc("justificatif_domicile", 180, [5]),
    ])

    anomalies = detect_validity_conflicts([p])

    assert len(anomalies) == 1
    anomaly = anomalies[0]
    assert anomaly.type == AnomalyType.VALIDITY_CONFLICT
    assert anomaly.procedure_ids == ["P"]
    assert len(anomaly.evidence) == 2
    assert "90" in anomaly.evidence[0] and "page 2" in anomaly.evidence[0]
    assert "180" in anomaly.evidence[1] and "page 5" in anomaly.evidence[1]
    assert anomaly.source is not None


def test_same_validity_is_not_a_conflict():
    p = Procedure(id="P", name="P", required_documents=[
        doc("cin", 90), doc("cin", 90),
    ])
    assert detect_validity_conflicts([p]) == []


def test_missing_validity_is_never_a_conflict():
    p = Procedure(id="P", name="P", required_documents=[
        doc("cin", None), doc("cin", 90),
    ])
    assert detect_validity_conflicts([p]) == []


def test_different_documents_are_not_compared():
    p = Procedure(id="P", name="P", required_documents=[
        doc("cin", 90), doc("justificatif_domicile", 180),
    ])
    assert detect_validity_conflicts([p]) == []


def test_different_validity_across_procedures_is_not_a_conflict():
    a = Procedure(id="A", name="A", required_documents=[doc("cin", 90)])
    b = Procedure(id="B", name="B", prerequisites=["A"],
                  required_documents=[doc("cin", 180)])
    assert detect_validity_conflicts([a, b]) == []


def test_validity_anomaly_ids_are_unique():
    p = Procedure(id="P", name="P", required_documents=[
        doc("cin", 90), doc("cin", 180), doc("dom", 30), doc("dom", 60),
    ])
    ids = [a.id for a in detect_validity_conflicts([p])]
    assert len(ids) == 2 and len(set(ids)) == 2


# ---------- Coherence des donnees de demonstration ----------

def reference_ids():
    data = json.loads((ROOT / "shared" / "pieces_reference.json").read_text(encoding="utf-8-sig"))
    return {d["id"] for d in data["documents"]}


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name)
def test_sample_files_load_and_use_shared_document_ids(path):
    procedures = load_procedures_from_json(path)
    known = reference_ids()
    for procedure in procedures:
        for document in procedure.required_documents:
            assert document.id in known, (
                f"{path.name} : pièce « {document.id} » absente de pieces_reference.json"
            )


def test_integration_demo_has_one_anomaly_of_each_kind():
    procedures = load_procedures_from_json(
        ROOT / "data" / "sample" / "procedures_demo_integration.json"
    )

    anomalies, missing = analyze_procedures(procedures)

    assert missing == []
    assert sorted(a.type.value for a in anomalies) == [
        "condition_conflict", "deadline_conflict", "validity_conflict",
    ]
    # P4 est independante de P1 : pas de faux positif
    condition = next(a for a in anomalies if a.type == AnomalyType.CONDITION_CONFLICT)
    assert set(condition.procedure_ids) == {"P1", "P3"}
