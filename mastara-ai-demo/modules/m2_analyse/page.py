from pathlib import Path

import streamlit as st

from modules.m2_analyse.data_loader import (
    ProcedureLoadError,
    load_procedures_from_json,
)
from modules.m2_analyse.analyzer import run_analysis
from modules.m2_analyse.graph_visualizer import render_dependency_graph
from shared.models import ProcedureStatus


BASE_DIR = Path(__file__).resolve().parents[2]
SAMPLE_DIR = BASE_DIR / "data" / "sample"


def m1_catalog_path() -> Path:
    """Catalogue des procédures validées dans M1 (lu aussi par M3)."""

    try:
        from modules.m1_extraction.catalog import catalog_path
        return catalog_path()
    except ImportError:
        return BASE_DIR / "data" / "processed" / "procedures.json"


def load_m1_catalog() -> list:
    try:
        from modules.m1_extraction.catalog import load_catalog
        return load_catalog()
    except ImportError:
        return []

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
TYPE_LABELS = {
    "circular_dependency": "Dépendance circulaire",
    "validity_conflict": "Conflit de validité",
    "deadline_conflict": "Conflit de délai",
    "condition_conflict": "Conflit de conditions",
}
SEVERITY_ICON = {
    "critical": "🔴",
    "high": "🟠",
    "medium": "🟡",
    "low": "🔵",
}


def show_anomaly(anomaly):
    """Affiche une anomalie avec ses preuves et sa source."""

    severity = anomaly.severity.value
    icon = SEVERITY_ICON.get(severity, "⚪")
    type_label = TYPE_LABELS.get(anomaly.type.value, anomaly.type.value)
    title = (
        f"{icon} {type_label} · gravité {severity} — "
        f"{', '.join(anomaly.procedure_ids)}"
    )

    with st.expander(title):
        st.markdown(
            f"**Type :** {type_label} (`{anomaly.type.value}`)  \n"
            f"**Gravité :** {severity}  \n"
            f"**Procédures concernées :** "
            f"{', '.join(anomaly.procedure_ids)}"
        )
        st.write(anomaly.description)

        st.markdown("**Preuves**")
        if anomaly.evidence:
            for item in anomaly.evidence:
                st.markdown(f"- {item}")
        else:
            st.caption("Aucune preuve enregistrée.")

        st.markdown("**Source**")
        if anomaly.source:
            pages = ", ".join(str(p) for p in anomaly.source.pages)
            st.write(
                f"{anomaly.source.filename}"
                + (f" (pages {pages})" if pages else "")
            )
            if anomaly.source.excerpt:
                st.caption(anomaly.source.excerpt)
        else:
            st.caption("Aucune source disponible.")

        st.caption(f"ID : {anomaly.id} · Statut : {anomaly.status.value}")



def render_m2_page() -> None:
    """Page « Graphe et anomalies » (module M2), appelée par app.py."""

    st.title("🕸️ Graphe et anomalies")
    st.caption("Module M2 : dépendances entre procédures et incohérences détectées")

    # Choix du jeu de données et options (barre latérale)
    sample_files = sorted(SAMPLE_DIR.glob("*.json"))

    # Catalogue validé par M1 (data/processed/procedures.json), s'il existe
    m1_catalog = m1_catalog_path()
    has_m1_catalog = m1_catalog.is_file() and bool(load_m1_catalog())
    if has_m1_catalog:
        sample_files = [m1_catalog] + sample_files

    with st.sidebar:
        st.header("Données")

        if not sample_files:
            st.error(f"Aucun fichier JSON dans {SAMPLE_DIR}")
            st.stop()

        default_index = 0 if has_m1_catalog else next(
            (i for i, f in enumerate(sample_files) if f.name == "procedures_test.json"),
            0,
        )
        selected_file = st.selectbox(
            "Jeu de procédures",
            sample_files,
            index=default_index,
            format_func=lambda f: (
                "Catalogue validé (M1)" if f == m1_catalog else f.name
            ),
        )

        only_validated = st.checkbox(
            "Analyser uniquement les procédures validées",
            value=False,
        )

    try:
        all_procedures = load_procedures_from_json(selected_file)
    except FileNotFoundError as error:
        st.error(f"📁 {error}")
        st.stop()
    except ProcedureLoadError as error:
        st.error("❌ Le fichier de procédures n'a pas pu être chargé.")
        st.code(str(error), language=None)
        st.caption(
            "Corrigez le fichier JSON puis rechargez la page "
            "(touche R ou menu ⋮ → Rerun)."
        )
        st.stop()
    except Exception as error:
        st.error(f"Erreur inattendue lors de la lecture du fichier : {error}")
        st.stop()

    if not all_procedures:
        st.info(
            f"Le fichier « {selected_file.name} » ne contient aucune "
            "procédure. Importez des procédures (module M1) ou choisissez "
            "un autre jeu de données dans la barre latérale."
        )
        st.stop()

    procedures = all_procedures

    if only_validated:
        procedures = [
            p for p in all_procedures if p.status == ProcedureStatus.VALIDATED
        ]

        if not procedures:
            st.warning(
                f"Aucune procédure validée parmi les {len(all_procedures)} "
                "procédure(s) chargée(s). Décochez le filtre de la barre "
                "latérale pour analyser aussi les brouillons."
            )
            st.stop()

    try:
        result = run_analysis(procedures, catalog=all_procedures)

        st.subheader("Vue d'ensemble")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Procédures analysées", len(procedures))
        col2.metric("Dépendances", result.graph.number_of_edges())
        col3.metric("Anomalies détectées", len(result.anomalies))
        col4.metric("Prérequis introuvables", len(result.unresolved_prerequisites))

        tab1, tab2 = st.tabs(["Graphe des dépendances", "Anomalies"])

        with tab1:
            st.subheader("Visualisation des dépendances")
            st.caption(
                "Une flèche A → B signifie que B dépend de A "
                "(A doit être réalisée avant B). "
                "Remplissage : bleu = validée, orange = brouillon. "
                "Bordure épaisse = procédure concernée par une anomalie "
                "(rouge foncé = critique, rouge = élevée). "
                "Flèches rouges = cycle."
            )

            render_dependency_graph(result.graph, result.anomalies)

            if result.unresolved_prerequisites:
                st.warning(
                    f"{len(result.unresolved_prerequisites)} "
                    "prérequis absent(s) du catalogue"
                )
                for procedure_id, missing_id in result.unresolved_prerequisites:
                    st.markdown(
                        f"- `{procedure_id}` exige `{missing_id}`, "
                        "qui n'existe dans aucun fichier chargé."
                    )
            else:
                st.success("Tous les prérequis ont été retrouvés.")

            if result.excluded_prerequisites:
                st.info(
                    f"{len(result.excluded_prerequisites)} dépendance(s) "
                    "ignorée(s) car le prérequis est un brouillon exclu "
                    "par le filtre « procédures validées »."
                )
                for procedure_id, excluded_id in result.excluded_prerequisites:
                    st.markdown(
                        f"- `{procedure_id}` dépend de `{excluded_id}` "
                        "(brouillon exclu de l'analyse)."
                    )

        with tab2:
            st.subheader("Résultats de l'analyse")

            if result.anomalies:
                ordered = sorted(
                    result.anomalies,
                    key=lambda a: SEVERITY_ORDER.get(a.severity.value, 99),
                )
                for anomaly in ordered:
                    show_anomaly(anomaly)
            else:
                st.success("Aucune anomalie détectée sur les données chargées.")

    except ValueError as error:
        # Par exemple : identifiants de procédures dupliqués
        st.error(f"Données incohérentes : {error}")
    except Exception as error:
        st.error(f"Erreur lors de l'analyse : {error}")
