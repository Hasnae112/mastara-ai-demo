"""Tests : lecture des fichiers JSON, filtre de procedures et mise en evidence."""

import json

import pytest

from shared.models import (
    Anomaly,
    AnomalyType,
    AnomalySeverity,
    Procedure,
    ProcedureStatus,
)
from modules.m2_analyse.analyzer import run_analysis
from modules.m2_analyse.data_loader import (
    ProcedureLoadError,
    load_procedures_from_json,
)
from modules.m2_analyse.graph_builder import build_dependency_graph
from modules.m2_analyse.graph_visualizer import (
    CYCLE_EDGE_COLOR,
    SEVERITY_COLORS,
    build_pyvis_html,
    collect_node_anomalies,
    worst_severity,
)


def write(tmp_path, content, name="procedures.json", mode="w", **kwargs):
    path = tmp_path / name
    with open(path, mode, **kwargs) as file:
        file.write(content)
    return path


# ---------- Gestion des erreurs JSON ----------

def test_loader_valid_file(tmp_path):
    path = write(tmp_path, json.dumps([{"id": "A", "name": "A"}]))
    assert [p.id for p in load_procedures_from_json(path)] == ["A"]


def test_loader_empty_list_is_valid(tmp_path):
    path = write(tmp_path, "[]")
    assert load_procedures_from_json(path) == []


def test_loader_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_procedures_from_json(tmp_path / "absent.json")


def test_loader_invalid_json_reports_line(tmp_path):
    path = write(tmp_path, '[\n  {"id": "A", "name": "A"},\n  {"id": ]\n')

    with pytest.raises(ProcedureLoadError) as error:
        load_procedures_from_json(path)

    assert "JSON invalide" in str(error.value)
    assert "ligne 3" in str(error.value)


def test_loader_top_level_must_be_list(tmp_path):
    path = write(tmp_path, '{"id": "A", "name": "A"}')

    with pytest.raises(ProcedureLoadError) as error:
        load_procedures_from_json(path)

    assert "liste" in str(error.value)


def test_loader_reports_all_invalid_procedures(tmp_path):
    data = [
        {"id": "A", "name": "A"},
        {"id": "B"},                                  # nom manquant
        {"id": "C", "name": "C", "status": "oops"},   # statut invalide
    ]
    path = write(tmp_path, json.dumps(data))

    with pytest.raises(ProcedureLoadError) as error:
        load_procedures_from_json(path)

    message = str(error.value)
    assert "n°2" in message and "« B »" in message
    assert "n°3" in message and "status" in message


def test_loader_unknown_field_is_rejected(tmp_path):
    path = write(tmp_path, json.dumps([{"id": "A", "name": "A", "foo": 1}]))

    with pytest.raises(ProcedureLoadError):
        load_procedures_from_json(path)


def test_loader_item_that_is_not_an_object(tmp_path):
    path = write(tmp_path, json.dumps(["texte"]))

    with pytest.raises(ProcedureLoadError):
        load_procedures_from_json(path)


def test_loader_bad_encoding(tmp_path):
    path = tmp_path / "latin1.json"
    path.write_bytes('[{"id": "A", "name": "Résidence"}]'.encode("latin-1"))

    with pytest.raises(ProcedureLoadError) as error:
        load_procedures_from_json(path)

    assert "UTF-8" in str(error.value)


def test_loader_error_is_a_value_error(tmp_path):
    path = write(tmp_path, "pas du json")

    with pytest.raises(ValueError):
        load_procedures_from_json(path)


# ---------- Filtre des procedures validees ----------

def make_catalog():
    return [
        Procedure(id="A", name="A", status=ProcedureStatus.DRAFT),
        Procedure(
            id="B", name="B", status=ProcedureStatus.VALIDATED,
            prerequisites=["A", "X"],
        ),
    ]


def test_filtered_draft_prerequisite_is_not_reported_as_missing():
    catalog = make_catalog()
    validated = [p for p in catalog if p.status == ProcedureStatus.VALIDATED]

    result = run_analysis(validated, catalog=catalog)

    # X n'existe nulle part : vraiment introuvable
    assert result.unresolved_prerequisites == [("B", "X")]
    # A existe mais est un brouillon exclu : pas un prerequis introuvable
    assert result.excluded_prerequisites == [("B", "A")]


def test_without_catalog_behaviour_is_unchanged():
    validated = [make_catalog()[1]]

    result = run_analysis(validated)

    assert set(result.unresolved_prerequisites) == {("B", "A"), ("B", "X")}
    assert result.excluded_prerequisites == []


# ---------- Mise en evidence des noeuds ----------

def cycle_anomaly():
    return Anomaly(
        id="ANOM_CYCLE_001",
        type=AnomalyType.CIRCULAR_DEPENDENCY,
        severity=AnomalySeverity.CRITICAL,
        procedure_ids=["A", "B"],
        description="Cycle",
        evidence=["A -> B", "B -> A"],
    )


def test_collect_node_anomalies_and_worst_severity():
    low = Anomaly(
        id="X", type=AnomalyType.DEADLINE_CONFLICT,
        severity=AnomalySeverity.LOW, procedure_ids=["A"],
        description="d", evidence=["e"],
    )
    by_node = collect_node_anomalies([cycle_anomaly(), low])

    assert set(by_node) == {"A", "B"}
    assert len(by_node["A"]) == 2
    assert worst_severity(by_node["A"]) == "critical"
    assert worst_severity(by_node["B"]) == "critical"


def test_html_highlights_nodes_and_cycle_edges():
    procedures = [
        Procedure(id="A", name="A", prerequisites=["B"]),
        Procedure(id="B", name="B", prerequisites=["A"]),
        Procedure(id="C", name="C", prerequisites=["A"]),
    ]
    graph, _ = build_dependency_graph(procedures)

    html = build_pyvis_html(graph, [cycle_anomaly()])

    assert SEVERITY_COLORS["critical"] in html
    assert CYCLE_EDGE_COLOR in html
    assert "anomalie(s)" in html


def test_html_without_anomalies_has_no_alert_colors():
    graph, _ = build_dependency_graph(
        [Procedure(id="A", name="A"), Procedure(id="B", name="B", prerequisites=["A"])]
    )

    html = build_pyvis_html(graph, [])

    assert SEVERITY_COLORS["critical"] not in html
    assert CYCLE_EDGE_COLOR not in html


def test_html_escapes_procedure_ids_in_tooltips():
    graph, _ = build_dependency_graph([Procedure(id="<b>X</b>", name="X")])

    html = build_pyvis_html(graph, [])

    assert "ID : <b>X</b>" not in html
