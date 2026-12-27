"""Pages de chaque espace et synchronisation avec la navigation interne de M3.

L'espace vient du rôle du compte, jamais de l'adresse ni d'un choix dans le navigateur.
"""
from __future__ import annotations

import streamlit as st

from modules.m3_verification import state
from modules.m3_verification.views.info import PAGES as INFO_PAGES

from . import dossiers

CITIZEN, ADMIN = "citizen", "admin"
PAGES = {
    CITIZEN: {"accueil": ("Tableau de bord", "space_dashboard"), "procedures": ("Procédures", "menu_book"),
              "dossier": ("Mon dossier", "fact_check"), "assistant": ("Assistant IA", "forum"),
              "profil": ("Mon profil", "person"), "aide": ("Aide", "help")},
    ADMIN: {"vue": ("Vue générale", "monitoring"), "gestion": ("Catalogue central", "folder_managed"),
            "m1": ("M1 Extraction PDF", "upload_file"), "m2": ("M2 Dépendances", "account_tree"),
            "m3": ("M3 Catalogue Idarati", "verified")}}


def position() -> tuple:
    session = st.session_state
    return session.m3_step, session.m3_page, session.m3_detail


def _page_of_m3() -> str:
    step, page, _ = position()
    if page == "detail":
        return "procedures"
    if page == "assistant":
        return "assistant"
    if page in INFO_PAGES:
        return "aide"
    return {state.HOME: "accueil", state.CATALOG: "procedures"}.get(step, "dossier")


def init(role: str) -> None:
    session = st.session_state
    if session.get("ui_page") not in PAGES[role]:
        wanted = st.query_params.get("page", "")
        go(wanted if wanted in PAGES[role] else next(iter(PAGES[role])))
    if role == CITIZEN and session.ui_position != position():  # un bouton de M3 a changé de page
        session.ui_page = _page_of_m3()
    session.ui_position = position()
    if st.query_params.get("page") != session.ui_page:
        st.query_params["page"] = session.ui_page


def go(page: str) -> None:
    """Change de page et place M3 au même endroit."""
    session = st.session_state
    session.pop("ui_pins", None)  # on rouvrira les fiches dans leur dernière version
    if page == "accueil":
        state.go(state.HOME)
    elif page == "procedures":
        state.go(state.CATALOG)
    elif page == "assistant":
        state.open_page("assistant")
    elif page == "aide":
        state.open_page("help")
    elif page == "dossier" and session.m3_procedure:
        dossier = dossiers.current()
        state.go(dossier["step"] if dossier else state.PROFILE)
    session.ui_page = page
    session.ui_position = position()
