from itertools import combinations

import networkx as nx

from shared.models import (
    Procedure,
    Anomaly,
    AnomalyType,
    AnomalySeverity,
)


SUPPORTED_OPERATORS = {">=", ">", "<=", "<", "=="}

# Les autres modules écrivent parfois les opérateurs en lettres
# (catalogue M3, sorties de M1). On les ramène aux symboles.
OPERATOR_ALIASES = {
    "eq": "==", "equal": "==", "equals": "==", "=": "==",
    "gt": ">", "gte": ">=", "ge": ">=",
    "lt": "<", "lte": "<=", "le": "<=",
}


def normalize_operator(operator) -> str:
    """Ramène un opérateur (symbole ou mot) à sa forme symbolique."""

    text = str(operator).strip().lower()
    return OPERATOR_ALIASES.get(text, text)


def to_number(value):
    """
    Convertit une valeur de condition en nombre, ou retourne None.

    Accepte les nombres et les textes numériques ("18", "18,5").
    Les booléens et les textes non numériques (ex. "marocaine")
    ne sont pas comparables : None.
    """

    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        return value

    if isinstance(value, str):
        try:
            return float(value.strip().replace(",", "."))
        except ValueError:
            return None

    return None


def get_interval(condition):
    """
    Convertit une condition numerique en intervalle.

    Exemple :
        age >= 18 devient [18, +infini[
        age < 16 devient ]-infini, 16[
    """

    operator = normalize_operator(condition.operator)

    if operator not in SUPPORTED_OPERATORS:
        return None

    value = to_number(condition.value)

    if value is None:
        return None

    if operator == ">=":
        return (value, True, None, False)

    if operator == ">":
        return (value, False, None, False)

    if operator == "<=":
        return (None, False, value, True)

    if operator == "<":
        return (None, False, value, False)

    if operator == "==":
        return (value, True, value, True)

    return None


def intervals_are_incompatible(interval_a, interval_b):
    """
    Retourne True si deux intervalles n'ont aucune valeur commune.
    """

    lower_a, lower_inc_a, upper_a, upper_inc_a = interval_a
    lower_b, lower_inc_b, upper_b, upper_inc_b = interval_b

    # Trouver la borne inferieure la plus restrictive
    if lower_a is None:
        lower, lower_inc = lower_b, lower_inc_b
    elif lower_b is None:
        lower, lower_inc = lower_a, lower_inc_a
    elif lower_a > lower_b:
        lower, lower_inc = lower_a, lower_inc_a
    elif lower_b > lower_a:
        lower, lower_inc = lower_b, lower_inc_b
    else:
        lower = lower_a
        lower_inc = lower_inc_a and lower_inc_b

    # Trouver la borne superieure la plus restrictive
    if upper_a is None:
        upper, upper_inc = upper_b, upper_inc_b
    elif upper_b is None:
        upper, upper_inc = upper_a, upper_inc_a
    elif upper_a < upper_b:
        upper, upper_inc = upper_a, upper_inc_a
    elif upper_b < upper_a:
        upper, upper_inc = upper_b, upper_inc_b
    else:
        upper = upper_a
        upper_inc = upper_inc_a and upper_inc_b

    if lower is None or upper is None:
        return False

    if lower > upper:
        return True

    if lower == upper and not (lower_inc and upper_inc):
        return True

    return False



def procedures_are_related(
    graph: nx.DiGraph,
    id_a: str,
    id_b: str,
) -> bool:
    """
    Retourne True si l'une des procédures dépend, directement
    ou indirectement, de l'autre.

    Le test fonctionne dans les deux sens : il ne dépend donc
    pas de la convention de direction des arêtes du graphe.
    """

    if id_a not in graph or id_b not in graph:
        return False

    return nx.has_path(graph, id_a, id_b) or nx.has_path(
        graph, id_b, id_a
    )


def detect_condition_conflicts(
    procedures: list[Procedure],
    graph: nx.DiGraph | None = None,
) -> list[Anomaly]:
    """
    Détecte les conditions numériques incompatibles :
    - au sein d'une même procédure ;
    - entre deux procédures différentes.

    Deux procédures sont comparées uniquement si elles font
    partie du même parcours, c'est-à-dire si l'une dépend de
    l'autre (directement ou indirectement). Sans cette
    restriction, deux procédures indépendantes (par exemple
    "age < 18" et "age >= 18") seraient signalées à tort.

    Si aucun graphe n'est fourni, toutes les procédures sont
    comparées entre elles (ancien comportement).
    """

    anomalies = []
    anomaly_index = 1

    # Construire toutes les paires de conditions à comparer.
    condition_pairs = []

    # 1. Comparer les conditions d'une même procédure.
    for procedure in procedures:
        for condition_a, condition_b in combinations(
            procedure.conditions, 2
        ):
            condition_pairs.append(
                (procedure, condition_a, procedure, condition_b)
            )

    # 2. Comparer les conditions de procédures différentes.
    for procedure_a, procedure_b in combinations(procedures, 2):

        if graph is not None and not procedures_are_related(
            graph, procedure_a.id, procedure_b.id
        ):
            continue

        for condition_a in procedure_a.conditions:
            for condition_b in procedure_b.conditions:
                condition_pairs.append(
                    (procedure_a, condition_a, procedure_b, condition_b)
                )

    # 3. Analyser toutes les paires.
    for procedure_a, condition_a, procedure_b, condition_b in condition_pairs:

        if condition_a.field != condition_b.field:
            continue

        interval_a = get_interval(condition_a)
        interval_b = get_interval(condition_b)

        if interval_a is None or interval_b is None:
            continue

        if not intervals_are_incompatible(interval_a, interval_b):
            continue

        evidence = [
            f"{procedure_a.id}: {condition_a.text}",
            f"{procedure_b.id}: {condition_b.text}",
        ]

        if condition_a.source:
            evidence.append(
                f"Source A: {condition_a.source.filename}, "
                f"pages {condition_a.source.pages}"
            )

        if condition_b.source:
            evidence.append(
                f"Source B: {condition_b.source.filename}, "
                f"pages {condition_b.source.pages}"
            )

        procedure_ids = list(
            dict.fromkeys([procedure_a.id, procedure_b.id])
        )

        anomalies.append(
            Anomaly(
                id=f"ANOM_CONDITION_{anomaly_index:03d}",
                type=AnomalyType.CONDITION_CONFLICT,
                severity=AnomalySeverity.HIGH,
                procedure_ids=procedure_ids,
                description=(
                    f"Conditions incompatibles pour le champ "
                    f"'{condition_a.field}' entre "
                    f"{procedure_a.id} et {procedure_b.id}."
                ),
                evidence=evidence,
                source=condition_a.source or condition_b.source,
            )
        )

        anomaly_index += 1

    return anomalies
