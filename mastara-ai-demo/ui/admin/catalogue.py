"""Module M3 : contrôle du catalogue Idarati, en lecture seule."""
from __future__ import annotations

import csv
import io
from html import escape

import pandas as pd
import streamlit as st

from modules.m3_verification import presentation as show
from modules.m3_verification.catalog import Catalog
from modules.m3_verification.components import notice, tag
from modules.m3_verification.models import M3Procedure

from .. import services
from .procedures import STATES, state_of
from ..components import empty, guarded, header, linked, meters, stat, stats, table

_RELATIONS = {"controle_conformite": "Contrôle de conformité", "alternative": "Pièce alternative",
              "selon_motif": "Selon le motif", "piece": "Pièce demandée"}


def render(catalog: Catalog) -> None:
    header("Catalogue Idarati", "Fiches relevées sur Idarati.ma : qualité, conditions et points à relire.")
    fiches = [p for p in catalog.procedures if show.kind(p) == "idarati"]
    for message in catalog.messages:
        notice(message, "warning", "alert")
    if not fiches:
        empty("Aucune fiche Idarati", "Le catalogue complet n'est pas chargé. Vérifiez le réglage "
                                      "MASTARA_CATALOGUE.", "help")
        return
    lines = guarded(services.review_lines)
    queue = lines or []
    names = {p.procedure_id: show.display_name(p) for p in catalog.procedures}
    waiting = [{**r, "name": names.get(r["procedure_id"], r["procedure_id"])} for r in services.to_decide(queue)]
    documents = [d for p in fiches for d in p.documents]
    dates = sorted({p.consulted_on for p in fiches if p.consulted_on})
    stats(stat("Fiches", len(fiches), f"consultées le {'/'.join(reversed(dates[-1].split('-')))}"
               if dates else "date inconnue", "file"),
          stat("Pièces structurées", len(documents), f"dont {sum(bool(d.condition) for d in documents)} "
                                                     "sous condition", "list"),
          stat("Pièces à confirmer", sum(len(p.unconfirmed) for p in fiches),
               f"dans {sum(bool(p.unconfirmed) for p in fiches)} fiches", "help", "warn"),
          stat("Lignes à relire", "–" if lines is None else len(waiting),
               "revue indisponible" if lines is None else f"{len(queue) - len(waiting)} déjà structurées",
               "clock", "warn" if waiting or lines is None else ""))
    quality, conditions, review, relations = st.tabs(
        ["Qualité", "Conditions", "À relire" if lines is None else f"À relire ({len(waiting)})", "Rapprochements"])
    with quality:
        _quality(fiches)
    with conditions:
        _conditions(fiches)
    with review:
        if lines is None:
            notice("La liste des lignes à relire n'a pas pu être lue. Ne concluez pas qu'elle est vide.",
                   "error", "alert")
        else:
            _review(waiting)
    with relations:
        _relations(catalog)


def _quality(fiches: list[M3Procedure]) -> None:
    rows = []
    for procedure in fiches:
        filled = services.filled_fields(procedure)
        rows.append({
            "Procédure": show.display_name(procedure), "Qualité": services.quality(procedure),
            "Pièces": len(procedure.documents), "À confirmer": len(procedure.unconfirmed),
            "Statut": STATES[state_of(procedure)][0],
            "Renseignements absents": ", ".join(services.QUALITY_FIELDS[k] for k, ok in filled.items() if not ok)
            or "Aucun", "Source": procedure.source_url})
    rows.sort(key=lambda r: r["Qualité"])
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=430, column_config={
        "Procédure": st.column_config.TextColumn(width="large"),
        "Qualité": st.column_config.ProgressColumn(format="%d %%", min_value=0, max_value=100),
        "Renseignements absents": st.column_config.TextColumn(width="medium"),
        "Source": st.column_config.LinkColumn(display_text="Ouvrir")})
    left, right = st.columns([3, 1], vertical_alignment="center")
    left.caption("Qualité : part des dix renseignements attendus présents dans la fiche. Elle ne dit pas si "
                 "leur contenu est exact.")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]), delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    right.download_button("Exporter (CSV)", "\ufeff" + stream.getvalue(), "qualite_catalogue.csv", "text/csv",
                          key="ui_m3_csv", width="stretch", icon=":material/download:", on_click="ignore")
    with st.container(border=True, key="ui_card_fields"):
        st.subheader("Renseignements présents", anchor=False)
        filled = [services.filled_fields(p) for p in fiches]
        meters(sorted(((label, sum(f[k] for f in filled), len(fiches))
                       for k, label in services.QUALITY_FIELDS.items()), key=lambda r: r[1]))


def _conditions(fiches: list[M3Procedure]) -> None:
    concerned = [p for p in fiches if p.questions]
    st.caption(f"{len(concerned)} fiches adaptent la liste des pièces à la situation du citoyen.")
    for procedure in concerned:
        with st.expander(f"{show.display_name(procedure)} ({len(procedure.questions)} question(s))"):
            rows = []
            for question in procedure.questions:
                linked_documents = [d for d in procedure.documents
                                    if d.condition and d.condition.field == question.id]
                options = ", ".join(show.option_label(question, o) for o in question.options)
                for document in linked_documents or [None]:
                    rows.append([f'<span dir="auto">{escape(question.label)}</span>'
                                 f"<small>{escape(options)}</small>",
                                 escape(show.answer_text(procedure, document).removeprefix(question.label).strip())
                                 if document else "",
                                 escape(document.name) if document else "Oriente les questions suivantes"])
            table(["Question", "Réponse qui déclenche", "Pièce demandée"], rows)


def _review(waiting: list[dict]) -> None:
    if not waiting:
        empty("Rien à relire", "Toutes les lignes relevées ont reçu une décision.", "check")
        return
    st.caption("Lignes ambiguës de la source, en lecture seule. Elles ne sont pas imposées au citoyen. La façon "
               "de les trancher reste à décider par l'équipe.")
    table(["Procédure", "Ligne", "Énoncé", "Point à trancher", "Source"], [
        [escape(str(r["name"])), str(r.get("line") or ""),
         f'<span dir="auto">{escape(r.get("text") or "")}</span>', escape(r.get("reason") or ""),
         linked(r["url"]).replace(f">{escape(r['url'])}<", ">Ouvrir<") if r.get("url") else ""]
        for r in waiting])


def _relations(catalog: Catalog) -> None:
    analysis = guarded(services.analyze)
    rows = analysis.links if analysis else []
    if not rows:
        empty("Aucun rapprochement relevé", "Le catalogue ne signale aucun lien entre ses fiches.", "list")
        return
    names = {p.procedure_id: show.display_name(p) for p in catalog.procedures}
    st.caption("Liens relevés entre fiches. Une pièce citée n'oblige pas à refaire la démarche qui la délivre.")
    table(["Fiche", "Fiche liée", "Nature", "Preuve"], [
        [escape(names.get(r["procedure_id"], r["procedure_id"])),
         escape(names.get(r["related_procedure_id"], r["related_procedure_id"])),
         tag(_RELATIONS.get(r["type"], r["type"])), escape(r.get("evidence") or "")] for r in rows])
