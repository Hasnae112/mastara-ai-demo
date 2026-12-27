
import pytest

from shared.models import (
    Procedure,
    Condition,
    AnomalyType,
    Source,
    RequiredDocument,
)
from modules.m2_analyse.graph_builder import build_dependency_graph
from modules.m2_analyse.anomaly_detector import detect_circular_dependencies
from modules.m2_analyse.condition_detector import detect_condition_conflicts
from modules.m2_analyse.deadline_detector import detect_deadline_conflicts
from modules.m2_analyse.analyzer import analyze_procedures
from modules.m2_analyse.validity_detector import detect_validity_conflicts


# Test 1 : construction du graphe
def test_build_dependency_graph():
    a = Procedure(id="A", name="Procedure A")
    b = Procedure(
        id="B",
        name="Procedure B",
        prerequisites=["A"]
    )

    graph, missing = build_dependency_graph([a, b])

    assert graph.number_of_nodes() == 2
    assert graph.has_edge("A", "B")
    assert missing == []


# Test 2 : prerequis inexistant
def test_missing_prerequisite():
    a = Procedure(
        id="A",
        name="Procedure A",
        prerequisites=["UNKNOWN"]
    )

    graph, missing = build_dependency_graph([a])

    assert missing == [("A", "UNKNOWN")]


# Test 3 : detection d'un cycle
def test_detect_circular_dependency():
    a = Procedure(id="A", name="A", prerequisites=["C"])
    b = Procedure(id="B", name="B", prerequisites=["A"])
    c = Procedure(id="C", name="C", prerequisites=["B"])

    graph, _ = build_dependency_graph([a, b, c])
    anomalies = detect_circular_dependencies(graph)

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CIRCULAR_DEPENDENCY


# Test 4 : detection d'un conflit de conditions
def test_detect_condition_conflict():
    a = Procedure(
        id="A",
        name="A",
        conditions=[
            Condition(
                field="age",
                operator=">=",
                value=18,
                text="Age minimum 18"
            )
        ]
    )

    b = Procedure(
        id="B",
        name="B",
        conditions=[
            Condition(
                field="age",
                operator="<",
                value=16,
                text="Age inferieur a 16"
            )
        ]
    )

    anomalies = detect_condition_conflicts([a, b])

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CONDITION_CONFLICT


# Test 5 : detection d'un conflit de delais
def test_detect_deadline_conflict():
    procedure = Procedure(
        id="A",
        name="Autorisation",
        processing_days=20,
        deadline_days=15
    )

    anomalies = detect_deadline_conflicts([procedure])

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.DEADLINE_CONFLICT


# Test 6 : fonctionnement du moteur central
def test_analyze_procedures():
    a = Procedure(
        id="A",
        name="Procedure A",
        processing_days=20,
        deadline_days=15
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        conditions=[
            Condition(
                field="age",
                operator=">=",
                value=18,
                text="Age minimum 18"
            )
        ]
    )

    # C depend de B : les deux conditions s'appliquent au meme parcours
    c = Procedure(
        id="C",
        name="Procedure C",
        prerequisites=["B"],
        conditions=[
            Condition(
                field="age",
                operator="<",
                value=16,
                text="Age inferieur a 16"
            )
        ]
    )

    anomalies, missing = analyze_procedures([a, b, c])

    detected_types = {anomaly.type for anomaly in anomalies}

    assert len(anomalies) == 2
    assert AnomalyType.CONDITION_CONFLICT in detected_types
    assert AnomalyType.DEADLINE_CONFLICT in detected_types
    assert missing == []


# Test 7 : identifiants de procedures dupliques
def test_duplicate_procedure_ids():
    a = Procedure(id="A", name="Procedure A")
    b = Procedure(id="A", name="Procedure B")

    with pytest.raises(ValueError):
        build_dependency_graph([a, b])

# Test 8 : deux conditions compatibles
def test_compatible_conditions():
    a = Procedure(
        id="A",
        name="A",
        conditions=[
            Condition(field="age", operator=">=", value=18, text="Age >= 18")
        ]
    )

    b = Procedure(
        id="B",
        name="B",
        conditions=[
            Condition(field="age", operator=">=", value=21, text="Age >= 21")
        ]
    )

    assert detect_condition_conflicts([a, b]) == []


# Test 9 : deux intervalles qui se touchent avec bornes inclusives
def test_compatible_conditions_at_boundary():
    a = Procedure(
        id="A",
        name="A",
        conditions=[
            Condition(field="age", operator=">=", value=18, text="Age >= 18")
        ]
    )

    b = Procedure(
        id="B",
        name="B",
        conditions=[
            Condition(field="age", operator="<=", value=18, text="Age <= 18")
        ]
    )

    assert detect_condition_conflicts([a, b]) == []


# Test 10 : deux intervalles qui se touchent sans valeur commune
def test_conflict_at_exclusive_boundary():
    a = Procedure(
        id="A",
        name="A",
        conditions=[
            Condition(field="age", operator=">", value=18, text="Age > 18")
        ]
    )

    b = Procedure(
        id="B",
        name="B",
        conditions=[
            Condition(field="age", operator="<=", value=18, text="Age <= 18")
        ]
    )

    anomalies = detect_condition_conflicts([a, b])

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CONDITION_CONFLICT


# Test 11 : champs differents
def test_different_fields_no_conflict():
    a = Procedure(
        id="A",
        name="A",
        conditions=[
            Condition(field="age", operator=">=", value=18, text="Age >= 18")
        ]
    )

    b = Procedure(
        id="B",
        name="B",
        conditions=[
            Condition(field="income", operator="<", value=10000, text="Income < 10000")
        ]
    )

    assert detect_condition_conflicts([a, b]) == []


# Test 12 : operateur non pris en charge
def test_unsupported_operator_ignored():
    a = Procedure(
        id="A",
        name="A",
        conditions=[
            Condition(field="age", operator="!=", value=18, text="Age different de 18")
        ]
    )

    b = Procedure(
        id="B",
        name="B",
        conditions=[
            Condition(field="age", operator=">=", value=18, text="Age >= 18")
        ]
    )

    assert detect_condition_conflicts([a, b]) == []
def test_cycle_evidence_direction():
    a = Procedure(id="A", name="A", prerequisites=["C"])
    b = Procedure(id="B", name="B", prerequisites=["A"])
    c = Procedure(id="C", name="C", prerequisites=["B"])

    graph, _ = build_dependency_graph([a, b, c])
    anomalies = detect_circular_dependencies(graph)

    assert len(anomalies) == 1

    expected_evidence = {
        "La procédure B dépend de la procédure A.",
        "La procédure C dépend de la procédure B.",
        "La procédure A dépend de la procédure C.",
    }

    assert set(anomalies[0].evidence) == expected_evidence


def test_cycle_preserves_procedure_source():
    source = Source(
        filename="procedure_A.pdf",
        pages=[2],
        excerpt="Extrait de la procédure A",
    )

    a = Procedure(
        id="A",
        name="A",
        prerequisites=["C"],
        source=source,
    )
    b = Procedure(id="B", name="B", prerequisites=["A"])
    c = Procedure(id="C", name="C", prerequisites=["B"])

    graph, _ = build_dependency_graph([a, b, c])
    anomalies = detect_circular_dependencies(graph)

    assert len(anomalies) == 1
    assert anomalies[0].source == source
def test_missing_prerequisite_does_not_create_edge():
    a = Procedure(
        id="A",
        name="Procedure A",
        prerequisites=["UNKNOWN"],
    )

    graph, missing = build_dependency_graph([a])

    assert missing == [("A", "UNKNOWN")]
    assert graph.number_of_nodes() == 1
    assert not graph.has_edge("UNKNOWN", "A")
def test_self_dependency_detected_as_cycle():
    a = Procedure(
        id="A",
        name="Procedure A",
        prerequisites=["A"],
    )

    graph, missing = build_dependency_graph([a])
    anomalies = detect_circular_dependencies(graph)

    assert missing == []
    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CIRCULAR_DEPENDENCY
    assert "La procédure A dépend de la procédure A." in anomalies[0].evidence
def test_duplicate_prerequisites_create_only_one_edge():
    a = Procedure(id="A", name="Procedure A")

    b = Procedure(
        id="B",
        name="Procedure B",
        prerequisites=["A", "A"],
    )

    graph, missing = build_dependency_graph([a, b])

    assert graph.number_of_edges() == 1
    assert graph.has_edge("A", "B")
    assert missing == []
# Test 17 : intégration des cycles et prérequis introuvables
def test_analyzer_detects_cycles_and_missing_prerequisites():
    a = Procedure(
        id="A",
        name="Procedure A",
        prerequisites=["B"],
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        prerequisites=["A"],
    )

    c = Procedure(
        id="C",
        name="Procedure C",
        prerequisites=["UNKNOWN"],
    )

    anomalies, missing = analyze_procedures([a, b, c])

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CIRCULAR_DEPENDENCY

    assert missing == [("C", "UNKNOWN")]
# Test 19 : identifiants des anomalies uniques
def test_analyzer_returns_unique_anomaly_ids():
    a = Procedure(
        id="A",
        name="Procedure A",
        processing_days=20,
        deadline_days=10,
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        processing_days=30,
        deadline_days=15,
    )

    anomalies, _ = analyze_procedures([a, b])

    anomaly_ids = [anomaly.id for anomaly in anomalies]

    assert len(anomaly_ids) == len(set(anomaly_ids))
# Test 20 : conditions incompatibles dans une meme procedure
def test_condition_conflict_within_same_procedure():
    procedure = Procedure(
        id="A",
        name="Procedure A",
        conditions=[
            Condition(
                field="age",
                operator=">=",
                value=18,
                text="Age minimum 18",
            ),
            Condition(
                field="age",
                operator="<",
                value=16,
                text="Age inferieur a 16",
            ),
        ],
    )

    anomalies = detect_condition_conflicts([procedure])

    assert len(anomalies) == 1
    assert anomalies[0].type == AnomalyType.CONDITION_CONFLICT
    assert anomalies[0].procedure_ids == ["A"]
# Test 21 : deux durees de validite differentes
# ne constituent pas automatiquement un conflit
def test_different_validity_periods_are_not_automatically_conflicts():
    a = Procedure(
        id="A",
        name="Procedure A",
        required_documents=[
            RequiredDocument(
                id="certificat_residence",
                name="Certificat de residence",
                validity_days=30,
            )
        ],
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        required_documents=[
            RequiredDocument(
                id="certificat_residence",
                name="Certificat de residence",
                validity_days=90,
            )
        ],
    )

    anomalies = detect_validity_conflicts([a, b])

    assert anomalies == []


# Test 22 : une validite non limitee (None)
# ne constitue pas automatiquement un conflit
def test_none_validity_period_is_not_a_conflict():
    a = Procedure(
        id="A",
        name="Procedure A",
        required_documents=[
            RequiredDocument(
                id="certificat_residence",
                name="Certificat de residence",
                validity_days=30,
            )
        ],
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        required_documents=[
            RequiredDocument(
                id="certificat_residence",
                name="Certificat de residence",
                validity_days=None,
            )
        ],
    )

    anomalies = detect_validity_conflicts([a, b])

    assert anomalies == []


# Test 23 : deux types de documents differents
# ne doivent pas etre compares
def test_different_document_types_are_not_compared():
    a = Procedure(
        id="A",
        name="Procedure A",
        required_documents=[
            RequiredDocument(
                id="certificat_residence",
                name="Certificat de residence",
                validity_days=30,
            )
        ],
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        required_documents=[
            RequiredDocument(
                id="carte_identite",
                name="Carte d'identite",
                validity_days=90,
            )
        ],
    )

    anomalies = detect_validity_conflicts([a, b])

    assert anomalies == []

# Test 24 : duree estimee inferieure au delai maximal
def test_processing_days_below_deadline():
    procedure = Procedure(
        id="A",
        name="Procedure A",
        processing_days=5,
        deadline_days=10,
    )

    anomalies = detect_deadline_conflicts([procedure])

    assert anomalies == []


# Test 25 : duree estimee egale au delai maximal
def test_processing_days_equal_deadline():
    procedure = Procedure(
        id="A",
        name="Procedure A",
        processing_days=10,
        deadline_days=10,
    )

    anomalies = detect_deadline_conflicts([procedure])

    assert anomalies == []


# Test 26 : information de delai manquante
def test_missing_deadline_information():
    a = Procedure(
        id="A",
        name="Procedure A",
        processing_days=20,
        deadline_days=None,
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        processing_days=None,
        deadline_days=10,
    )

    anomalies = detect_deadline_conflicts([a, b])

    assert anomalies == []


# Test 27 : plusieurs procedures depassent leur delai
def test_multiple_deadline_conflicts():
    a = Procedure(
        id="A",
        name="Procedure A",
        processing_days=20,
        deadline_days=10,
    )

    b = Procedure(
        id="B",
        name="Procedure B",
        processing_days=30,
        deadline_days=15,
    )

    anomalies = detect_deadline_conflicts([a, b])

    assert len(anomalies) == 2
    assert anomalies[0].procedure_ids == ["A"]
    assert anomalies[1].procedure_ids == ["B"]
    assert anomalies[0].id != anomalies[1].id
