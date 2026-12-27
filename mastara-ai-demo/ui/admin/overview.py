"""Vue générale : indicateurs du catalogue réel, anomalies et état des services."""
from __future__ import annotations

from collections import Counter
from html import escape

import streamlit as st

from modules.m3_verification import engine
from modules.m3_verification.ai.llm_provider import local_llm
from modules.m3_verification.catalog import Catalog
from modules.m3_verification.components import tag

from .. import nav, services
from ..components import (bars, guarded, header, heading, meters, severity_tag, short_administration, stat, stats,
                          table)
from ..services import ServiceError
from .procedures import history, state_of


def render(catalog: Catalog) -> None:
    header("Vue générale", "État du catalogue, des analyses et des modules.")
    real = services.real_procedures(catalog)
    states = Counter(map(state_of, real))
    administrations = Counter(p.administration or "Administration non précisée" for p in real)
    average = round(sum(map(services.quality, real)) / len(real)) if real else 0
    anomalies, error = _anomalies()
    lines = guarded(services.review_lines)
    pending = None if lines is None else services.to_decide(lines)
    stats(
        stat("Procédures", len(real), "officielles, relevées sur Idarati.ma", "file"),
        stat("Validées", states["validated"], f"publiées ; {states['ready']} prêtes, {states['waiting']} en attente, "
             f"{states['rejected']} rejetées", "check", "" if states["validated"] else "warn"),
        stat("Anomalies", "–" if anomalies is None else len(anomalies),
             error or "détectées par M2 sur ce catalogue", "alert", "bad" if anomalies else ""),
        stat("Administrations", len(administrations), "citées par les fiches", "computer"),
        stat("Qualité des fiches", average, "renseignements présents, en moyenne", "shield", unit="%"))

    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True, key="ui_card_admins", height="stretch"):
        st.subheader("Procédures par administration", anchor=False)
        bars([{"label": short_administration(name), "detail": name, "value": count}
              for name, count in administrations.most_common()], "Procédures")
    with right, st.container(border=True, key="ui_card_quality", height="stretch"):
        st.subheader("Renseignements présents dans les fiches", anchor=False)
        filled = [services.filled_fields(p) for p in real]
        rows = [(label, sum(f[name] for f in filled), len(real))
                for name, label in services.QUALITY_FIELDS.items()]
        meters(sorted(rows, key=lambda r: -r[1]))

    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True, key="ui_card_todo", height="stretch"):
        st.subheader("À traiter", anchor=False)
        _todo(states["ready"], pending, anomalies)
    with right, st.container(border=True, key="ui_card_services", height="stretch"):
        st.subheader("État des services", anchor=False)
        _services()
    _activity(real)


def _activity(real: list) -> None:
    with st.container(border=True, key="ui_card_activity"):
        st.subheader("Activité récente", anchor=False)
        history({p.procedure_id: p.name for p in real}, limit=6)


def _anomalies() -> tuple[list[dict] | None, str]:
    try:
        analysis = services.analyze()
        return analysis.anomalies, ("analyse partielle, voir M2" if analysis.partial
                                    else f"trouvées par M2 ; {analysis.coverage}")
    except ServiceError as error:
        return None, str(error)


def _todo(ready: int, pending: list[dict] | None, anomalies: list[dict] | None) -> None:
    try:
        drafts = len(services.drafts())
    except ServiceError:
        drafts = None
    rows = [("Fiches prêtes à valider", ready, "gestion"),
            ("Lignes de source à relire", None if pending is None else len(pending), "m3"), ("Brouillons M1 à valider", drafts, "m1"),
            ("Anomalies à examiner", None if anomalies is None else len(anomalies), "m2")]
    for label, count, page in rows:
        text, value, action = st.columns([3, .7, 1], vertical_alignment="center")
        text.write(label)
        value.markdown("**–**" if count is None else f"**{count}**")
        action.button("Ouvrir", key=f"ui_todo_{label}", width="stretch", disabled=count == 0,
                      on_click=nav.go, args=(page,))
    if anomalies:
        worst = Counter(a["severity"] for a in anomalies)
        st.html('<div class="m3-tags">' + "".join(
            f"{severity_tag(s)} {n}" for s, n in worst.items()) + "</div>")


def _services() -> None:
    rows = []
    try:
        with st.spinner("Vérification des services..."):
            status = services.m1_status()
        rows += [("Extraction par modèle (M1)", status["llm"]["ok"], status["llm"]["message"]),
                 ("Lecture des PDF scannés (M1)", status["ocr"]["ok"], status["ocr"]["message"])]
    except ServiceError as error:
        rows.append(("Extraction (M1)", False, str(error)))
    assistant = local_llm().status()
    rows.append(("Assistant génératif (M3)", assistant.chat, "Modèle local actif" if assistant.chat
                 else f"{assistant.reason} La recherche dans le catalogue fonctionne sans lui."))
    rows.append(("Formats acceptés (M3)", True, engine.format_names()))
    table(["Service", "État", "Détail"], [
        [escape(name), tag("Disponible", "valid", "check") if ok else tag("Indisponible", "expired", "alert"),
         escape(str(text))] for name, ok, text in rows])
