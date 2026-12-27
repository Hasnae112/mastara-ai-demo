"""Tests : les conflits de conditions ne concernent que des procedures liees."""

from shared.models import Procedure, Condition, AnomalyType
from modules.m2_analyse.analyzer import analyze_procedures, run_analysis
from modules.m2_analyse.graph_builder import build_dependency_graph
from modules.m2_analyse.condition_detector import (
    detect_condition_conflicts,
    procedures_are_related,
)


def age_condition(operator, value):
    return Condition(
        field="age",
        operator=operator,
        value=value,
        text=f"age {operator} {value}",
    )


def test_unrelated_procedures_are_not_compared():
    a = Procedure(id="A", name="Carte jeune", conditions=[age_condition("<", 18)])
    b = Procedure(id="B", name="Permis", conditions=[age_condition(">=", 18)])

    anomalies, _ = analyze_procedures([a, b])

    assert anomalies == []


def test_direct_dependency_is_compared():
    a = Procedure(id="A", name="A", conditions=[age_condition(">=", 18)])
    b = Procedure(
        id="B", name="B", prerequisites=["A"],
        conditions=[age_condition("<", 16)],
    )

    anomalies, _ = analyze_procedures([a, b])

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CONDITION_CONFLICT
    assert set(anomalies[0].procedure_ids) == {"A", "B"}


def test_indirect_dependency_is_compared():
    # C -> B -> A : A et C sont liees meme sans lien direct
    a = Procedure(id="A", name="A", conditions=[age_condition(">=", 18)])
    b = Procedure(id="B", name="B", prerequisites=["A"])
    c = Procedure(
        id="C", name="C", prerequisites=["B"],
        conditions=[age_condition("<", 16)],
    )

    anomalies, _ = analyze_procedures([a, b, c])

    assert len(anomalies) == 1
    assert set(anomalies[0].procedure_ids) == {"A", "C"}


def test_same_branch_but_siblings_are_not_compared():
    # B et C dependent toutes deux de A, mais pas l'une de l'autre
    a = Procedure(id="A", name="A")
    b = Procedure(
        id="B", name="B", prerequisites=["A"],
        conditions=[age_condition("<", 18)],
    )
    c = Procedure(
        id="C", name="C", prerequisites=["A"],
        conditions=[age_condition(">=", 18)],
    )

    anomalies, _ = analyze_procedures([a, b, c])

    assert anomalies == []


def test_conflict_inside_one_procedure_still_detected():
    a = Procedure(
        id="A", name="A",
        conditions=[age_condition(">=", 18), age_condition("<", 16)],
    )

    anomalies, _ = analyze_procedures([a])

    assert len(anomalies) == 1


def test_without_graph_all_procedures_are_compared():
    a = Procedure(id="A", name="A", conditions=[age_condition("<", 18)])
    b = Procedure(id="B", name="B", conditions=[age_condition(">=", 18)])

    assert len(detect_condition_conflicts([a, b])) == 1


def test_relation_does_not_depend_on_edge_direction():
    a = Procedure(id="A", name="A")
    b = Procedure(id="B", name="B", prerequisites=["A"])
    graph, _ = build_dependency_graph([a, b])

    assert procedures_are_related(graph, "A", "B")
    assert procedures_are_related(graph, "B", "A")
    assert not procedures_are_related(graph, "A", "UNKNOWN")


def test_run_analysis_returns_graph():
    a = Procedure(id="A", name="A")
    b = Procedure(id="B", name="B", prerequisites=["A", "X"])

    result = run_analysis([a, b])

    assert result.graph.number_of_nodes() == 2
    assert result.graph.number_of_edges() == 1
    assert result.unresolved_prerequisites == [("B", "X")]
