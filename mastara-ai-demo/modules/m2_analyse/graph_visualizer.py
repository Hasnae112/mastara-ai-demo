from html import escape

import streamlit as st
import streamlit.components.v1 as components

from pyvis.network import Network

from shared.models import Anomaly, AnomalyType


# Couleur de remplissage selon le statut de la procédure
STATUS_COLORS = {
    "validated": "#2E86DE",  # bleu
    "draft": "#F39C12",      # orange
}

# Couleur de bordure selon la gravité la plus élevée du nœud
SEVERITY_COLORS = {
    "critical": "#8E0000",
    "high": "#E74C3C",
    "medium": "#F1C40F",
    "low": "#7F8C8D",
}
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}

NORMAL_EDGE_COLOR = "#7F8C8D"
CYCLE_EDGE_COLOR = "#E74C3C"


def collect_node_anomalies(
    anomalies: list[Anomaly] | None,
) -> dict[str, list[Anomaly]]:
    """Associe à chaque procédure les anomalies qui la concernent."""

    by_node: dict[str, list[Anomaly]] = {}

    for anomaly in anomalies or []:
        for procedure_id in anomaly.procedure_ids:
            by_node.setdefault(procedure_id, []).append(anomaly)

    return by_node


def worst_severity(anomalies: list[Anomaly]) -> str:
    """Retourne la gravité la plus élevée d'une liste d'anomalies."""

    return max(
        (anomaly.severity.value for anomaly in anomalies),
        key=lambda severity: SEVERITY_RANK.get(severity, -1),
    )


def build_pyvis_html(
    graph,
    anomalies: list[Anomaly] | None = None,
    height: int = 600,
) -> str:
    """
    Construit le HTML PyVis du graphe (sans dépendre de Streamlit,
    ce qui permet de le tester).

    - Remplissage du nœud : statut (bleu validée, orange brouillon).
    - Bordure épaisse colorée : le nœud est concerné par au moins
      une anomalie (couleur = gravité la plus élevée).
    - Arêtes rouges : dépendances faisant partie d'un cycle.
    """

    net = Network(
        height=f"{height}px",
        width="100%",
        directed=True,
        cdn_resources="in_line",
        bgcolor="#FFFFFF",
        font_color="#222222",
    )

    net.barnes_hut()

    node_anomalies = collect_node_anomalies(anomalies)

    cycle_groups = [
        set(zip(ids, ids[1:] + ids[:1]))
        for anomaly in anomalies or []
        for ids in [anomaly.procedure_ids]
        if anomaly.type == AnomalyType.CIRCULAR_DEPENDENCY
    ]

    for node_id, data in graph.nodes(data=True):
        status = data.get("status", "draft")
        fill = STATUS_COLORS.get(status, STATUS_COLORS["draft"])

        tooltip = (
            f"ID : {escape(str(node_id))}<br>Statut : {escape(status)}"
        )

        found = node_anomalies.get(node_id, [])

        if found:
            border = SEVERITY_COLORS[worst_severity(found)]
            border_width = 5
            tooltip += f"<br><b>{len(found)} anomalie(s) :</b>"
            for anomaly in found:
                tooltip += (
                    f"<br>• {escape(anomaly.type.value)} "
                    f"({escape(anomaly.severity.value)})"
                )
        else:
            border = fill
            border_width = 1

        net.add_node(
            node_id,
            label=data.get("name", node_id),
            title=tooltip,
            color={
                "background": fill,
                "border": border,
                "highlight": {"background": fill, "border": border},
            },
            borderWidth=border_width,
            font={"color": "#222222"},
        )

    for source, target in graph.edges():
        in_cycle = graph[source][target].get("cycle", False) or any(
            (source, target) in group
            for group in cycle_groups
        )

        net.add_edge(
            source,
            target,
            arrows="to",
            title="Dépendance dans un cycle" if in_cycle else graph[source][target].get("label", "Prérequis"),
            color=CYCLE_EDGE_COLOR if in_cycle else NORMAL_EDGE_COLOR,
            width=3 if in_cycle else 1,
        )

    return net.generate_html()


def render_dependency_graph(
    graph,
    anomalies: list[Anomaly] | None = None,
    height: int = 600,
):
    """
    Affiche le graphe des dépendances avec PyVis dans Streamlit.
    Une flèche A -> B signifie que B dépend de A.
    """

    html = build_pyvis_html(graph, anomalies, height)

    # components.html est la méthode d'affichage éprouvée pour PyVis.
    # Elle est signalée comme obsolète dans les versions récentes de
    # Streamlit : en cas d'échec, on bascule sur st.iframe.
    try:
        components.html(html, height=height, scrolling=True)
    except Exception:
        st.iframe(html, height=height)
