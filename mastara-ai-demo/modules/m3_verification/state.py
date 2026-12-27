"""État de session et navigation. Toutes les clés commencent par `m3_`."""
from __future__ import annotations

from typing import Optional
from uuid import uuid4

import streamlit as st

from .ai.chatbot import Conversation
from .conditions import visible_questions
from .demo_data import Scenario, available_scenarios
from .models import CitizenProfile, M3Procedure, UploadedDocument
from .settings import max_files

STEPS = ["Accueil", "Procédure", "Situation", "Documents", "Bilan"]
HOME, CATALOG, PROFILE, DOCUMENTS, RESULTS = range(1, 6)
SUMMARY = "__summary__"
PAGE_SIZE = 8
_DEFAULTS = {
    "m3_step": HOME, "m3_page": None, "m3_detail": None, "m3_lang": "fr", "m3_limit": PAGE_SIZE,
    "m3_procedure": None, "m3_identity": {}, "m3_answers": {}, "m3_question": None,
    "m3_skipped": [], "m3_files": [], "m3_uploader": 0, "m3_scenario": None, "m3_cache": {},
    "m3_form": 0, "m3_chat": None, "m3_prefilled": []}
# Streamlit oublie les champs absents de l'écran : ceux-ci doivent survivre à un aller-retour.
_STICKY = ("m3_search", "m3_filter_admin", "m3_filter_kind", "m3_filter_category", "m3_show_demo",
           "m3_chat_fictional", "m3_fictional_only")


def init() -> None:
    for key, value in _DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value.copy() if isinstance(value, (dict, list)) else value
    for key in _STICKY:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]
    if st.session_state.m3_chat is None:
        new_chat()


# ------------------------------------------------------------------------ navigation

def go(step: int) -> None:
    st.session_state.update(m3_step=step, m3_page=None)


def open_page(page: str) -> None:
    """Pages hors parcours : aide, confidentialité, fiche d'une procédure..."""
    st.session_state.m3_page = page


def open_detail(key: str) -> None:
    st.session_state.update(m3_page="detail", m3_detail=key)


def resume() -> None:
    """« Vérifier mon dossier » : reprend le dossier en cours, sinon ouvre le catalogue."""
    step = st.session_state.m3_step
    go(max(step, PROFILE) if st.session_state.m3_procedure else CATALOG)


def set_language(language: str) -> None:
    st.session_state.m3_lang = language


def show_more() -> None:
    st.session_state.m3_limit += PAGE_SIZE


def reset_filters() -> None:
    for key in _STICKY[:5]:  # les filtres seulement
        st.session_state.pop(key, None)
    st.session_state.m3_limit = PAGE_SIZE


# ------------------------------------------------------------------------- assistant

def new_chat() -> None:
    st.session_state.m3_chat = {"messages": [], "talk": Conversation()}


def ask(text: str) -> None:
    """Met une question en attente ; elle est traitée à l'affichage de l'assistant."""
    st.session_state.m3_chat["next"] = text.strip()


def start_from_chat(key: str, answers: dict[str, str]) -> None:
    """Passe au questionnaire habituel, avec les réponses que la personne vient de confirmer."""
    clear_dossier()
    select_procedure(key)
    st.session_state.m3_answers.update(answers)
    st.session_state.m3_prefilled = list(answers)


# --------------------------------------------------------------------------- dossier

def clear_dossier() -> None:
    """Efface le dossier ; `m3_form` change les clés des champs pour les vider aussi."""
    st.session_state.update(
        m3_procedure=None, m3_identity={}, m3_answers={}, m3_question=None, m3_skipped=[],
        m3_files=[], m3_scenario=None, m3_cache={}, m3_prefilled=[], m3_form=st.session_state.m3_form + 1,
        m3_uploader=st.session_state.m3_uploader + 1)


def restart(step: int = HOME) -> None:
    clear_dossier()
    go(step)


def select_procedure(key: str) -> None:
    if st.session_state.m3_procedure != key:
        for file in st.session_state.m3_files:  # rattachements propres à l'ancienne procédure
            file["assigned_to"], file["confirmed"] = None, False
        st.session_state.update(m3_procedure=key, m3_answers={}, m3_question=None, m3_skipped=[],
                                m3_scenario=None, m3_form=st.session_state.m3_form + 1)
    go(PROFILE)


def current_scenario() -> Optional[Scenario]:
    return next((s for s in available_scenarios() if s.id == st.session_state.m3_scenario),
                None)


def load_scenario(scenario_id: str) -> None:
    scenario = next(s for s in available_scenarios() if s.id == scenario_id)
    clear_dossier()
    profile = scenario.profile
    st.session_state.update(
        m3_procedure=f"demo:{scenario.procedure_id}", m3_scenario=scenario.id,
        m3_identity={"last_name": profile.last_name, "first_name": profile.first_name,
                     "id_number": profile.id_number},
        m3_answers=dict(profile.answers), m3_question=SUMMARY,
        m3_files=[new_file(d.filename, d.content, d.assigned_to) for d in scenario.documents()])
    go(DOCUMENTS)


def profile() -> CitizenProfile:
    return CitizenProfile(**st.session_state.m3_identity, answers=st.session_state.m3_answers)


# --------------------------------------------------------------------- questionnaire

def current_question(procedure: M3Procedure) -> str:
    """Identifiant de la question affichée, ou SUMMARY."""
    visible = [q.id for q in visible_questions(procedure, st.session_state.m3_answers)]
    current = st.session_state.m3_question
    if current is None:  # les questions déjà confirmées dans l'assistant sont passées
        current = next((q for q in visible
                        if st.session_state.m3_answers.get(q) in (None, "")), SUMMARY)
    elif current != SUMMARY and current not in visible:
        current = SUMMARY
    st.session_state.m3_question = current
    return current


def next_question(procedure: M3Procedure, skip: bool = False) -> None:
    """Question suivante encore sans réponse ; le récapitulatif quand il n'y en a plus."""
    state = st.session_state
    current = state.m3_question
    if skip:
        state.m3_answers[current] = None
        state.pop(f"m3_q_{state.m3_form}_{current}", None)
        state.m3_skipped = [*state.m3_skipped, current]
    else:
        state.m3_skipped = [q for q in state.m3_skipped if q != current]
    state.m3_question = next(
        (q.id for q in visible_questions(procedure, state.m3_answers)
         if state.m3_answers.get(q.id) in (None, "") and q.id not in state.m3_skipped), SUMMARY)


def store_answer(question_id: str, key: str) -> None:
    """Enregistre la réponse avant l'affichage : les listes en dépendent aussitôt."""
    st.session_state.m3_answers[question_id] = st.session_state[key]


def previous_question(procedure: M3Procedure) -> None:
    visible = [q.id for q in visible_questions(procedure, st.session_state.m3_answers)]
    current = st.session_state.m3_question
    index = visible.index(current) if current in visible else len(visible)
    if index:
        st.session_state.m3_question = visible[index - 1]
    else:
        go(CATALOG)


def edit_question(question_id: str) -> None:
    st.session_state.m3_question = question_id


# -------------------------------------------------------------------------- fichiers

def new_file(filename: str, content: bytes, assigned_to: Optional[str] = None) -> dict:
    return {"id": uuid4().hex, "filename": filename, "content": content,
            "assigned_to": assigned_to, "corrections": {}, "proposals": {}, "confirmed": False}


def add_files(uploads) -> bool:
    """Ajoute les fichiers reçus ; False si la limite a été atteinte."""
    files = st.session_state.m3_files
    room = max_files() - len(files)
    from backend.uploads import validate
    for u in uploads[:room]:
        try:
            validate(u.name, u.getvalue())
            files.append(new_file(u.name, u.getvalue()))
        except ValueError as error:
            st.session_state.upload_error = str(error)
    st.session_state.m3_uploader += 1
    return len(uploads) <= room


def remove_file(file_id: str) -> None:
    st.session_state.m3_files = [f for f in st.session_state.m3_files if f["id"] != file_id]


def replace_file(file_id: str, key: str) -> None:
    upload = st.session_state.get(key)
    for file in st.session_state.m3_files:
        if upload is not None and file["id"] == file_id:
            # Nouvel identifiant : nouveaux champs, et nouvelle classification automatique.
            from backend.uploads import validate
            try:
                validate(upload.name, upload.getvalue())
                file.update(new_file(upload.name, upload.getvalue()))
            except ValueError as error:
                st.session_state.upload_error = str(error)


def assign_file(file_id: str, key: str) -> None:
    for file in st.session_state.m3_files:
        if file["id"] == file_id:
            file["assigned_to"] = st.session_state[key]
            file["confirmed"] = False  # une confirmation vaut pour une pièce précise


def confirm_file(file_id: str, key: str) -> None:
    """Le citoyen déclare avoir vérifié lui-même une pièce impossible à contrôler."""
    for file in st.session_state.m3_files:
        if file["id"] == file_id:
            file["confirmed"] = bool(st.session_state[key])


def correct_file(file_id: str, values: dict[str, str]) -> None:
    """Garde les valeurs corrigées par le citoyen, distinctes des valeurs lues."""
    for file in st.session_state.m3_files:
        if file["id"] == file_id:
            file["corrections"] = values


def propose_values(file_id: str, values: dict[str, str]) -> None:
    for file in st.session_state.m3_files:
        if file["id"] == file_id:
            file["proposals"] = values


def erase_session() -> None:
    """« Effacer mes données » : dossier, fichiers, réponses et conversation."""
    restart(HOME)
    new_chat()


def uploads() -> list[UploadedDocument]:
    return [UploadedDocument(filename=f["filename"], content=f["content"],
                             assigned_to=f["assigned_to"], corrections=f["corrections"],
                             proposals=f["proposals"], confirmed=f.get("confirmed", False)) for f in st.session_state.m3_files]
