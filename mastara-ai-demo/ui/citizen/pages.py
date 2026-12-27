"""Espace citoyen. Les étapes de vérification, la fiche et l'assistant sont les vues de M3."""
from __future__ import annotations

import re
from html import escape

import streamlit as st

from backend import facade
from modules.m3_verification import presentation as show
from modules.m3_verification import state
from modules.m3_verification.catalog import Catalog, procedure_key
from modules.m3_verification.components import TONES, icon, notice, page_title, tag
from modules.m3_verification.i18n import language
from modules.m3_verification.views import assistant, documents, info, results
from modules.m3_verification.views import catalog as catalog_view
from modules.m3_verification.views import profile as situation

from .. import auth, dossiers, nav, services
from ..components import empty, flash, header, heading, local_time, service_error, stat, stats, table
from ..i18n import tr

_STEPS = {state.CATALOG: "Procédure", state.PROFILE: "Situation", state.DOCUMENTS: "Documents",
          state.RESULTS: "Bilan"}


# ------------------------------------------------------------------ tableau de bord

def dashboard(catalog: Catalog) -> None:
    session = st.session_state
    name = facade.require(services.token())["name"]
    header(tr("Bonjour {name}", name=name) if name else tr("Bonjour"),
           tr("Retrouvez vos dossiers et ce qu'il reste à faire avant de vous déplacer."))
    opened = list(session.ui_dossiers.values())
    checked = [d for d in opened if d["result"]]
    remaining = sum(dossiers.to_fix(d["result"]) for d in checked)
    stats(stat(tr("Dossiers ouverts"), len(opened), tr("dans cette session"), "file"),
          stat(tr("Dossiers vérifiés"), len(checked), tr("bilan disponible"), "file-check"),
          stat(tr("Pièces à régler"), remaining, tr("obligatoires, manquantes ou non conformes"), "alert",
               "warn" if remaining else ""),
          stat(tr("Démarches disponibles"), len(services.real_procedures(catalog)),
               tr("validées et publiées"), "list"))
    heading(tr("Mes dossiers"))
    if not opened:
        with st.container(border=True, key="ui_card_empty"):
            empty(tr("Aucun dossier pour le moment"),
                  tr("Choisissez une démarche pour connaître vos pièces et vérifier vos documents."), "file-check")
            _, left, right, _ = st.columns([1, 1.5, 1.5, 1])
            left.button(tr("Choisir une démarche"), key="ui_start", type="primary", width="stretch",
                        icon=":material/search:", on_click=nav.go, args=("procedures",))
            right.button(tr("Décrire mon besoin"), key="ui_ask", width="stretch",
                         icon=":material/forum:", on_click=nav.go, args=("assistant",))
    for dossier in sorted(opened, key=lambda d: d["opened"], reverse=True):
        _dossier(dossier, catalog)
    if opened:
        st.caption(tr("Vos dossiers et vos fichiers restent dans cette session et disparaissent à la "
                      "fermeture de cet espace. Enregistrez un résumé depuis le bilan pour le garder."))
    _history()
    if not opened:
        _starters(catalog)


def _starters(catalog: Catalog) -> None:
    """Accès direct à quelques démarches officielles, une par administration."""
    heading(tr("Démarches officielles"), tr("Relevées sur Idarati.ma, avec leurs pièces et leur source."))
    chosen = list({p.administration: p for p in reversed(catalog.procedures)}.values())[:4]
    for start in range(0, len(chosen), 2):
        for column, procedure in zip(st.columns(2), chosen[start:start + 2]):
            key = procedure_key(procedure)
            with column, st.container(border=True, key=f"ui_card_start_{key.replace(':', '_')}", height="stretch",
                                      vertical_alignment="distribute"):
                st.html(f'<div class="m3-proc"><h3 dir="auto">'
                        f'{escape((language() == "ar" and procedure.name_ar) or procedure.name)}</h3>'
                        f'<p class="sub" dir="auto">{escape(procedure.administration)}</p></div>')
                st.button(tr("Vérifier mon dossier"), key=f"ui_start_{key}", width="stretch",
                          on_click=state.select_procedure, args=(key,))


def _history() -> None:
    """Résumés que le citoyen a choisi de conserver dans son compte."""
    try:
        rows = services.history()
    except services.ServiceError as error:
        service_error(error)
        return
    if not rows:
        return
    heading(tr("Historique des vérifications"), tr("Résumés enregistrés sur ce poste. Aucun fichier "
                                                   "n'est conservé."))
    with st.container(border=True, key="ui_card_history"):
        table([tr("Date"), tr("Démarche"), tr("Résultat"), tr("Complétude")], [
            [escape(local_time(r["created"])), f'<span dir="auto">{escape(r["procedure"])}</span>',
             escape(r["summary"]), "–" if r["score"] is None else f"{r['score']} %"] for r in rows[:20]],
            numeric=[3])


def _percent(result) -> str:
    return f"{result.completeness} %" if result.computable else "–"


def _dossier(dossier: dict, catalog: Catalog) -> None:
    published = catalog.get(dossier["state"]["m3_procedure"]) is not None
    result, key = dossier["result"], dossier["id"]
    with st.container(border=True, key=f"ui_card_dossier_{key}"):
        text, actions = st.columns([2.6, 1], vertical_alignment="center", gap="large")
        angle = result.completeness * 3.6 if result and result.computable else 0
        color = TONES[show.verdict(result).tone] if result else "#DDE6E3"
        label = _percent(result) if result else "–"
        if result:
            unsure = result.count("unverifiable") + result.count("inconsistent")
            groups = [(result.count("valid"), "{n} conforme(s)", "valid", "check"),
                      (result.count("missing"), "{n} manquante(s)", "missing", "cross"),
                      (result.count("expired"), "{n} expirée(s)", "expired", "clock"),
                      (unsure, "{n} à vérifier", "unverifiable", "help")]
            tags = "".join(tag(tr(words, n=n), css, sign) for n, words, css, sign in groups if n)
            line = show.verdict(result).title
        else:
            tags = tag(tr("Pas encore vérifié"), icon_name="clock")
            line = tr("Étape : {step}", step=tr(_STEPS[dossier["step"]]))
        if not published:
            tags = tag(tr("Fiche en révision"), "expired", "clock")
            line = tr("L'administration a retiré cette fiche pour la corriger. Votre dossier est conservé.")
        text.html(
            f'<div class="ui-file"><div class="ui-ring" role="img" aria-label="{escape(tr("Complétude"))} : '
            f'{escape(label)}" style="background:conic-gradient({color} {angle:.0f}deg, #DDE6E3 0deg)">'
            f'<span>{escape(label)}</span></div><div><h3 dir="auto">{escape(dossier["name"])}</h3>'
            f'<p>{escape(line)}</p><div class="m3-tags">{tags}</div></div></div>')
        with actions:
            st.button(tr("Reprendre"), key=f"ui_resume_{key}", type="primary", width="stretch", disabled=not published,
                      on_click=auth.if_signed_in(dossiers.resume), args=(key,))
            report, remove = st.columns(2)
            if result:
                report.download_button(
                    tr("Rapport PDF"), key=f"ui_pdf_{key}", width="stretch", on_click="ignore",
                    data=services.protected(lambda: dossiers.report(dossier)), mime="application/pdf",
                    file_name=f"rapport_mastara_{result.reference_date.isoformat()}.pdf")
            remove.button(tr("Retirer"), key=f"ui_remove_{key}", width="stretch", type="tertiary",
                          on_click=auth.if_signed_in(dossiers.remove), args=(key,))


# ------------------------------------------------------------------ démarches et dossier

def catalogue(catalog: Catalog) -> None:
    detail = catalog.get(st.session_state.m3_detail or "")
    if st.session_state.m3_page == "detail" and detail:
        catalog_view.render_detail(detail, lambda: _provenance(detail))
        return
    if catalog.procedures:
        catalog_view.render(catalog)
    else:
        page_title(tr("Procédures"))
        with st.container(border=True, key="ui_card_unpublished"):
            empty(tr("Aucune démarche publiée"), tr("Les fiches apparaissent ici dès qu'un administrateur les a "
                                                    "validées."), "clock")
            st.button("Passer au catalogue administrateur", key="local_to_admin",
                      on_click=auth.switch_to_catalogue, icon=":material/swap_horiz:")
    _pending()


def _pending() -> None:
    """Démarches connues mais pas validées : jamais présentées comme vérifiées."""
    try:
        rows = services.pending_procedures()
    except services.ServiceError as error:
        service_error(error)
        return
    if not rows:
        return
    with st.expander(tr("Démarches en attente de validation ({n})", n=len(rows))):
        st.caption(tr("Leurs pièces ne sont pas encore confirmées. Consultez la page officielle avant de vous "
                      "déplacer."))
        table([tr("Démarche"), tr("Administration"), ""], [
            [f'<span dir="auto">{escape((language() == "ar" and r["name_ar"]) or r["title"])}</span>', f'<span dir="auto">{escape(r["administration"])}</span>',
             f'<a href="{escape(r["url"])}" target="_blank" rel="noopener noreferrer" style="white-space:nowrap">Idarati.ma</a>'] for r in rows])


def _provenance(procedure) -> None:
    """Preuve d'origine de la fiche, et ce que le portail ne dit pas."""
    try:
        record = services.official_record(procedure.procedure_id)
    except services.ServiceError as error:
        service_error(error)
        return
    moment = local_time(record["checked"]).split(" ")[0]
    notice(tr("Fiche officielle d'Idarati.ma, contrôlée le {date} : le contenu relevé est identique à la page "
              "publiée.", date=moment), "", "check")
    waiting = [d for d in record["documents"] if d["status"] == "confirm"]
    if waiting:
        notice(tr("Le portail ne précise pas {n} ligne(s) de cette fiche. Elles sont signalées ci-dessous, à "
                  "confirmer auprès de l'administration.", n=len(waiting)), "warning", "alert")
    missing = [services.QUALITY_FIELDS[name] for name in record["missing"] if name in services.QUALITY_FIELDS]
    if missing:
        st.caption(tr("Non communiqué par le portail : {names}.", names=", ".join(map(tr, missing)).lower()))


def verification(catalog: Catalog) -> None:
    session = st.session_state
    procedure = catalog.get(session.m3_procedure or "")
    if procedure is None:
        page_title(tr("Mon dossier"))
        with st.container(border=True, key="ui_card_none"):
            empty(tr("Aucun dossier pour le moment"),
                  tr("Choisissez une démarche pour connaître vos pièces et vérifier vos documents."), "file-check")
            _, middle, _ = st.columns([1.4, 1, 1.4])
            middle.button(tr("Choisir une démarche"), key="ui_choose", type="primary", width="stretch",
                          on_click=nav.go, args=("procedures",))
        if session.ui_dossiers:
            heading(tr("Mes dossiers"))
            for dossier in session.ui_dossiers.values():
                _dossier(dossier, catalog)
        return
    if session.m3_step < state.PROFILE:
        nav.go("dossier")
    _stepper(session.m3_step)
    if procedure.unconfirmed:
        notice(tr("Le portail ne précise pas {n} ligne(s) de cette fiche. Elles sont signalées ci-dessous, à "
                  "confirmer auprès de l'administration.", n=len(procedure.unconfirmed)), "warning", "alert")
    if "upload_error" in session:  # posé par le contrôle des fichiers du backend
        notice(session.pop("upload_error"), "error", "alert")
    if session.m3_step != state.RESULTS:
        {state.PROFILE: situation, state.DOCUMENTS: documents}[session.m3_step].render(procedure)
        return
    result = results.render(procedure, services.protected)
    dossier = dossiers.record_result(catalog, result)
    _keep(dossier, result)


def _keep(dossier: dict, result) -> None:
    """Conservation facultative d'un résumé, une fois par version du dossier."""
    with st.container(border=True, key="ui_card_keep"):
        text, action = st.columns([3, 1], vertical_alignment="center")
        text.write(tr("Garder un résumé sur ce poste : date, démarche, taux et nombre de pièces conformes. "
                      "Aucun fichier n'est conservé."))
        done = dossier.get("saved") == dossiers.saved_key(dossier)
        if action.button(tr("Résumé enregistré") if done else tr("Enregistrer le résumé"), key="ui_save_result",
                         width="stretch", disabled=done, icon=":material/bookmark:"):
            try:
                services.save_result(result)
            except services.ServiceError as error:
                service_error(error)
            else:
                dossier["saved"] = dossiers.saved_key(dossier)
                flash(tr("Résumé enregistré dans votre historique."))
                st.rerun()


def _stepper(step: int) -> None:
    items = []
    for number, (value, label) in enumerate(_STEPS.items(), 1):
        css = "done" if value < step else "now" if value == step else ""
        mark = icon("check", 15) if value < step else f"{number}."
        now = ' aria-current="step"' if value == step else ""
        items.append(f'<li class="{css}"{now}>{mark} <span>{escape(tr(label))}</span></li>')
    st.html(f'<ol class="m3-steps" aria-label="{escape(tr("Progression"))}">{"".join(items)}</ol>')


def chat(catalog: Catalog) -> None:
    # Seuls les titres publics et les liens sont indexés avant publication.
    from modules.m3_verification.models import M3Procedure

    try:
        pending = services.pending_procedures()
    except services.ServiceError as error:
        service_error(error)
        pending = []
    published = {p.procedure_id for p in catalog.procedures}
    links = [M3Procedure(procedure_id=row["procedure_id"], name=row["title"], name_ar=row["name_ar"],
                         administration=row["administration"], source_url=row["url"],
                         source="idarati", origin="catalog", reference_only=True)
             for row in pending if row["procedure_id"] not in published and row["url"]]
    assistant.render(Catalog([*catalog.procedures, *links], catalog.messages, catalog.path))


# ------------------------------------------------------------------ profil et aide

def profile(catalog: Catalog) -> None:
    saved, user = st.session_state.ui_profile, facade.require(services.token())
    header(tr("Mon profil"), tr("Votre identité sert à repérer une pièce établie à un autre nom. Elle "
                                "préremplit vos nouveaux dossiers."))
    st.html(f'<p dir="auto"><b>{escape(user["name"])}</b></p>')
    with st.container(border=True, key="ui_card_profile"), st.form("ui_profile_form", border=False):
        last, first = st.columns(2)
        values = {
            "last_name": last.text_input(tr("Nom"), saved.get("last_name", ""), max_chars=80),
            "first_name": first.text_input(tr("Prénom"), saved.get("first_name", ""), max_chars=80),
            "id_number": st.text_input(tr("Numéro de CIN ou de carte de séjour"),
                                       saved.get("id_number", ""), max_chars=20)}
        if st.form_submit_button(tr("Enregistrer"), type="primary"):
            values = {k: v.strip() for k, v in values.items()}
            if not any(values.values()):
                notice(tr("Indiquez au moins un nom, un prénom ou un numéro."), "error", "alert")
            elif values["id_number"] and not re.fullmatch(r"[A-Za-z0-9 ]+", values["id_number"]):
                notice(tr("Le numéro ne doit contenir que des lettres et des chiffres."), "error", "alert")
            else:
                dossiers.save_profile(values)
                flash(tr("Profil enregistré."))
                st.rerun()
    with st.container(border=True, key="ui_card_data"):
        st.subheader(tr("Mes données"), anchor=False)
        st.write(tr("Supprime votre profil, vos dossiers, vos fichiers et la conversation de cette session."))
        sure = st.checkbox(tr("Effacer aussi l'historique enregistré sur ce poste"), key="ui_erase_history")
        if st.button(tr("Effacer toutes mes données"), key="ui_erase", icon=":material/delete:"):
            try:
                if sure:
                    services.clear_history()
            except services.ServiceError as error:
                service_error(error)
                return
            dossiers.erase()
            flash(tr("Vos données ont été effacées."))
            st.rerun()


def help_center(catalog: Catalog) -> None:
    page = st.session_state.m3_page if st.session_state.m3_page in info.PAGES else "help"
    with st.container(horizontal=True, key="ui_help_pages"):
        for name, label in info.PAGES.items():
            st.button(tr(label), key=f"ui_help_{name}", type="primary" if name == page else "secondary",
                      on_click=state.open_page, args=(name,))
    if page == "privacy":
        notice(tr("Ce poste conserve les résumés que vous choisissez "
                  "d'enregistrer. Le texte ci-dessous concerne vos documents."))
    info.render(page, catalog)
    if page == "privacy":  # son bouton d'effacement ne connaît que le dossier de M3 (voir app.py)
        st.session_state.ui_privacy_chat = st.session_state.m3_chat
