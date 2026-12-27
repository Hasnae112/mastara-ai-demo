"""Formulaire unique d'une procédure au format du contrat : création, correction, modification."""
from __future__ import annotations

from html import escape
from typing import Optional

import pandas as pd
import streamlit as st

from modules.m3_verification.components import notice
from modules.m3_verification.textutils import slug

from .. import services
from ..components import source_text, table


def show_report(report: dict) -> None:
    """Erreurs et avertissements du validateur de M1."""
    for error in report.get("errors", []):
        notice(error, "error", "alert")
    warnings = report.get("warnings", [])
    if warnings:
        with st.expander(f"Avertissements ({len(warnings)})"):
            st.html("<ul>" + "".join(f"<li>{escape(w)}</li>" for w in warnings) + "</ul>")


def form(procedure: dict, key: str, label: str, others: Optional[dict[str, str]] = None,
         new: bool = False) -> Optional[dict]:
    """Affiche le formulaire et renvoie les corrections, ou None tant qu'il n'est pas envoyé.

    Les clés renvoyées sont celles de `apply_edits` (M1), plus `prerequisites`. Pour une
    création, `source` s'y ajoute. `others` : identifiant vers nom des prérequis possibles.
    """
    references = {r["id"]: r["name"] for r in services.document_references()}
    rows = [{"id": d.get("id"), "name": d.get("name"), "mandatory": bool(d.get("mandatory", True)),
             "validity_days": d.get("validity_days")} for d in procedure.get("required_documents", [])]
    frame = pd.DataFrame(rows, columns=["id", "name", "mandatory", "validity_days"]).astype(
        {"id": "object", "name": "object", "mandatory": "bool", "validity_days": "Int64"})
    with st.form(f"ui_form_{key}", border=False):
        name = st.text_input("Nom de la procédure", procedure.get("name") or "", key=f"{key}_name",
                             max_chars=300)
        organism = st.text_input("Administration", procedure.get("organism") or "", key=f"{key}_organism")
        description = st.text_area("Description", procedure.get("description") or "", key=f"{key}_description")
        left, right = st.columns(2)
        processing = left.number_input("Durée estimée de traitement (jours)", 0, 3650,
                                       procedure.get("processing_days"), key=f"{key}_processing",
                                       placeholder="Non précisée")
        deadline = right.number_input("Délai maximal réglementaire (jours)", 0, 3650,
                                      procedure.get("deadline_days"), key=f"{key}_deadline",
                                      placeholder="Non précisé")
        st.markdown("**Pièces demandées**")
        edited = st.data_editor(
            frame, key=f"{key}_documents", num_rows="dynamic", hide_index=True, width="stretch",
            column_order=["name", "mandatory", "validity_days"],
            column_config={
                "name": st.column_config.TextColumn("Pièce", required=True, width="large"),
                "mandatory": st.column_config.CheckboxColumn("Obligatoire", default=True),
                "validity_days": st.column_config.NumberColumn("Validité (jours)", min_value=1, step=1)})
        prerequisites = list(procedure.get("prerequisites") or [])
        choices = {**{p: p for p in prerequisites}, **(others or {})}
        chosen = st.multiselect(
            "Procédures à réaliser avant celle-ci", list(choices), prerequisites, key=f"{key}_prerequisites",
            format_func=lambda i: choices[i], placeholder="Aucun prérequis",
            help="Ces liens construisent le graphe de M2.")
        source, page = "", None
        if new:
            left, right = st.columns([3, 1])
            source = left.text_input("Source (document ou adresse officielle)", key=f"{key}_source",
                                     placeholder="Ex. circulaire_2026.pdf ou https://...")
            page = right.number_input("Page", 1, 5000, None, key=f"{key}_page", placeholder="Facultatif")
        if not st.form_submit_button(label, type="primary"):
            return None

    problems = []
    if not name.strip():
        problems.append("Indiquez le nom de la procédure.")
    if new and not source.strip():
        problems.append("Indiquez la source : une procédure sans source ne peut pas être publiée.")
    documents, used = [], set()
    by_name = {v.casefold(): k for k, v in references.items()}
    for row in edited.to_dict("records"):
        title = "" if pd.isna(row["name"]) else str(row["name"]).strip()
        if not title:
            problems.append("Chaque pièce doit avoir un nom.")
            continue
        code = row["id"] if isinstance(row["id"], str) and row["id"] else (
            by_name.get(title.casefold()) or f"doc_{slug(title)}")
        if code in used and not isinstance(row["id"], str):
            problems.append(f"La pièce « {title} » figure deux fois.")
        used.add(code)
        documents.append({"id": code, "name": title,
                          "mandatory": True if pd.isna(row["mandatory"]) else bool(row["mandatory"]),
                          "validity_days": None if pd.isna(row["validity_days"])
                          else int(row["validity_days"])})
    for problem in dict.fromkeys(problems):
        notice(problem, "error", "alert")
    if problems:
        return None
    edits = {"name": name.strip(), "organism": organism, "description": description,
             "processing_days": processing, "deadline_days": deadline, "documents": documents,
             "prerequisites": chosen}
    if new:
        edits["source"] = {"filename": source.strip(), "pages": [int(page)] if page else [], "excerpt": None}
    return edits


def evidence(procedure: dict) -> None:
    """Conditions extraites et provenance de chaque donnée."""
    st.html(f"<p><b>Source :</b> {source_text(procedure.get('source'))}</p>")
    rows = [[escape(d.get("name") or ""), source_text(d.get("source")),
             escape((d.get("source") or {}).get("excerpt") or "Aucun extrait")]
            for d in procedure.get("required_documents", [])]
    if rows:
        table(["Pièce", "Source", "Extrait"], rows)
    conditions = [[escape(str(c.get("text") or c.get("explanation") or "")),
                   escape(f"{c.get('field')} {c.get('operator')} {c.get('value')}"),
                   source_text(c.get("source"))] for c in procedure.get("conditions", [])]
    if conditions:
        table(["Condition", "Règle", "Source"], conditions)


def possible_prerequisites(catalog, exclude: str = "") -> dict[str, str]:
    """Procédures pouvant servir de prérequis : catalogue Idarati et procédures publiées."""
    from modules.m3_verification import presentation as show
    return {p.procedure_id: show.display_name(p) for p in catalog.procedures
            if show.kind(p) != "fictional" and p.procedure_id != exclude}


def pinned(key: str, latest: dict) -> dict:
    """Garde la version affichée à l'ouverture : une saisie ne vise jamais une version non vue.

    Si la fiche change entre-temps, la saisie reste à l'écran et la personne choisit de recharger.
    """
    pins = st.session_state.setdefault("ui_pins", {})
    item = pins.setdefault(key, latest)
    if item["revision"] != latest["revision"]:
        notice("Cette fiche a été modifiée depuis son ouverture. Votre saisie est conservée ci-dessous, mais "
               "elle ne pourra pas être enregistrée.", "warning", "alert")
        if st.button("Recharger la dernière version", key=f"ui_reload_{key}", icon=":material/refresh:"):
            pins[key] = latest
            st.rerun()
    return item
