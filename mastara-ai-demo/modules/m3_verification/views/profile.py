"""Questionnaire : une question à la fois, puis un récapitulatif modifiable."""
from __future__ import annotations

from html import escape

import streamlit as st

from .. import presentation as show
from .. import state
from ..components import (document_details, list_item, notice, page_title, section,
                          unconfirmed_section)
from ..conditions import (active_notices, relevant_unconfirmed, split_documents,
                          visible_questions)
from ..i18n import t, te
from ..models import M3Procedure

_EMPTY = "Aucune pièce certaine à ce stade."


def needed_documents(procedure: M3Procedure) -> str:
    """Liste personnalisée, recalculée à chaque réponse et rangée par nature."""
    applicable, _, pending = split_documents(procedure, st.session_state.m3_answers)
    always = [list_item("file", d.name, document_details(d))
              for d in applicable if d.mandatory and d.condition is None]
    answered = [list_item("file", d.name, document_details(d, show.answer_text(procedure, d)))
                for d in applicable if d.mandatory and d.condition]
    optional = [list_item("file", d.name, document_details(d)) for d in applicable if not d.mandatory]
    waiting = [list_item("help", d.name, [], "ask") for d in pending]
    html = (section(t("Obligatoires"), always, t("Demandées à tout le monde pour cette démarche."))
            + section(t("Demandées d'après vos réponses"), answered)
            + section(t("Selon vos prochaines réponses"), waiting)
            + section(t("Facultatives"), optional, t("Leur absence ne pénalise pas votre dossier.")))
    return html or f"<p>{escape(t(_EMPTY))}</p>"


def render(procedure: M3Procedure) -> None:
    page_title(t("Votre situation"), show.display_name(procedure))
    form, side = st.columns([1.45, 1], gap="large")
    current = state.current_question(procedure)
    with form:
        if current == state.SUMMARY:
            _summary(procedure)
        else:
            _question(procedure, current)
    with side:
        with st.container(border=True, key="m3_card_needed"):
            st.subheader(t("Vos pièces à fournir"), anchor=False)
            st.html(needed_documents(procedure))
            unconfirmed_section(relevant_unconfirmed(procedure, st.session_state.m3_answers),
                                procedure.source_url)
        for item in active_notices(procedure, st.session_state.m3_answers):
            notice(te(item.message), "warning" if item.blocking else "",
                   "alert" if item.blocking else "info")
        for warning in procedure.warnings:
            notice(warning, "warning", "alert")


def _question(procedure: M3Procedure, question_id: str) -> None:
    answers = st.session_state.m3_answers
    visible = visible_questions(procedure, answers)
    number = [q.id for q in visible].index(question_id) + 1
    question = visible[number - 1]
    with st.container(border=True, key="m3_card_question"):
        dots = "".join(f'<i class="{"on" if i < number else ""}"></i>' for i in range(len(visible)))
        st.html(f'<div class="m3-q"><span class="count">'
                f'{escape(t("Question {n} sur {total}", n=number, total=len(visible)))}</span>'
                f'<div class="m3-dots" aria-hidden="true">{dots}</div>'
                f'<h2 dir="auto">{escape(question.label)}</h2>'
                f"<p>{escape(show.question_purpose(procedure, question))}</p></div>")
        key = f"m3_q_{st.session_state.m3_form}_{question.id}"
        stored = answers.get(question.id)
        if question.options:
            value = st.radio(question.label, question.options, key=key,
                             index=question.options.index(stored) if stored in question.options
                             else None, label_visibility="collapsed",
                             on_change=state.store_answer, args=(question.id, key),
                             format_func=lambda o: show.option_label(question, o))
        else:
            value = st.text_input(question.label, value=stored or "", key=key,
                                  on_change=state.store_answer, args=(question.id, key),
                                  label_visibility="collapsed")
        st.write("")
        back, skip, forward = st.columns([1, 1.15, 1.15])
        back.button(t("Précédent"), key="m3_question_back", on_click=state.previous_question,
                    args=(procedure,), width="stretch")
        skip.button(t("Je ne sais pas"), key="m3_question_skip", type="tertiary", width="stretch",
                    on_click=state.next_question, args=(procedure, True),
                    help=t("Les pièces concernées resteront à clarifier."))
        forward.button(t("Continuer"), key="m3_question_next", type="primary", width="stretch",
                       on_click=state.next_question, args=(procedure,),
                       disabled=value in (None, ""))


def _summary(procedure: M3Procedure) -> None:
    answers = st.session_state.m3_answers
    if st.session_state.m3_prefilled:
        notice(t("Certaines réponses viennent de votre conversation avec l'assistant. Vérifiez-les."))
    visible = visible_questions(procedure, answers)
    with st.container(border=True, key="m3_card_summary"):
        st.subheader(t("Vos réponses") if visible else t("Aucune question nécessaire"), anchor=False)
        if not visible:
            st.write(t("Cette démarche demande les mêmes pièces à tout le monde."))
        for question in visible:
            text, action = st.columns([3, 1], vertical_alignment="center")
            value = answers.get(question.id)
            shown = t("Sans réponse") if value in (None, "") else show.option_label(question, value)
            text.html(f'<div class="m3-answer"><small dir="auto">{escape(question.label)}</small>'
                      f"<b>{escape(shown)}</b></div>")
            action.button(t("Modifier"), key=f"m3_edit_{question.id}", width="stretch",
                          on_click=state.edit_question, args=(question.id,))
        if split_documents(procedure, answers)[2]:
            notice(t("Vous pouvez continuer, mais certaines pièces resteront à clarifier et votre "
                     "dossier ne pourra pas être déclaré complet."), "warning", "alert")
    with st.container(border=True, key="m3_card_identity"):
        st.subheader(t("Votre identité (facultatif)"), anchor=False)
        st.caption(t("Sert uniquement à repérer une pièce établie à un autre nom. Sans ces "
                     "informations, vos documents sont comparés entre eux."))
        identity, suffix = st.session_state.m3_identity, st.session_state.m3_form
        last, first = st.columns(2)
        identity["last_name"] = last.text_input(
            t("Nom"), identity.get("last_name", ""), key=f"m3_last_{suffix}", max_chars=80)
        identity["first_name"] = first.text_input(
            t("Prénom"), identity.get("first_name", ""), key=f"m3_first_{suffix}", max_chars=80)
        identity["id_number"] = st.text_input(
            t("Numéro de CIN ou de carte de séjour"), identity.get("id_number", ""),
            key=f"m3_id_{suffix}", max_chars=20)
    back, forward = st.columns([1, 1.4])
    back.button(t("Retour"), key="m3_back_2", width="stretch", on_click=state.previous_question,
                args=(procedure,))
    forward.button(t("Déposer mes documents"), key="m3_next_4", type="primary", width="stretch",
                   on_click=state.go, args=(state.DOCUMENTS,), icon=":material/upload_file:")
