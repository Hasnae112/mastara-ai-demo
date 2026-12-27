from collections import defaultdict

from shared.models import (
    Anomaly,
    AnomalyType,
    AnomalySeverity,
    Procedure,
    RequiredDocument,
)


def _describe(document: RequiredDocument) -> str:
    """Preuve lisible : valeur de validité et page source si connue."""

    text = f"{document.id} : validity_days = {document.validity_days}"

    if document.source and document.source.pages:
        pages = ", ".join(str(page) for page in document.source.pages)
        text += f" ({document.source.filename}, page {pages})"
    elif document.source:
        text += f" ({document.source.filename})"

    return text


def detect_validity_conflicts(
    procedures: list[Procedure],
) -> list[Anomaly]:
    """
    Détecte les contradictions réelles sur la validité d'une pièce.

    Règle (décision d'équipe) : deux durées différentes ne constituent
    pas automatiquement un conflit, car deux procédures peuvent exiger
    des anciennetés différentes pour une même pièce. On signale
    uniquement le cas d'une MÊME pièce, listée plusieurs fois dans une
    MÊME procédure, avec des `validity_days` différents et tous deux
    renseignés : la procédure se contredit elle-même.

    Une valeur absente (None) n'est jamais une contradiction.
    """

    anomalies: list[Anomaly] = []

    for procedure in procedures:

        by_document: dict[str, list[RequiredDocument]] = defaultdict(list)

        for document in procedure.required_documents:
            if document.validity_days is not None:
                by_document[document.id].append(document)

        for document_id, documents in by_document.items():

            values = {document.validity_days for document in documents}

            if len(values) < 2:
                continue

            anomalies.append(
                Anomaly(
                    id=f"ANOM_VALIDITY_{len(anomalies) + 1:03d}",
                    type=AnomalyType.VALIDITY_CONFLICT,
                    severity=AnomalySeverity.MEDIUM,
                    procedure_ids=[procedure.id],
                    description=(
                        f"La procédure {procedure.id} exige la pièce "
                        f"« {document_id} » avec des durées de validité "
                        f"contradictoires : "
                        f"{', '.join(str(v) for v in sorted(values))} jours."
                    ),
                    evidence=[_describe(document) for document in documents],
                    source=next(
                        (d.source for d in documents if d.source), None
                    ),
                )
            )

    return anomalies
