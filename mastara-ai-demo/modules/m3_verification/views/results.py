"""Bilan : score, actions à mener, détail par pièce, exports."""
from __future__ import annotations

from datetime import date, datetime
from html import escape
from typing import Callable, Optional

import streamlit as st

from .. import presentation as show
from .. import state
from ..ai.expiration_alerts import LEVEL_LABELS
from ..ai.explainability import simplify
from ..ai.llm_provider import display_name, local_llm
from ..components import (donut, icon, notice, page_title, status_tag, tag,
                          unconfirmed_section)
from ..i18n import language, t, te
from ..models import M3Procedure, VerificationResult
from ..pdf_generator import export_json, generate_pdf_report
from ..service import verify_dossier

_PRIORITY_ICONS = {"high": "alert", "medium": "help", "low": "info"}


def render(procedure: M3Procedure, export: Optional[Callable] = None) -> VerificationResult:
    """Affiche le bilan et renvoie le résultat affiché, pour ne pas le recalculer.

    `export(produire)` enveloppe la création d'un fichier : l'application hôte y contrôle la session
    au moment du téléchargement. Sans lui, les fichiers sont préparés à l'affichage.
    """
    result = verify_dossier(procedure, state.profile(), state.uploads(), date.today(),
                            st.session_state.m3_cache)
    page_title(t("Votre bilan"), show.display_name(procedure))
    _score(result)
    _alerts(result)
    todo, side = st.columns([1.75, 1], gap="large")
    with todo, st.container(border=True, key="m3_card_todo"):
        st.subheader(t("Ce qu'il vous reste à faire"), anchor=False)
        _todo(result)
    with side, st.container(border=True, key="m3_card_actions"):
        st.subheader(t("Et maintenant ?"), anchor=False)
        _actions(result, export)
    with st.container(border=True, key="m3_card_table"):
        st.subheader(t("Détail par pièce"), anchor=False)
        _table(result)
    _diagnostic(result)
    _cross_checks(result)
    unconfirmed_section(result.unconfirmed_groups, result.procedure_source_url)
    _more(result)
    st.html(f'<p class="m3-disclaimer">{escape(te(result.disclaimer))}</p>')
    return result


def _score(result: VerificationResult) -> None:
    verdict = show.verdict(result)
    unsure = result.count("unverifiable") + result.count("inconsistent")
    stats = [("valid", "check", result.count("valid"), t("Conformes")),
             ("missing", "cross", result.count("missing"), t("Manquants")),
             ("expired", "clock", result.count("expired"), t("Expirés")),
             ("unverifiable", "help", unsure, t("À vérifier ou incohérents"))]
    note = ""
    if result.computable and result.mandatory_total:
        note = t("Pièces obligatoires conformes : {valid} sur {total}.",
                 valid=result.mandatory_valid, total=result.mandatory_total)
    if result.confirmed_count:
        note += " " + t("{n} autre(s) vérifiée(s) par vous, hors contrôle automatique.", n=result.confirmed_count)
    if result.completeness_note:
        note += " " + te(result.completeness_note)
    with st.container(border=True, key="m3_card_score"):
        ring = donut(result.completeness, result.computable, verdict.tone,
                     show.is_provisional(result))
        st.html(
            f'<div class="m3-score">{ring}'
            f"<div><h2>{escape(verdict.title)}</h2><p>{escape(verdict.summary)}</p>"
            f'<p style="margin-top:.45rem">{escape(note)}</p></div></div>'
            '<div class="m3-stats">' + "".join(
                f'<div class="{css}"><b>{icon(i, 20)}{value}</b>{escape(label)}</div>'
                for css, i, value, label in stats) + "</div>")


def _todo(result: VerificationResult) -> None:
    html, previous, number = [], None, 0
    for action in show.actions(result):
        if action.priority != previous:
            html.append("</ol>" if previous else "")
            html.append(f'<h4 class="{action.priority}">{icon(_PRIORITY_ICONS[action.priority])}'
                        f'{escape(t(show.PRIORITY_LABELS[action.priority]))}</h4>'
                        f'<ol start="{number + 1}">')
            previous = action.priority
        number += 1
        html.append(f"<li>{escape(te(action.text))}</li>")
    if not html:
        html.append(f"<p>{escape(t('Aucune action nécessaire.'))}</p>")
    st.html(f'<div class="m3-todo">{"".join(html)}{"</ol>" if previous else ""}</div>')


def _actions(result: VerificationResult, export: Optional[Callable] = None) -> None:
    fictional = bool(st.session_state.m3_scenario)
    prepare = export or (lambda produce: produce())
    if not result.ready:
        st.button(t("Corriger mon dossier"), key="m3_fix", width="stretch", type="primary",
                  on_click=state.go, icon=":material/edit:",
                  args=(state.PROFILE if result.to_clarify else state.DOCUMENTS,))
    stamp = result.reference_date.isoformat()
    st.download_button(
        t("Télécharger le rapport PDF"), key="m3_pdf", width="stretch",
        type="primary" if result.ready else "secondary", on_click="ignore",
        data=prepare(lambda: generate_pdf_report(result, datetime.now(), fictional)),
        file_name=f"rapport_mastara_{stamp}.pdf", mime="application/pdf",
        icon=":material/picture_as_pdf:")
    st.download_button(
        t("Exporter le résultat (JSON)"), key="m3_json", width="stretch", data=prepare(lambda: export_json(result)),
        file_name=f"resultat_mastara_{stamp}.json", mime="application/json",
        icon=":material/data_object:", on_click="ignore")
    if result.ready:
        st.button(t("Modifier mon dossier"), key="m3_fix", width="stretch", on_click=state.go,
                  args=(state.DOCUMENTS,), icon=":material/edit:")
    st.button(t("Nouvelle vérification"), key="m3_new", width="stretch", on_click=state.restart,
              args=(state.CATALOG,), icon=":material/refresh:")
    if language() == "ar":
        st.caption(t("Le rapport PDF est rédigé en français."))


def _table(result: VerificationResult) -> None:
    if not result.documents and not result.to_clarify:
        st.write(t("Aucune pièce contrôlée dans cette situation."))
    heads = [t("Pièce"), t("Statut"), t("Motif"), t("Action recommandée")]
    rows = []
    for document in result.documents:
        kind = t("Obligatoire") if document.mandatory else t("Facultative")
        file = (f"<small>{escape(t('Fichier : {name}', name=document.filename))}</small>"
                if document.filename else "")
        action = te(document.recommendation) if document.recommendation else (
            t("Rien à faire") if document.status == "valid" or not document.mandatory else "")
        rows.append((f'<b dir="auto">{escape(document.name)}</b><small>{escape(kind)}</small>',
                     status_tag(document.status, document.mandatory, document.confirmed),
                     escape(te(document.reason)) + file, escape(action)))
    for item in result.to_clarify:
        rows.append((f'<b dir="auto">{escape(item.name)}</b>'
                     f'<small>{escape(t("Selon votre situation"))}</small>',
                     tag(t("À clarifier"), "expired", "help"),
                     escape(t("Question sans réponse : {question}", question=item.question)),
                     escape(t("Complétez le questionnaire."))))
    if rows:
        st.html('<table class="m3-table"><thead><tr>'
                + "".join(f'<th scope="col">{escape(h)}</th>' for h in heads) + "</tr></thead><tbody>"
                + "".join(f"<tr><td>{a}</td><td>{b}</td>"
                          f'<td data-label="{escape(heads[2])}">{c}</td>'
                          f'<td data-label="{escape(heads[3])}">{d}</td></tr>' for a, b, c, d in rows)
                + "</tbody></table>")
    if result.not_applicable:
        st.caption(t("Non demandé dans votre situation : {names}.",
                     names=" ; ".join(result.not_applicable)))


_ALERT_ICONS = {"expired": "cross", "imminent": "bell", "soon": "clock", "valid": "check",
                "unknown": "help", "not_applicable": "info"}


def _alerts(result: VerificationResult) -> None:
    """Dates d'expiration, de la plus urgente à la plus lointaine."""
    if not result.alerts:
        return
    order = list(_ALERT_ICONS)
    html = []
    for alert in sorted(result.alerts, key=lambda a: order.index(a.level)):
        days = ""
        if alert.days_left is not None:
            days = t("{n} j", n=alert.days_left)
        html.append(
            f'<div class="m3-alert {alert.level}">{icon(_ALERT_ICONS[alert.level], 22)}<span>'
            f"<b>{escape(t(LEVEL_LABELS[alert.level]))}</b><br>{escape(te(alert.message))}</span>"
            f"<b>{escape(days)}</b></div>")
    with st.container(border=True, key="m3_card_alerts"):
        st.subheader(t("Dates d'expiration"), anchor=False)
        st.html(f'<div class="m3-alerts">{"".join(html)}</div>')


def _origin(origin: str) -> str:
    return {"lecture": t("lue dans le document"), "ia": t("proposée par l'IA locale"),
            "declare": t("corrigée par vous")}[origin]


def _diagnostic(result: VerificationResult) -> None:
    documents = [d for d in result.documents if d.explanation]
    if not documents:
        return
    st.subheader(t("Comprendre le résultat de chaque pièce"), anchor=False)
    outcome = {"ok": t("satisfait"), "ko": t("non satisfait"), "unknown": t("non vérifiable"),
               "na": t("sans objet")}
    for document in documents:
        why = document.explanation
        with st.expander(f"{document.name} : {t(why.status)}"):
            link = escape(why.reference)
            if (why.reference_url or "").startswith("http"):
                link = (f'<a href="{escape(why.reference_url)}" target="_blank" rel="noopener '
                        f'noreferrer">{link}</a>')
            rows = [(t("Document attendu"), escape(why.expected)),
                    (t("Document détecté"), escape(te(why.detected))),
                    (t("Statut"), status_tag(document.status, document.mandatory, document.confirmed)),
                    (t("Informations utilisées"), escape(why.information or t("Aucune"))),
                    (t("Règle appliquée"), escape(te(why.rule))), (t("Motif"), escape(te(why.reason))),
                    (t("Action recommandée"), escape(te(why.action))), (t("Référence"), link)]
            st.html('<dl class="m3-why">' + "".join(
                f'<dt>{escape(a)}</dt><dd dir="auto">{b}</dd>' for a, b in rows) + "</dl>")
            if document.fields:
                st.html('<div class="m3-fields"><b>' + escape(t("Informations extraites")) + "</b><ul>"
                        + "".join(
                    f'<li>{escape(t(f.label))} : <b dir="auto">{escape(f.value)}</b> <small>('
                    f"{escape(_origin(f.origin))}"
                    + (f", {escape(t('page {n}', n=f.page))} : « {escape(f.excerpt or '')} »"
                       if f.page else "") + ")</small></li>" for f in document.fields) + "</ul></div>")
            st.html("<b>" + escape(t("Contrôles effectués")) + "</b><ul>" + "".join(
                f"<li>{escape(te(c.name))}, {escape(outcome[c.outcome])} : {escape(te(c.detail))}</li>"
                for c in document.checks) + "</ul>")
            _simplify(document)


def _simplify(document) -> None:
    """Reformulation facultative par le modèle local ; le statut n'en dépend jamais."""
    llm = local_llm()
    if language() == "ar" or not llm.status().chat:
        return
    memory = st.session_state.setdefault("m3_simple", {})
    facts = f"{document.name}|{document.status}|{document.reason}"
    if st.button(t("Expliquer plus simplement"), key=f"m3_simple_{document.document_id}",
                 icon=":material/auto_awesome:"):
        with st.spinner(t("Rédaction en cours...")):
            memory[facts] = simplify(document.explanation, document.status, llm) or ""
    if memory.get(facts):
        notice(memory[facts])
        st.caption(t("Reformulé par {model}, sur cet ordinateur. Le statut reste décidé par les règles.",
                     model=display_name(llm.model)))
    elif facts in memory:
        st.caption(t("La reformulation n'était pas fidèle : elle a été écartée."))


def _cross_checks(result: VerificationResult) -> None:
    if not result.cross_checks:
        return
    kinds = {"concordant": ("valid", "check", t("Concordant")),
             "accepted": ("", "info", t("Différence admise")),
             "variation": ("expired", "help", t("Variante à confirmer")),
             "different": ("missing", "alert", t("Différence à vérifier")),
             "incomparable": ("", "help", t("Non comparable"))}
    with st.container(border=True, key="m3_card_cross"):
        st.subheader(t("Comparaison entre vos documents"), anchor=False)
        st.caption(t("Seules les pièces de la même personne sont comparées. Une ressemblance n'est "
                     "jamais une preuve d'identité."))
        st.html('<table class="m3-table"><thead><tr>' + "".join(
            f'<th scope="col">{escape(h)}</th>' for h in (
                t("Information"), t("Résultat"), t("Valeurs comparées"), t("Explication")))
            + "</tr></thead><tbody>" + "".join(
            f"<tr><td><b>{escape(t(c.field))}</b></td><td>"
            f"{tag(kinds[c.outcome][2], kinds[c.outcome][0], kinds[c.outcome][1])}</td>"
            f'<td><span dir="auto">{escape(c.left_value)}</span><small>{escape(c.left)}</small>'
            f'<span dir="auto">{escape(c.right_value)}</span><small>{escape(c.right)}</small></td>'
            f"<td>{escape(te(c.message))}</td></tr>" for c in result.cross_checks) + "</tbody></table>")


def _more(result: VerificationResult) -> None:
    remarks = [f"{f.filename} : {te(f.note)}" for f in result.files if f.note]
    remarks += [te(w) for w in result.warnings]
    if remarks:
        with st.expander(t("Points d'attention")):
            st.html("<ul>" + "".join(f'<li dir="auto">{escape(r)}</li>' for r in remarks) + "</ul>")
    if result.contains_fictional_documents and not st.session_state.m3_scenario:
        notice(t("Le dossier contient des documents fictifs de test."), "demo", "alert")
