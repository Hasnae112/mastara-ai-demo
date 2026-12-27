from shared.models import (
    Procedure,
    Anomaly,
    AnomalyType,
    AnomalySeverity,
)


def detect_deadline_conflicts(
    procedures: list[Procedure],
) -> list[Anomaly]:
    """
    Detecte les procedures dont la duree estimee depasse
    le delai maximal reglementaire.

    Une anomalie n'est creee que si les deux informations
    sont disponibles.
    """

    anomalies = []

    for procedure in procedures:

        processing_days = procedure.processing_days
        deadline_days = procedure.deadline_days

        # Ignorer les informations manquantes
        if processing_days is None or deadline_days is None:
            continue

        # La duree estimee depasse le delai autorise
        if processing_days > deadline_days:

            anomalies.append(
                Anomaly(
                    id=f"ANOM_DEADLINE_{len(anomalies) + 1:03d}",
                    type=AnomalyType.DEADLINE_CONFLICT,
                    severity=AnomalySeverity.HIGH,
                    procedure_ids=[procedure.id],
                    description=(
                        f"La duree estimee de traitement "
                        f"({processing_days} jours) depasse "
                        f"le delai maximal reglementaire "
                        f"({deadline_days} jours) pour "
                        f"{procedure.name}."
                    ),
                    evidence=[
                        f"processing_days = {processing_days}",
                        f"deadline_days = {deadline_days}",
                    ],
                    source=procedure.source,
                )
            )

    return anomalies
