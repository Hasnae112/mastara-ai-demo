import networkx as nx

from shared.models import (
    Anomaly,
    AnomalyType,
    AnomalySeverity,
)


def detect_circular_dependencies(
    graph: nx.DiGraph,
) -> list[Anomaly]:
    """
    Détecte les dépendances circulaires dans le graphe.

    Une arête A -> B signifie que B dépend de A.
    Chaque cycle détecté devient une anomalie M2.
    """

    anomalies = []
    cycles = list(nx.simple_cycles(graph))

    for index, cycle in enumerate(cycles, start=1):

        cycle_path = cycle + [cycle[0]]
        cycle_description = " -> ".join(cycle_path)

        evidence = []
        source = None

        for i in range(len(cycle)):

            prerequisite_id = cycle[i]
            dependent_id = cycle[(i + 1) % len(cycle)]

            evidence.append(
                f"La procédure {dependent_id} dépend de "
                f"la procédure {prerequisite_id}."
            )

            procedure = graph.nodes[prerequisite_id].get("procedure")

            if source is None and procedure is not None:
                source = procedure.source

        anomalies.append(
            Anomaly(
                id=f"ANOM_CYCLE_{index:03d}",
                type=AnomalyType.CIRCULAR_DEPENDENCY,
                severity=AnomalySeverity.CRITICAL,
                procedure_ids=cycle,
                description=(
                    f"Une dépendance circulaire a été détectée : "
                    f"{cycle_description}"
                ),
                evidence=evidence,
                source=source,
            )
        )

    return anomalies
