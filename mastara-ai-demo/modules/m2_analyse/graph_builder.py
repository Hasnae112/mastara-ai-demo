import networkx as nx

from shared.models import Procedure


def build_dependency_graph(
    procedures: list[Procedure],
) -> tuple[nx.DiGraph, list[tuple[str, str]]]:
    """
    Construit un graphe orienté à partir des procédures.

    Une arête A -> B signifie que B nécessite A.

    Retourne :
        - Le graphe des dépendances.
        - La liste des prérequis introuvables sous la forme
          (procedure_id, missing_prerequisite_id).
    """

    graph = nx.DiGraph()
    unresolved_prerequisites = []

    # 1. Vérifier les identifiants et ajouter les procédures
    for procedure in procedures:
        if procedure.id in graph:
            raise ValueError(
                f"Identifiant de procédure dupliqué : {procedure.id}"
            )

        graph.add_node(
            procedure.id,
            name=procedure.name,
            status=procedure.status.value,
            procedure=procedure,
        )

    # 2. Ajouter les dépendances
    for procedure in procedures:
        for prerequisite_id in procedure.prerequisites:

            # Un prérequis doit correspondre à une procédure existante
            if prerequisite_id not in graph:
                unresolved_prerequisites.append(
                    (procedure.id, prerequisite_id)
                )
                continue

            # Le prérequis doit être réalisé avant la procédure
            graph.add_edge(
                prerequisite_id,
                procedure.id,
                relation="prerequisite",
            )

    return graph, unresolved_prerequisites
