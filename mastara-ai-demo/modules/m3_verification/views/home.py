"""Accueil."""
from __future__ import annotations

from html import escape

import streamlit as st

from .. import state
from ..components import icon, picture
from ..demo_data import available_scenarios, sample_archive
from ..i18n import t
from ..settings import is_cloud


def render() -> None:
    _hero()
    st.html('<div class="m3-motif" aria-hidden="true"></div>')
    _paths()
    _how()
    _trust()
    _demo()


def _section(title: str, text: str = "") -> None:
    body = f"<p>{escape(text)}</p>" if text else ""
    st.html(f'<div class="m3-section"><h2>{escape(title)}</h2>{body}</div>')


def _hero() -> None:
    with st.container(key="m3_hero"):
        text, art = st.columns([1.2, 1], gap="large", vertical_alignment="center")
        with text:
            st.html(f'<div class="m3-hero"><h1>{escape(t("Préparez votre dossier en toute confiance"))}'
                    "</h1><p>" + escape(t(
                        "Identifiez les pièces nécessaires, vérifiez vos documents et obtenez un "
                        "diagnostic personnalisé avant de vous déplacer.")) + "</p></div>")
            with st.container(horizontal=True, key="m3_hero_actions"):
                st.button(t("Vérifier mon dossier"), type="primary", key="m3_start",
                          on_click=state.restart, args=(state.CATALOG,),
                          icon=":material/fact_check:")
                st.button(t("Explorer les procédures"), key="m3_explore", on_click=state.go,
                          args=(state.CATALOG,), icon=":material/search:")
        art.html('<div class="m3-art">' + picture(
            "illustration-accueil.svg", t("Dossier administratif contrôlé pièce par pièce")) + "</div>")


def _paths() -> None:
    """Deux parcours, un même questionnaire et un même moteur de vérification."""
    _section(t("Comment voulez-vous commencer ?"))
    for column, (key, name, title, text, label, action, args) in zip(st.columns(2), (
            ("manual", "search", t("Je connais ma démarche"),
             t("Recherchez directement votre procédure administrative et découvrez les documents "
               "nécessaires."), t("Rechercher une procédure"), state.go, (state.CATALOG,)),
            ("guided", "chat", t("Laissez-vous guider par l'IA"),
             t("Expliquez votre besoin avec vos propres mots. Notre assistant vous aide à trouver la "
               "démarche adaptée."), t("Discuter avec l'assistant"), state.open_page,
             ("assistant",)))):
        with column, st.container(border=True, key=f"m3_path_{key}", height="stretch",
                                  vertical_alignment="distribute"):
            st.html(f'<div class="m3-path"><span class="m3-path-icon">{icon(name, 28)}</span>'
                    f"<h3>{escape(title)}</h3><p>{escape(text)}</p></div>")
            st.button(label, key=f"m3_path_{key}_go", on_click=action, args=args, width="stretch",
                      type="primary")


def _how() -> None:
    steps = [
        (t("Choisissez votre démarche"), t("Recherchez-la par son nom ou par l'administration.")),
        (t("Précisez votre situation"), t("Quelques questions suffisent pour écarter les pièces "
                                          "inutiles.")),
        (t("Déposez vos documents"), t("Chaque fichier est lu et reconnu d'après son contenu.")),
        (t("Recevez votre bilan"), t("Vous savez ce qui est prêt, ce qui manque et quoi faire.")),
    ]
    _section(t("Comment ça marche"))
    st.html('<ol class="m3-how">' + "".join(
        f"<li><b>{escape(a)}</b><span>{escape(b)}</span></li>" for a, b in steps) + "</ol>")


def _trust() -> None:
    _section(t("Ce que nous garantissons"),
             t("Uniquement ce que l'application fait réellement aujourd'hui."))
    place = ("computer", t("Vos documents restent sur ce poste"),
             t("Ils sont analysés en mémoire par l'application, sans envoi à un service externe."))
    if is_cloud():
        place = ("computer", t("Version de test en ligne"),
                 t("Vos fichiers sont analysés en mémoire sur le serveur de test, aux États-Unis. "
                   "Utilisez uniquement des documents fictifs."))
    points = [
        place,
        ("shield", t("Rien n'est conservé"),
         t("Aucun fichier n'est enregistré. Tout disparaît à la fin de votre session.")),
        ("list", t("Chaque résultat est expliqué"),
         t("Vous voyez le motif de chaque statut et la source de chaque procédure.")),
        ("help", t("Le doute n'est jamais caché"),
         t("Une pièce illisible ou ambiguë n'est pas déclarée conforme.")),
    ]
    st.html('<div class="m3-trust">' + "".join(
        f"<div>{icon(i, 26)}<span><b>{escape(a)}</b>{escape(b)}</span></div>"
        for i, a, b in points) + "</div>")


def _demo() -> None:
    st.write("")
    scenarios = available_scenarios()
    with st.container(border=True, key="m3_demo_zone"):
        st.subheader(t("Mode démonstration"), anchor=False)
        st.caption(t("Essayez l'application avec un dossier entièrement fictif, sans document "
                     "personnel."))
        choice, action = st.columns([2, 1], vertical_alignment="bottom")
        scenario_id = choice.selectbox(
            t("Dossier fictif"), [s.id for s in scenarios], key="m3_scenario_choice",
            format_func=lambda i: t(next(s.title for s in scenarios if s.id == i)))
        action.button(t("Charger ce dossier"), key="m3_load_demo", width="stretch",
                      on_click=state.load_scenario, args=(scenario_id,),
                      icon=":material/folder_open:")
        st.caption(t(next(s.summary for s in scenarios if s.id == scenario_id)))
        if is_cloud():
            st.download_button(  # généré au clic seulement, à la date du jour
                t("Télécharger des documents fictifs (ZIP)"), key="m3_samples", data=sample_archive,
                file_name="mastara_documents_fictifs.zip", mime="application/zip",
                icon=":material/folder_zip:", on_click="ignore")
