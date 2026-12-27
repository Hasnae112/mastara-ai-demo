"""Plusieurs dossiers dans une même session, au-dessus de l'état de M3.

M3 ne garde qu'un dossier actif. Ce module en conserve une copie par dossier (en mémoire
seulement), pour le tableau de bord et la reprise. Rien n'est écrit sur disque.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime
from typing import Optional
from uuid import uuid4

import streamlit as st

from modules.m3_verification import presentation as show
from modules.m3_verification import state
from modules.m3_verification.catalog import Catalog
from modules.m3_verification.models import VerificationResult
from modules.m3_verification.pdf_generator import generate_pdf_report

_KEPT = ("m3_procedure", "m3_identity", "m3_answers", "m3_question", "m3_skipped", "m3_files",
         "m3_scenario", "m3_prefilled")


def init() -> None:
    st.session_state.setdefault("ui_dossiers", {})
    st.session_state.setdefault("ui_profile", {})


def _copy(value):
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    return [_copy(v) for v in value] if isinstance(value, list) else value


def current() -> Optional[dict]:
    session = st.session_state
    return next((d for d in session.ui_dossiers.values() if d["form"] == session.m3_form
                 and d["state"]["m3_procedure"] == session.m3_procedure), None)


def sync(catalog: Catalog) -> None:
    """À appeler avant l'affichage : crée ou met à jour la copie du dossier actif."""
    session = st.session_state
    for item in session.ui_dossiers.values():  # fiche revue ou republiée : le bilan ne vaut plus
        if item["result"] and item["version"] != _version(catalog, item["state"]["m3_procedure"]):
            item.update(result=None, signature=None)
    procedure = catalog.get(session.m3_procedure or "")
    if procedure is None:
        return
    dossier = current()
    if dossier is None:
        if session.ui_profile and not session.m3_scenario and not any(session.m3_identity.values()):
            session.m3_identity = dict(session.ui_profile)
        dossier = {"id": uuid4().hex, "form": session.m3_form, "opened": datetime.now(),
                   "name": show.display_name(procedure), "step": state.PROFILE, "result": None,
                   "signature": None, "version": None, "state": {}}
        session.ui_dossiers[dossier["id"]] = dossier
    dossier["state"] = {k: _copy(session[k]) for k in _KEPT}
    session.ui_active = dossier["id"]
    if session.m3_step >= state.PROFILE:
        dossier["step"] = session.m3_step
    if dossier["signature"] != _signature():  # dossier modifié : l'ancien bilan ne vaut plus
        dossier.update(result=None, signature=None)


def _version(catalog: Catalog, key: str) -> str:
    """Empreinte de la fiche utilisée pour un bilan."""
    procedure = catalog.get(key or "")
    return hashlib.sha256(procedure.model_dump_json().encode()).hexdigest() if procedure else ""


def _signature() -> str:
    session = st.session_state
    identity = {k: v for k, v in session.m3_identity.items() if v}
    return repr((session.m3_procedure, identity, session.m3_answers, date.today(),
                 [(f["id"], f["assigned_to"], f["corrections"], f["proposals"], f.get("confirmed")) for f in session.m3_files]))


def record_result(catalog: Catalog, result: VerificationResult) -> dict:
    """Associe au dossier actif le résultat que le bilan vient d'afficher."""
    dossier = current()
    dossier.update(result=result, signature=_signature(),
                   version=_version(catalog, st.session_state.m3_procedure))
    return dossier


def resume(dossier_id: str) -> None:
    session = st.session_state
    dossier = session.ui_dossiers[dossier_id]
    session.m3_form += 1
    session.m3_uploader += 1
    dossier["form"] = session.m3_form
    for key, value in dossier["state"].items():
        session[key] = _copy(value)
    session.m3_cache = {}
    state.go(dossier["step"])


def restore_active() -> None:
    """Remet le dossier actif dans l'état de son dernier affichage autorisé."""
    if st.session_state.get("ui_active") in st.session_state.get("ui_dossiers", {}):
        resume(st.session_state.ui_active)


def remove(dossier_id: str) -> None:
    active = current()
    if active and active["id"] == dossier_id:
        state.clear_dossier()
    st.session_state.ui_dossiers.pop(dossier_id, None)


def report(dossier: dict) -> bytes:
    return generate_pdf_report(dossier["result"], datetime.now(), bool(dossier["state"]["m3_scenario"]))


def saved_key(dossier: dict) -> tuple:
    """Version exacte du bilan : contenu du dossier et fiche utilisée."""
    return dossier["signature"], dossier["version"]


def to_fix(result: VerificationResult) -> int:
    return result.mandatory_total - result.mandatory_valid


def save_profile(identity: dict) -> None:
    """Enregistre l'identité et la reporte dans le dossier ouvert."""
    session = st.session_state
    session.ui_profile = identity
    if session.m3_procedure and not session.m3_scenario:
        session.m3_identity = dict(identity)
        for name in ("last", "first", "id"):
            session.pop(f"m3_{name}_{session.m3_form}", None)


def erase() -> None:
    state.erase_session()
    st.session_state.update(ui_dossiers={}, ui_profile={})
