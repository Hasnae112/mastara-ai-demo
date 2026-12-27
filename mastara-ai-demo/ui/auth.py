"""Sélection locale sans authentification. Les deux espaces sont accessibles sur ce poste."""
from __future__ import annotations

import logging
import time
from html import escape
from typing import Callable, Optional

import streamlit as st

from backend import facade
from backend.contracts import StorageError
from modules.m3_verification import i18n
from modules.m3_verification.components import notice, picture

from . import dossiers
from .components import flash
from .i18n import tr

LOG = logging.getLogger("mastara.ui")
GRACE = 30 * 60  # secondes pendant lesquelles les dossiers attendent le retour de leur propriétaire


def current_user() -> Optional[dict]:
    """Compte connecté, ou None. Une session expirée verrouille l'écran."""
    token = st.session_state.get("token")
    if not token:
        return None
    try:
        user = facade.require(token)
    except PermissionError:
        lock()
        return None
    st.session_state.ui_expires = user["expires_at"]
    return user


def lock() -> None:
    """Verrouille l'écran et rétablit le dossier tel qu'il était avant l'expiration.

    Streamlit exécute l'action d'un bouton avant de redessiner la page : une suppression cliquée
    sans session valide serait sinon déjà faite.
    """
    if st.session_state.pop("token", None):
        st.session_state.ui_locked_at = time.time()
        conversation = st.session_state.pop("ui_privacy_chat", None)
        if conversation is not None:  # « Effacer » cliqué sans session valide : sans effet
            st.session_state.m3_chat = conversation
        dossiers.restore_active()


def _grace_is_over() -> bool:
    """Le délai court depuis l'expiration réelle, pas depuis le moment où on la découvre."""
    locked = st.session_state.get("ui_locked_at")
    if not locked:
        return False
    return time.time() - min(locked, st.session_state.get("ui_expires", locked)) > GRACE


def if_signed_in(action: Callable) -> Callable:
    """Action de bouton ignorée si la session n'est plus valide ; l'écran se verrouille ensuite."""
    def run(*args) -> None:
        try:
            facade.require(st.session_state.get("token") or "")
        except PermissionError:
            return
        except StorageError as error:
            flash(tr(str(error)), "error")
            return
        action(*args)
    return run


def sign_out() -> None:
    token, language = st.session_state.get("token"), st.session_state.get("m3_lang", "fr")
    if token:
        try:
            facade.logout(token)
        except StorageError:  # l'écran se vide quand même ; la session expirera seule
            LOG.warning("Déconnexion : base occupée, jeton non effacé.")
    _clear()
    st.session_state.m3_lang = language


def _clear() -> None:
    for key in list(st.session_state):
        del st.session_state[key]


def choose(role: str) -> None:
    from backend.accounts import open_local_space
    token = open_local_space(role)
    user = facade.require(token)
    _clear()
    st.session_state.token = token
    st.session_state.ui_owner = user["id"]
    st.query_params.clear()


def page() -> None:
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.html(f'<div class="ui-login">{picture("logo-horizontal.svg", "MASTARA AI")}'
                '<h1>Choisissez votre espace</h1>'
                '<p>Accès local sans mot de passe</p></div>')
        with st.container(border=True):
            st.button("Espace citoyen", icon=":material/person:", key="local_citizen",
                      type="primary", width="stretch", on_click=choose, args=("citizen",))
            st.caption("Consulter les démarches, poser une question et vérifier un dossier.")
            st.divider()
            st.button("Espace administrateur", icon=":material/admin_panel_settings:", key="local_admin",
                      width="stretch", on_click=choose, args=("admin",))
            st.caption("Valider et publier les fiches Idarati, utiliser M1, M2 et M3.")
        st.caption("Sur ce poste, les deux espaces et les résumés enregistrés sont accessibles à tous.")


def switch_to_catalogue() -> None:
    sign_out()
    choose("admin")
    st.query_params["page"] = "gestion"
