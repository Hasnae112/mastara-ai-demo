"""Assistant conversationnel : du besoin exprimé librement au questionnaire existant."""
from __future__ import annotations

import time
from html import escape
from typing import Optional
from urllib.parse import urlparse

import streamlit as st

from .. import presentation as show
from .. import state
from ..ai import chatbot
from ..ai.chatbot import Reply, Suggestion
from ..ai.llm_provider import display_name, local_llm
from ..ai.rag_service import catalog_index, sheet
from ..assets import svg_data_uri
from ..catalog import Catalog
from ..components import icon, notice, page_title, tag
from ..i18n import t
from ..settings import is_cloud
from ..textutils import is_arabic
from .catalog import official_link

EXAMPLES = ["Je veux faire un passeport pour mon enfant",
            "Bghit nkhrej 3a9d l'izdiad",
            "ما هي الوثائق المطلوبة لرخصة البناء؟",
            "J'habite en France et je veux renouveler ma CIN"]


def _bubble(text: str, bot: bool, caption: str = "") -> str:
    direction = "rtl" if sum(map(is_arabic, text)) > len(text) / 3 else "ltr"
    face = f'<img src="{svg_data_uri("assistant.svg")}" alt="">' if bot else ""
    who = t("Assistant") if bot else t("Vous")
    text = text.replace("« ", "«\u00a0").replace(" »", "\u00a0»")
    body = escape(text).replace("\n", "<br>")
    note = f"<small>{escape(caption)}</small>" if caption else ""
    return (f'<div class="m3-msg {"bot" if bot else "me"}">{face}<div class="m3-bubble" dir="{direction}">'
            f'<span class="m3-sr">{escape(who)} : </span>{body}{note}</div></div>')


def _full(reply: Reply) -> str:
    return f"{reply.intro}\n\n{reply.text}" if reply.intro else reply.text


def _caption(reply: Reply) -> str:
    """Dit honnêtement qui a rédigé la réponse."""
    if reply.generated:
        return t("Explication rédigée par {model}, sur cet ordinateur. Pièces recopiées de la fiche.",
                 model=display_name(local_llm().model))
    if reply.note:
        return t("L'explication de l'IA a été écartée ({reason}). La réponse vient de la fiche.",
                 reason=t(reply.note))
    if reply.kind == "proposal":
        return t("Réponse construite à partir de la fiche, sans IA générative.")
    if reply.kind == "fact":
        return t("Information recopiée de la fiche.")
    return ""


def _status_line() -> None:
    status = local_llm().status()
    if status.chat:
        model = display_name(local_llm().model)
        tags = tag(t("IA locale active : {model}", model=model), "valid", "check")
        tags += tag(t("Recherche par le sens active") if status.embedding
                    else t("Recherche par mots"), icon_name="list")
        st.html(f'<div class="m3-tags">{tags}</div>')
    elif is_cloud():
        st.html('<div class="m3-tags">' + tag(t("Recherche intelligente légère"), "valid", "check")
                + tag(t("Sans modèle génératif"), icon_name="info") + "</div>")
        st.caption(t(status.reason))
    else:
        notice(t("Assistant génératif indisponible.") + " " + t(status.reason) + " " + t(
            "Les questions guidées et la recherche dans le catalogue fonctionnent quand même."),
            "warning", "alert")


def render(catalog: Catalog) -> None:
    title, action = st.columns([3, 1], vertical_alignment="center")
    with title:
        page_title(t("Laissez-vous guider par l'IA"))
    action.button(t("Nouvelle conversation"), key="m3_chat_new", on_click=state.new_chat,
                  width="stretch", icon=":material/refresh:")
    _status_line()
    local_llm().warm_up()
    chat = st.session_state.m3_chat
    question = chat.pop("next", None)
    with st.container(key="m3_chat"):
        st.html(_bubble(t("Bonjour. Expliquez votre besoin avec vos propres mots, en français, en arabe "
                          "ou en darija. Je cherche la démarche dans notre catalogue."), True))
        for index, message in enumerate(chat["messages"]):
            if message["role"] == "user":
                st.html(_bubble(message["text"], False))
            else:
                reply = message["reply"]
                st.html(_bubble(_full(reply), True, _caption(reply)))
                last = index == len(chat["messages"]) - 1 and question is None
                place = st.container()
                _extras(reply, catalog, index, last)
                if last:  # en dernier : la fiche reste utilisable pendant la rédaction
                    with place:
                        _explain(reply, index)
        if question:
            _answer(question, catalog)
    if not chat["messages"] and not question:
        st.caption(t("Exemples de questions"))
        with st.container(horizontal=True, key="m3_chat_examples"):
            for number, text in enumerate(EXAMPLES):
                st.button(text, key=f"m3_example_{number}", on_click=state.ask, args=(text,))
    typed = st.chat_input(t("Écrivez votre question"), key="m3_chat_input", max_chars=500)
    if typed:
        state.ask(typed)
        st.rerun()
    with st.expander(t("Comment fonctionne cet assistant ?")):
        st.write(t("Il cherche dans notre liste de démarches, sans modèle génératif, et renvoie aux fiches "
                   "officielles. La conversation disparaît avec votre session. N'indiquez pas de "
                   "données personnelles.") if is_cloud() else t("Il cherche dans notre catalogue local, qui n'est pas une consultation en temps réel "
                   "d'Idarati.ma. Le modèle et la conversation restent sur cet ordinateur et "
                   "disparaissent avec votre session. N'indiquez pas de données personnelles : elles "
                   "ne sont pas nécessaires."))
        if any(show.kind(p) == "fictional" for p in catalog.procedures):
            st.toggle(t("Mode démonstration : inclure les fiches fictives"), key="m3_chat_fictional")
    st.button(t("Revenir au catalogue"), key="m3_chat_catalog", on_click=state.go,
              args=(state.CATALOG,), type="tertiary", icon=":material/arrow_back:")


def _answer(question: str, catalog: Catalog) -> None:
    """Répond tout de suite, depuis la fiche ; le modèle génératif n'intervient que sur demande."""
    chat, llm = st.session_state.m3_chat, local_llm()
    st.html(_bubble(question, False))
    place = st.empty()
    place.html(_bubble(t("Recherche dans le catalogue..."), True))
    start = time.perf_counter()
    reply = chatbot.respond(question, chat["talk"], catalog_index(catalog, llm), llm,
                            bool(st.session_state.get("m3_chat_fictional")))
    reply.search_seconds = time.perf_counter() - start
    chat["messages"] += [{"role": "user", "text": question}, {"role": "bot", "reply": reply}]
    st.rerun()


def _explain(reply: Reply, index: int) -> None:
    """Explication facultative par le modèle local, avec un délai maximal."""
    llm = local_llm()
    if not chatbot.can_explain(reply, llm):
        return
    if not st.button(t("Pourquoi cette démarche ? Expliquer avec l'IA"), key=f"m3_explain_{index}",
                     icon=":material/auto_awesome:"):
        return
    place, shown = st.empty(), ""
    place.html(_bubble(t("Rédaction en cours..."), True))
    for piece in chatbot.stream(reply, llm):
        shown += piece
        place.html(_bubble(shown, True, t("Rédaction en cours...")))
    st.rerun()


def _extras(reply: Reply, catalog: Catalog, index: int, last: bool) -> None:
    if reply.choices and last:
        with st.container(horizontal=True, key=f"m3_choices_{index}"):
            for number, choice in enumerate(reply.choices):
                st.button(choice, key=f"m3_choice_{index}_{number}", on_click=state.ask, args=(choice,))
    if reply.kind == "fact" and reply.suggestions:
        _source(reply.suggestions[0], catalog)
    elif reply.suggestions:
        if len(reply.suggestions) > 1 and reply.suggestions[0].primary:
            _card(reply.suggestions[0], catalog, index, 0, last)
            with st.expander(t("Autres démarches proches ({n})", n=len(reply.suggestions) - 1)):
                for number, item in enumerate(reply.suggestions[1:], 1):
                    _card(item, catalog, index, number, last)
        else:
            for number, item in enumerate(reply.suggestions):
                _card(item, catalog, index, number, last)


def _source(item: Suggestion, catalog: Catalog) -> None:
    procedure = catalog.get(item.key)
    consulted = show.consulted(procedure) if procedure else None
    when = " " + t("Fiche consultée le {date}.", date=consulted) if consulted else ""
    link = (f'<a href="{escape(item.url)}" target="_blank" rel="noopener noreferrer">'
            f"{escape(urlparse(item.url).hostname or item.url)}</a>"
            if (item.url or "").startswith("http") else escape(item.name))
    st.html(f'<p class="m3-source">{icon("file", 15)} {escape(t("Source :"))} '
            f'<span dir="auto">{link}</span>.{escape(when)}</p>')


def _card(item: Suggestion, catalog: Catalog, index: int, number: int, last: bool) -> None:
    procedure = catalog.get(item.key)
    if procedure is None:
        return
    suffix = f"{index}_{number}"
    with st.container(border=True, key=f"m3_card_chat_{suffix}"):
        status = (tag(t("Procédure validée"), "valid", "check") if item.validated
                  else tag(t("Procédure en cours de validation"), icon_name="clock"))
        fictional = tag(t("Fictive"), "fictional") if show.kind(procedure) == "fictional" else ""
        if procedure.reference_only:
            status = tag(t("Pièces non reproduites ici"), icon_name="info")
        st.html(f'<div class="m3-proc"><div class="m3-tags">{fictional}{status}</div>'
                f'<h3 dir="auto">{escape(item.name)}</h3></div>')
        if procedure.reference_only:
            official_link(procedure)
            return
        with st.expander(t("Voir les pièces exigées")):
            _documents(procedure)
        _source(item, catalog)
        if not last:
            return
        answers = chatbot.prefill(procedure, st.session_state.m3_chat["talk"].need)
        if answers:
            labels = {q.id: q for q in procedure.questions}
            known = " ; ".join(f"{labels[k].label} {show.option_label(labels[k], v)}"
                               for k, v in answers.items())
            notice(t("J'ai compris : {answers}. Confirmez pour préremplir le questionnaire.",
                     answers=known))
        start, sheet_button = st.columns([1.5, 1])
        start.button(t("Confirmer et commencer la vérification") if answers
                     else t("Commencer la vérification"), key=f"m3_chat_start_{suffix}", type="primary",
                     on_click=state.start_from_chat, args=(item.key, answers), width="stretch")
        sheet_button.button(t("Voir la fiche"), key=f"m3_chat_detail_{suffix}", width="stretch",
                            on_click=state.open_detail, args=(item.key,))
        if answers:
            st.button(t("Commencer sans ces réponses"), key=f"m3_chat_plain_{suffix}", type="tertiary",
                      on_click=state.start_from_chat, args=(item.key, {}))


def _documents(procedure) -> None:
    content = sheet(procedure)

    def block(title: str, names: list[str], note: Optional[str] = None) -> str:
        if not names:
            return ""
        small = f"<p>{escape(note)}</p>" if note else ""
        return (f'<div class="m3-group"><h4>{escape(title)} <span>{len(names)}</span></h4>{small}<ul>'
                + "".join(f'<li dir="auto">{escape(n)}</li>' for n in names) + "</ul></div>")
    html = (block(t("Obligatoires"), content.certain)
            + block(t("Selon votre situation"), [name for name, _ in content.conditional])
            + block(t("Facultatives"), content.optional)
            + block(t("À confirmer"), content.uncertain,
                    t("La source est incomplète : à vérifier auprès de l'administration.")))
    st.html(html or f"<p>{escape(t('Aucune pièce certaine à ce stade.'))}</p>")
