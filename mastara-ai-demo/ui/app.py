"""Assemble la plateforme : connexion, barre latérale, page courante.

`render_platform()` n'appelle jamais `st.set_page_config` : `app.py` s'en charge.
"""
from __future__ import annotations

import logging
from html import escape

import streamlit as st

from backend.contracts import StorageError
from modules.m3_verification import engine, i18n, state, styles
from modules.m3_verification.components import notice, picture
from modules.m3_verification.settings import is_cloud

from . import auth, dossiers, nav, services, theme
from .admin import catalogue, dependencies, extraction, overview, procedures
from .citizen import pages
from .components import service_error, show_flash
from .i18n import tr

LOG = logging.getLogger("mastara.ui")
_PAGES = {
    nav.CITIZEN: {"accueil": pages.dashboard, "procedures": pages.catalogue, "dossier": pages.verification,
                  "assistant": pages.chat, "profil": pages.profile, "aide": pages.help_center},
    nav.ADMIN: {"vue": overview.render, "gestion": procedures.render, "m1": extraction.render,
                "m2": dependencies.render, "m3": catalogue.render}}


def _styles(page: str, admin: bool) -> None:
    rtl = i18n.language() == "ar"
    names, size = engine.format_names(), engine.max_megabytes()
    if admin:  # M1 n'accepte pas les mêmes fichiers que le dossier citoyen
        names, size = "PDF ou JSON", st.get_option("server.maxUploadSize")
    st.html(styles.stylesheet(
        rtl=rtl, standalone=False, active_nav="", browse=i18n.t("Parcourir"),
        formats=i18n.t("{formats}, {size} Mo maximum par fichier", formats=names, size=size)))
    st.html(theme.stylesheet(page, admin, rtl))


def _sidebar(user: dict) -> None:
    session, admin = st.session_state, user["role"] == nav.ADMIN
    with st.sidebar:
        st.html('<div class="ui-brand word">MASTARA AI</div>' if admin else
                f'<div class="ui-brand">{picture("logo-horizontal.svg", "MASTARA AI")}</div>')
        for page, (label, symbol) in nav.PAGES[user["role"]].items():
            st.button(tr(label), key=f"ui_nav_{page}", type="tertiary", width="stretch",
                      icon=f":material/{symbol}:", on_click=nav.go, args=(page,))
        role = tr("Administrateur") if admin else tr("Espace citoyen")
        st.html(f'<div class="ui-side-user"><b dir="auto">{escape(user["name"])}</b>{escape(role)}</div>')
        if not admin:  # l'administration est en français
            other = "fr" if session.m3_lang == "ar" else "ar"
            st.button("العربية" if other == "ar" else "Français", key="ui_language", type="tertiary",
                      icon=":material/translate:", width="stretch", on_click=state.set_language, args=(other,))
        st.button("Changer d’espace" if admin or session.m3_lang != "ar" else "تغيير الفضاء", key="ui_sign_out", type="tertiary", icon=":material/swap_horiz:",
                  width="stretch", on_click=auth.sign_out)


def _page_script(view: str) -> None:
    """Remonte en haut à chaque changement de page et déclare la langue aux lecteurs d'écran."""
    marker = f"{view}:{i18n.language()}"
    if st.session_state.get("ui_shown") != marker:
        st.html(f"<script>/* {marker} */ document.documentElement.lang = '{i18n.language()}';"
                "document.querySelector('[data-testid=\"stMain\"]')?.scrollTo(0, 0);"
                # sur téléphone, le menu recouvre la page : on le referme après un choix
                "if (innerWidth < 768) document.querySelector("
                "'[data-testid=\"stSidebarCollapseButton\"] button[aria-expanded=\"true\"]')?.click();"
                "</script>",
                unsafe_allow_javascript=True)
    st.session_state.ui_shown = marker


def render_platform() -> None:
    """Affiche la page. Une panne imprévue est journalisée, jamais montrée avec son code."""
    try:
        _platform()
    except StorageError as error:
        LOG.warning("Base indisponible : %s", error)
        _failure(tr(str(error)))
    except Exception:  # l'arrêt et le rechargement de Streamlit ne sont pas des « Exception »
        LOG.exception("Erreur inattendue")
        _failure(tr("Une erreur inattendue est survenue. Vos dossiers ouverts sont conservés. Réessayez ; si "
                    "l'erreur revient, changez de page."))


def _failure(message: str) -> None:
    notice(message, "error", "alert")
    st.button(tr("Réessayer"), key="ui_retry", icon=":material/refresh:")


def _platform() -> None:
    state.init()
    dossiers.init()
    user = auth.current_user()
    i18n.set_language(st.session_state.m3_lang)
    if user is None:
        _styles("", False)
        auth.page()
        return
    try:
        _render(user)
    except PermissionError:  # session expirée ou révoquée pendant l'affichage
        auth.lock()
        st.rerun()


def _render(user: dict) -> None:
    session, admin = st.session_state, user["role"] == nav.ADMIN
    seen = session.pop("ui_privacy_chat", None)
    if seen is not None and seen is not session.m3_chat:
        dossiers.erase()  # « Effacer mes données » de la page Confidentialité de M3
    nav.init(user["role"])
    if admin:
        i18n.set_language("fr")
    _styles(session.ui_page, admin)
    _sidebar(user)
    with st.container(key="m3_body"):
        if is_cloud():
            notice(i18n.t("Utilisez uniquement des documents fictifs. Ne déposez aucun document personnel "
                          "réel."), "warning", "alert")
        _page_script(f"{user['role']}-{session.ui_page}-{session.m3_step}")
        show_flash()
        try:
            catalog = services.catalog()
        except services.ServiceError as error:
            service_error(error)
            return
        if admin:
            if session.ui_page == "vue":
                st.button("Ouvrir le catalogue pour valider et publier", key="local_publish",
                          on_click=nav.go, args=("gestion",), icon=":material/published_with_changes:")
            _PAGES[user["role"]][session.ui_page](catalog)
            return
        dossiers.sync(catalog)
        try:
            _PAGES[user["role"]][session.ui_page](catalog)
        finally:  # un fichier ajouté puis « st.rerun » doit survivre à une expiration immédiate
            dossiers.sync(catalog)
