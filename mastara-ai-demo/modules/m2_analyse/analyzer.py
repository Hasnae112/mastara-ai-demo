from dataclasses import dataclass, field

import networkx as nx

from shared.models import Procedure, Anomaly

from modules.m2_analyse.graph_builder import build_dependency_graph
from modules.m2_analyse.anomaly_detector import (
    detect_circular_dependencies,
)
from modules.m2_analyse.condition_detector import (
    detect_condition_conflicts,
)
from modules.m2_analyse.validity_detector import (
    detect_validity_conflicts,
)
from modules.m2_analyse.deadline_detector import (
    detect_deadline_conflicts,
)


@dataclass
class AnalysisResult:
    """Résultat complet d'une analyse M2."""

    graph: nx.DiGraph
    anomalies: list[Anomaly] = field(default_factory=list)
    # Prérequis absents de tout le catalogue (donnée manquante)
    unresolved_prerequisites: list[tuple[str, str]] = field(
        default_factory=list
    )
    # Prérequis qui existent dans le catalogue mais ont été exclus
    # de l'analyse (par exemple brouillons filtrés)
    excluded_prerequisites: list[tuple[str, str]] = field(
        default_factory=list
    )


def run_analysis(
    procedures: list[Procedure],
    catalog: list[Procedure] | None = None,
) -> AnalysisResult:
    """
    Lance l'analyse globale et retourne aussi le graphe,
    pour éviter de le reconstruire dans l'interface.

    `catalog` est la liste complète des procédures chargées, avant
    tout filtre. Elle permet de ne pas déclarer "introuvable" un
    prérequis qui existe mais que le filtre a exclu de l'analyse.
    """

    graph, unresolved = build_dependency_graph(procedures)

    unresolved_prerequisites = unresolved
    excluded_prerequisites: list[tuple[str, str]] = []

    if catalog is not None:
        catalog_ids = {procedure.id for procedure in catalog}
        unresolved_prerequisites = [
            pair for pair in unresolved if pair[1] not in catalog_ids
        ]
        excluded_prerequisites = [
            pair for pair in unresolved if pair[1] in catalog_ids
        ]

    anomalies: list[Anomaly] = []
    anomalies.extend(detect_circular_dependencies(graph))
    anomalies.extend(detect_condition_conflicts(procedures, graph))
    anomalies.extend(detect_validity_conflicts(procedures))
    anomalies.extend(detect_deadline_conflicts(procedures))

    return AnalysisResult(
        graph=graph,
        anomalies=anomalies,
        unresolved_prerequisites=unresolved_prerequisites,
        excluded_prerequisites=excluded_prerequisites,
    )


def analyze_procedures(
    procedures: list[Procedure],
) -> tuple[list[Anomaly], list[tuple[str, str]]]:
    """
    Version compatible avec l'ancienne interface.

    Retourne :
        - La liste de toutes les anomalies detectees.
        - La liste des prerequis introuvables.
    """

    result = run_analysis(procedures)
    return result.anomalies, result.unresolved_prerequisites
