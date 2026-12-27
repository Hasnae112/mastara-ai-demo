"""Recherche d'une procédure et fiche détaillée."""
from __future__ import annotations

from html import escape
from typing import Callable, Optional

import streamlit as st

from .. import presentation as show
from .. import state
from ..catalog import Catalog, procedure_key, source_label
from ..components import (document_details, icon, list_item, notice, original, page_title,
                          procedure_tags, section, unconfirmed_section)
from ..conditions import relevant_unconfirmed
from ..i18n import language, t
from ..models import M3Procedure
from ..textutils import squash

ALL = ""


def _matches(procedure: M3Procedure, words: list[str]) -> bool:
    text = squash(" ".join([
        procedure.name, procedure.name_ar or "", procedure.description, procedure.administration,
        procedure.category or "", *(d.name for d in procedure.documents)]))
    return all(word in text for word in words)


def _count_text(procedure: M3Procedure) -> str:
    if procedure.reference_only:
        return t("Pièces à consulter sur la fiche officielle")
    total = len(procedure.documents)
    text = t("{n} pièces selon votre situation" if any(d.condition for d in procedure.documents)
             else "{n} pièces demandées", n=total) if total != 1 else t("1 pièce demandée")
    if procedure.unconfirmed:
        text += " " + t("(+ {n} à confirmer)", n=show.unconfirmed_count(
            relevant_unconfirmed(procedure, {})))
    return text


def render(catalog: Catalog) -> None:
    page_title(t("Quelle démarche préparez-vous ?"))
    query = st.text_input(t("Rechercher une démarche"), key="m3_search", icon=":material/search:",
                          placeholder=t("Ex. passeport, acte de naissance, permis de construire"))
    if catalog.references_only:  # les exemples sont les seules fiches vérifiables
        st.session_state.setdefault("m3_show_demo", True)
        notice(t("Dans cette version de test, les démarches réelles renvoient à leur fiche officielle. "
                 "Les exemples fictifs permettent d'essayer toute la vérification."))
    show_demo = not catalog.has_external or st.session_state.get("m3_show_demo", False)
    pool = [p for p in catalog.procedures if show_demo or p.origin != "demo"]

    # Les fiches fictives en dernier, sauf si elles sont les seules à pouvoir être vérifiées
    pool.sort(key=lambda p: (show.kind(p) != "fictional") if catalog.references_only
              else list(show.KINDS).index(show.kind(p)))

    categories = sorted({p.category for p in pool if p.category})
    columns = st.columns([1.5, 1, *([1] if categories else []), .8], vertical_alignment="bottom")
    administrations = sorted({p.administration for p in pool if p.administration})
    admin = columns[0].selectbox(
        t("Administration"), [ALL, *administrations], key="m3_filter_admin",
        format_func=lambda v: v or t("Toutes les administrations"))
    kind = columns[1].selectbox(
        t("Origine de la fiche"), [ALL, *(k for k in show.KINDS if any(show.kind(p) == k for p in pool))],
        key="m3_filter_kind",
        format_func=lambda v: t(show.KINDS[v]) if v else t("Toutes les origines"))
    category = ALL
    if categories:  # absent tant que le catalogue ne renseigne pas de catégorie
        category = columns[2].selectbox(t("Catégorie"), [ALL, *categories], key="m3_filter_category",
                                        format_func=lambda v: v or t("Toutes les catégories"))
    columns[-1].button(t("Réinitialiser"), key="m3_reset", on_click=state.reset_filters,
                       width="stretch", icon=":material/filter_alt_off:")

    found = [p for p in pool if _matches(p, squash(query).split())
             and (not admin or p.administration == admin)
             and (not kind or show.kind(p) == kind)
             and (not category or p.category == category)]
    count, option = st.columns([2, 1], vertical_alignment="center")
    count.markdown("**" + (t("1 démarche trouvée") if len(found) == 1 else
                           t("{n} démarches trouvées", n=len(found))) + "**")
    if catalog.has_external and any(p.origin == "demo" for p in catalog.procedures):
        option.toggle(t("Inclure les exemples pédagogiques"), key="m3_show_demo")
    for message in catalog.messages:
        notice(message, "warning", "alert")
    if not found:
        notice(t("Aucune démarche ne correspond. Essayez un mot plus court ou réinitialisez les "
                 "filtres."))
    shown = found[:st.session_state.m3_limit]
    for start in range(0, len(shown), 2):
        for column, procedure in zip(st.columns(2), shown[start:start + 2]):
            with column:
                _card(procedure)
    if len(found) > len(shown):
        _, middle, _ = st.columns([1, 1, 1])
        middle.button(t("Afficher plus de démarches"), key="m3_more", on_click=state.show_more,
                      width="stretch", icon=":material/expand_more:")


def _card(procedure: M3Procedure) -> None:
    key = procedure_key(procedure)
    with st.container(border=True, key=f"m3_card_{key.replace(':', '_')}", height="stretch",
                      vertical_alignment="distribute"):
        description = show.display_description(procedure)
        name = show.display_name(procedure)
        if language() == "ar" and procedure.name_ar:  # intitulé officiel du portail, pas une traduction
            name, description = procedure.name_ar, ""
        st.html(
            f'<div class="m3-proc">{procedure_tags(procedure)}'
            f'<h3 dir="auto" title="{escape(show.display_name(procedure))}">{escape(name)}</h3>'
            f'<p class="sub" dir="auto">'
            f"{escape(procedure.administration or t('Administration non précisée par la source'))}</p>"
            + (f'<p class="desc" dir="auto">{escape(description)}</p>' if description else "")
            + f'<div class="meta">{icon("file", 16)}{escape(_count_text(procedure))}</div></div>')
        if procedure.reference_only:
            official_link(procedure)
            return
        start, details = st.columns([1.25, 1])
        start.button(t("Vérifier mon dossier"), key=f"m3_select_{key}", type="primary",
                     on_click=state.select_procedure, args=(key,), width="stretch")
        details.button(t("Voir la fiche"), key=f"m3_detail_{key}", on_click=state.open_detail,
                       args=(key,), width="stretch")


def official_link(procedure: M3Procedure) -> None:
    st.link_button(t("Ouvrir la fiche officielle"), procedure.source_url or "https://idarati.ma",
                   icon=":material/open_in_new:", width="stretch")


def render_detail(procedure: M3Procedure, provenance: Optional[Callable] = None) -> None:
    """Fiche détaillée. `provenance()` affiche la preuve d'origine à la place de l'avertissement général."""
    st.button(t("Retour aux démarches"), key="m3_detail_back", type="tertiary",
              on_click=state.go, args=(state.CATALOG,), icon=":material/arrow_back:")
    arabic = (f'<p class="sub" dir="rtl" lang="ar">{escape(procedure.name_ar)}</p>'
              if procedure.name_ar else "")
    st.html(f'<div class="m3-title"><h1 dir="auto">{escape(show.display_name(procedure))}</h1>{arabic}'
            f"{procedure_tags(procedure)}</div>")
    if provenance:
        provenance()
    elif not show.is_validated(procedure):
        notice(t("Les exigences de cette fiche n'ont pas encore été validées. Confirmez-les auprès "
                 "de l'administration."), "warning", "alert")
    main, side = st.columns([1.75, 1], gap="large")
    key = procedure_key(procedure)
    with main:
        description = show.display_description(procedure)
        if description:
            st.html(f"<p>{original(description)}</p>")
        with st.container(border=True, key="m3_card_documents"):
            st.subheader(t("Pièces demandées"), anchor=False)
            always = [list_item("file", d.name, document_details(d))
                      for d in procedure.documents if d.mandatory and d.condition is None]
            depends = [list_item("file", d.name, document_details(
                d, show.condition_text(procedure, d), *([] if d.mandatory else [t("Facultative")])))
                for d in procedure.documents if d.condition]
            optional = [list_item("file", d.name, document_details(d))
                        for d in procedure.documents if not d.mandatory and d.condition is None]
            html = (section(t("Obligatoires"), always,
                            t("Demandées à tout le monde pour cette démarche."))
                    + section(t("Selon votre situation"), depends)
                    + section(t("Facultatives"), optional,
                              t("Leur absence ne pénalise pas votre dossier.")))
            st.html(html or f"<p>{escape(t('Aucune pièce certaine à ce stade.'))}</p>")
            unconfirmed_section(relevant_unconfirmed(procedure, {}), procedure.source_url)
        if procedure.notes:
            with st.expander(t("Réserves sur la source")):
                st.html("<ul>" + "".join(f"<li>{original(n)}</li>" for n in procedure.notes) + "</ul>")
    with side:
        with st.container(border=True, key="m3_card_facts"):
            st.subheader(t("En bref"), anchor=False)
            source = t(source_label(procedure))
            if procedure.source_detail:
                source += f" : {procedure.source_detail}"
            facts = [(t("Administration"), procedure.administration),
                     (t("Bénéficiaires"), procedure.beneficiaries),
                     (t("Frais"), procedure.fees), (t("Délai indiqué"), procedure.delay),
                     (t("Lieu de dépôt"), procedure.deposit), (t("Source"), source),
                     (t("Date de consultation"), _date(procedure.consulted_on))]
            st.html('<dl class="m3-facts">' + "".join(
                f"<div><dt>{escape(label)}</dt>" + (
                    f'<dd dir="auto">{escape(value)}</dd>' if value else
                    f'<dd class="none">{escape(t("Non précisé par la source"))}</dd>') + "</div>"
                for label, value in facts) + "</dl>")
        st.button(t("Vérifier mon dossier"), key=f"m3_detail_select_{key}", type="primary",
                  on_click=state.select_procedure, args=(key,), width="stretch",
                  icon=":material/fact_check:")
        if (procedure.source_url or "").startswith(("https://", "http://")):
            st.link_button(t("Consulter la source officielle"), procedure.source_url,
                           icon=":material/open_in_new:", width="stretch")


def _date(value: str | None) -> str | None:
    parts = (value or "").split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 else value
