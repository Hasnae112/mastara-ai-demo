"""Composants d'affichage réutilisables. Tout texte variable est échappé ici."""
from __future__ import annotations

from html import escape
from typing import Optional

import streamlit as st

from . import presentation as show
from .assets import svg_data_uri
from .i18n import t
from .models import STATUS_LABELS, M3Document, M3Procedure, UnconfirmedGroup

STATUS_ICONS = {"valid": "check", "missing": "cross", "expired": "clock",
                "unverifiable": "help", "inconsistent": "alert"}
TONES = {"success": "#16794B", "warning": "#A15C00"}


def icon(name: str, size: int = 18) -> str:
    return (f'<span class="m3-i m3-i-{name}" style="width:{size}px;height:{size}px" '
            'aria-hidden="true"></span>')


def picture(name: str, alt: str) -> str:
    return f'<img src="{svg_data_uri(name)}" alt="{escape(alt)}">'


def original(text: str) -> str:
    """Contenu administratif conservé dans sa langue, quel que soit le sens de lecture."""
    return f'<span dir="auto">{escape(text)}</span>'


def tag(text: str, kind: str = "", icon_name: str = "") -> str:
    image = icon(icon_name, 14) if icon_name else ""
    return f'<span class="m3-tag {kind}">{image}{escape(text)}</span>'


def status_tag(status: str, mandatory: bool = True, confirmed: bool = False) -> str:
    if confirmed:
        return tag(t("Vérifié par vous"), status, "check")
    if status == "missing" and not mandatory:
        return tag(t("Non fournie"), icon_name="circle")
    return tag(t(STATUS_LABELS[status]), status, STATUS_ICONS[status])


def procedure_tags(procedure: M3Procedure) -> str:
    # posé par l'application quand la fiche a été comparée à la page officielle
    verified = procedure.procedure_id in st.session_state.get("m3_official", ())
    kind = show.kind(procedure)
    output = tag(t(show.KINDS[kind]), kind)
    if procedure.reference_only:
        output += tag(t("Pièces non reproduites ici"), icon_name="info")
    elif show.is_validated(procedure):
        output += tag(t("Procédure validée"), "valid", "check")
    elif verified:
        output += tag(t("Source officielle vérifiée"), "valid", "check")
        if procedure.unconfirmed:
            output += tag(t("{n} à confirmer", n=len(procedure.unconfirmed)), "expired", "help")
    else:
        output += tag(t("Procédure en cours de validation"), icon_name="clock")
    if procedure.category:
        output += tag(procedure.category)
    return f'<div class="m3-tags">{output}</div>'


def notice(text: str, tone: str = "", icon_name: str = "info", html: bool = False) -> None:
    role = ' role="alert"' if tone == "error" else ""
    body = text if html else escape(text)
    st.html(f'<div class="m3-notice {tone}"{role}>{icon(icon_name)}<span>{body}</span></div>')


def list_item(icon_name: str, title: str, details: list[str], css: str = "", extra: str = "") -> str:
    notes = "".join(f'<small dir="auto">{escape(d)}</small>' for d in details if d)
    return (f'<li class="{css}">{icon(icon_name)}<span><b dir="auto">{escape(title)}</b>'
            f"{extra}{notes}</span></li>")


def item_list(items: list[str], empty: str) -> str:
    if not items:
        return f"<p>{escape(empty)}</p>"
    return f'<ul class="m3-list">{"".join(items)}</ul>'


def section(title: str, items: list[str], caption: str = "") -> str:
    """Groupe de pièces titré et compté ; rien si le groupe est vide."""
    if not items:
        return ""
    note = f"<p>{escape(caption)}</p>" if caption else ""
    return (f'<div class="m3-group"><h4>{escape(title)} <span>{len(items)}</span></h4>{note}'
            f'<ul class="m3-list">{"".join(items)}</ul></div>')


def document_details(document: M3Document, *details: str) -> list[str]:
    """Précisions communes à toutes les listes de pièces."""
    output = list(details)
    if document.help:
        output.append(document.help)
    if document.validity_days:
        output.append(t("Datée de {n} jours au maximum", n=document.validity_days))
    if document.abridged:
        output.append(t("Énoncé abrégé : le texte intégral figure sur la page officielle."))
    return output


def unconfirmed_section(groups: list[UnconfirmedGroup], source_url: Optional[str],
                        expanded: bool = False) -> None:
    """Pièces ambiguës : repliées, comptées, expliquées une seule fois."""
    count = show.unconfirmed_count(groups)
    if not count:
        return
    with st.expander(t("Pièces à confirmer ({n})", n=count), expanded=expanded,
                     icon=":material/help:"):
        html = [f'<p class="m3-lead">{escape(t(show.UNCONFIRMED_NOTE))}</p>']
        for group in groups:
            if group.context:
                html.append(f'<h4 dir="auto">{escape(group.context)}</h4>')
            html.append("<ul>")
            for item in group.items:
                mark = "\u00a0*" if item.abridged else ""
                title = f'<b dir="auto">{escape(item.name)}{mark}</b>'
                more = "".join(
                    f'<small dir="auto"><i>{escape(label)}</i> {escape(text)}</small>'
                    for label, text in ((t("Énoncé disponible :"), item.detail),
                                        (t("À vérifier :"), item.reason)) if text)
                html.append(f"<li><details><summary>{title}</summary>{more}</details></li>" if more
                            else f"<li>{title}</li>")
            html.append("</ul>")
        if any(item.abridged for group in groups for item in group.items):
            html.append(f'<p class="m3-legend">{escape(t(show.ABRIDGED_NOTE))}</p>')
        st.html(f'<div class="m3-unconfirmed">{"".join(html)}</div>')
        official_link(source_url)


def official_link(source_url: Optional[str]) -> None:
    if (source_url or "").startswith(("https://", "http://")):
        st.link_button(t("Lire la liste complète sur la page officielle"), source_url,
                       icon=":material/open_in_new:", width="stretch")


def page_title(title: str, subtitle: Optional[str] = None) -> None:
    below = f'<p class="m3-sub">{original(subtitle)}</p>' if subtitle else ""
    st.html(f'<div class="m3-page-title"><h1>{escape(title)}</h1>{below}</div>')


def donut(percent: int, computable: bool, tone: str, provisional: bool = False) -> str:
    label = f"{percent} %" if computable else "–"
    spoken = (t("Taux de complétude : {value}", value=label) if computable
              else t("Taux non calculable"))
    caption = t("provisoire") if provisional and computable else t("complétude")
    angle = percent * 3.6 if computable else 0
    return (f'<div class="m3-donut" role="img" aria-label="{escape(spoken)}" style="background:'
            f'conic-gradient({TONES[tone]} {angle:.1f}deg, #DDE6E3 0deg)"><span>{label}'
            f'<small>{escape(caption)}</small></span></div>')
