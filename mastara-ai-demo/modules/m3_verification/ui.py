"""Interface M3 : assemble en-tête, étapes, page courante et pied de page.

`render_m3_page(embedded=True)` s'insère dans l'application commune : la fonction
n'appelle jamais `st.set_page_config` et toutes ses clés de session commencent par `m3_`.
"""
from __future__ import annotations

from html import escape
from typing import Optional

import streamlit as st

from . import engine, i18n, state, styles
from .catalog import Catalog, load_catalog
from .components import icon, notice, picture
from .i18n import t
from .models import M3Procedure
from .presentation import is_validated
from .settings import is_cloud
from .views import catalog as catalog_view
from .views import assistant, documents, home, info, profile, results


def _active_nav() -> str:
    page, step = st.session_state.m3_page, st.session_state.m3_step
    if page:
        return {"detail": "catalog"}.get(page, page if page in ("help", "assistant") else "")
    return {state.HOME: "home", state.CATALOG: "catalog"}.get(step, "dossier")


def _header() -> None:
    with st.container(key="m3_top"):
        brand, menu = st.columns([1, 2.6], vertical_alignment="center")
        brand.html(f'<div class="m3-brand">{picture("logo-horizontal.svg", "MASTARA AI")}</div>')
        with menu, st.container(horizontal=True, key="m3_nav", vertical_alignment="center"):
            for key, label, action, args in (
                    ("home", t("Accueil"), state.go, (state.HOME,)),
                    ("catalog", t("Procédures"), state.go, (state.CATALOG,)),
                    ("assistant", t("Assistant IA"), state.open_page, ("assistant",)),
                    ("dossier", t("Mon dossier"), state.resume, ()),
                    ("help", t("Aide"), state.open_page, ("help",))):
                st.button(label, key=f"m3_nav_{key}", type="tertiary", on_click=action, args=args)
            _language_button()


def _language_button() -> None:
    other = "fr" if i18n.language() == "ar" else "ar"
    st.button("العربية" if other == "ar" else "Français", key="m3_lang_toggle", type="tertiary",
              on_click=state.set_language, args=(other,),
              help="عرض الواجهة بالعربية" if other == "ar" else "Afficher l'interface en français")


def _steps() -> None:
    step, items = st.session_state.m3_step, []
    for number, label in enumerate(state.STEPS, 1):
        css = "done" if number < step else "now" if number == step else ""
        mark = icon("check", 15) if number < step else f"{number}."
        current = ' aria-current="step"' if number == step else ""
        items.append(f'<li class="{css}"{current}>{mark} <span>{escape(t(label))}</span></li>')
    st.html(f'<ol class="m3-steps" aria-label="{escape(t("Progression"))}">{"".join(items)}</ol>')


def _banner(procedure: M3Procedure) -> None:
    scenario = state.current_scenario()
    if scenario:
        notice(f"<b>{escape(t('Mode démonstration'))}</b> : {escape(t(scenario.title))}. "
               f"{escape(t('Identités et documents fictifs.'))}", "demo", "alert", html=True)
    elif not is_validated(procedure):
        notice(f"<b>{escape(t('Procédure en cours de validation'))}</b>. " + escape(t(
            "Ses exigences restent à confirmer auprès de l'administration.")), "demo", "clock",
            html=True)


def _footer() -> None:
    with st.container(key="m3_footer"):
        brand, links = st.columns([1.2, 1], gap="large")
        brand.html('<div class="m3-foot"><b style="color:#fff;font-size:1.2rem">MASTARA AI</b><p>'
                   + escape(t("Prototype académique d'aide à la préparation des dossiers "
                              "administratifs, sans affiliation gouvernementale officielle.")) + "</p></div>")
        with links, st.container(horizontal=True, key="m3_foot_links"):
            for page, label in info.PAGES.items():
                st.button(t(label), key=f"m3_foot_{page}", type="tertiary",
                          on_click=state.open_page, args=(page,))


def _page_script(view: str) -> None:
    """Remonte en haut à chaque changement de page et déclare la langue aux lecteurs d'écran."""
    marker = f"{view}:{i18n.language()}"
    if st.session_state.get("m3_shown") != marker:
        st.html(f"<script>/* {marker} */ document.documentElement.lang = '{i18n.language()}';"
                "document.querySelector('[data-testid=\"stMain\"]')?.scrollTo(0, 0);</script>",
                unsafe_allow_javascript=True)
    st.session_state.m3_shown = marker


def _body(catalog: Catalog, procedure: Optional[M3Procedure]) -> None:
    page = st.session_state.m3_page
    if page == "detail":
        detail = catalog.get(st.session_state.m3_detail or "")
        if detail:
            catalog_view.render_detail(detail)
            return
        state.go(state.CATALOG)  # fiche retirée du catalogue entre-temps
    elif page == "assistant":
        assistant.render(catalog)
        return
    elif page in info.PAGES:
        info.render(page, catalog)
        return
    step = st.session_state.m3_step
    if step == state.HOME:
        home.render()
        return
    _steps()
    if step == state.CATALOG:
        catalog_view.render(catalog)
        return
    _banner(procedure)
    {state.PROFILE: profile, state.DOCUMENTS: documents,
     state.RESULTS: results}[step].render(procedure)


def render_m3_page(embedded: bool = False) -> None:
    """Affiche le module. `embedded=True` masque l'en-tête et le pied de page de MASTARA AI."""
    state.init()
    i18n.set_language(st.session_state.m3_lang)
    catalog = load_catalog()
    procedure = catalog.get(st.session_state.m3_procedure or "")
    if st.session_state.m3_step > state.CATALOG and procedure is None:
        st.session_state.m3_step = state.CATALOG  # catalogue modifié entre-temps
    st.html(styles.stylesheet(
        rtl=i18n.language() == "ar", standalone=not embedded, active_nav=_active_nav(),
        browse=t("Parcourir"), formats=t(
            "{formats}, {size} Mo maximum par fichier", formats=engine.format_names(),
            size=engine.max_megabytes())))
    with st.container(key="m3_body"):
        if not embedded:
            _header()
        if is_cloud():
            notice(f"<b>{escape(t('Version de test en ligne'))}</b>. " + escape(t(
                "Utilisez uniquement des documents fictifs. Ne déposez aucun document personnel réel.")),
                "warning", "alert", html=True)
        _page_script(f"{st.session_state.m3_page or st.session_state.m3_step}"
                     f"-{st.session_state.m3_detail or ''}")
        _body(catalog, procedure)
        if not embedded:
            _footer()
