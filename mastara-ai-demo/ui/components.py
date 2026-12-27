"""Composants réutilisables des deux espaces. Tout texte variable est échappé ici."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Callable, Iterable, Optional

import altair as alt
import pandas as pd
import streamlit as st

from modules.m3_verification.components import icon, notice, tag

from .services import ServiceError

SEVERITY = {"critical": ("Critique", "missing", "alert"), "high": ("Élevée", "expired", "alert"),
            "medium": ("Moyenne", "inconsistent", "info"), "low": ("Faible", "", "info")}
SEVERITY_ORDER = list(SEVERITY)
ANOMALY_TYPES = {"circular_dependency": "Boucle administrative", "validity_conflict": "Conflit de validité",
                 "deadline_conflict": "Délai dépassé", "condition_conflict": "Conditions incompatibles"}
BAR, INK = "#0B7A63", "#102A43"


def header(title: str, text: str = "") -> None:
    body = f"<p>{escape(text)}</p>" if text else ""
    st.html(f'<div class="ui-head"><h1 dir="auto">{escape(title)}</h1>{body}</div>')


def heading(title: str, note: str = "") -> None:
    body = f'<p class="ui-h2-note">{escape(note)}</p>' if note else ""
    st.html(f'<h2 class="ui-h2">{escape(title)}</h2>{body}')


def stat(label: str, value: object, hint: str = "", icon_name: str = "file", tone: str = "",
         unit: str = "") -> str:
    small = f" <small>{escape(unit)}</small>" if unit else ""
    return (f'<div class="ui-stat {tone}"><div class="lab">{icon(icon_name, 18)}{escape(label)}</div>'
            f'<div class="val">{escape(str(value))}{small}</div><div class="hint">{escape(hint)}</div></div>')


def stats(*cards: str) -> None:
    st.html(f'<div class="ui-stats">{"".join(cards)}</div>')


def table(heads: list[str], rows: Iterable[list[str]], numeric: Iterable[int] = ()) -> None:
    """Tableau de lecture. Les cellules sont du HTML déjà échappé par l'appelant."""
    numeric = set(numeric)

    def cells(values: list[str], mark: str) -> str:
        return "".join(f'<{mark}{" class=num" if i in numeric else ""}>{v}</{mark}>'
                       for i, v in enumerate(values))
    st.html('<div class="ui-scroll"><table class="ui-table"><thead><tr>'
            + cells([escape(h) for h in heads], "th") + "</tr></thead><tbody>"
            + "".join(f"<tr>{cells(r, 'td')}</tr>" for r in rows) + "</tbody></table></div>")


def meters(rows: list[tuple[str, int, int]]) -> None:
    """Part renseignée de chaque champ : (libellé, nombre, total)."""
    html = []
    for label, count, total in rows:
        percent = round(100 * count / total) if total else 0
        html.append(f'<div class="ui-meter" title="{escape(label)} : {count} sur {total} ({percent} %)">'
                    f'<span>{escape(label)}</span><div class="track"><div class="fill" '
                    f'style="width:{percent}%"></div></div><b>{count} / {total}</b></div>')
    st.html(f'<div class="ui-meters">{"".join(html)}</div>')


def bars(rows: list[dict], title: str) -> None:
    """Barres horizontales à une série. `rows` : {"label", "detail", "value"} ; détail au survol."""
    if not rows:  # catalogue vide (dépôt public)
        return
    frame = pd.DataFrame(rows)
    base = alt.Chart(frame).encode(
        y=alt.Y("label:N", sort="-x", title=None,
                axis=alt.Axis(labelLimit=300, labelColor=INK, labelFontSize=13, ticks=False, domain=False)),
        x=alt.X("value:Q", title=None, axis=None,
                scale=alt.Scale(domain=[0, max(1, int(frame["value"].max())) * 1.12])),
        tooltip=[alt.Tooltip("detail:N", title="Administration"), alt.Tooltip("value:Q", title=title)])
    chart = (base.mark_bar(color=BAR, cornerRadiusEnd=4, size=18)
             + base.mark_text(align="left", dx=6, color=INK, fontSize=13, fontWeight=600)
             .encode(text="value:Q")).properties(
        height=52 * len(frame), background="transparent").configure_view(strokeWidth=0)
    st.altair_chart(chart, width="stretch")


def severity_tag(severity: str) -> str:
    label, css, name = SEVERITY.get(severity, (severity, "", "info"))
    return tag(label, css, name)


def status_tag(status: str) -> str:
    return tag("Validée", "valid", "check") if status == "validated" else tag("Brouillon", "", "clock")


def empty(title: str, text: str, icon_name: str = "file") -> None:
    st.html(f'<div class="ui-empty">{icon(icon_name, 34)}<h3>{escape(title)}</h3><p>{escape(text)}</p></div>')


def linked(value: str) -> str:
    """Texte échappé, cliquable si c'est une adresse web."""
    text = escape(value)
    if value.startswith(("https://", "http://")) and " " not in value:
        return f'<a href="{text}" target="_blank" rel="noopener noreferrer">{text}</a>'
    return text


def facts(rows: list[tuple[str, Optional[object]]]) -> None:
    """Liste de renseignements ; une valeur absente est dite absente."""
    missing = '<span style="color:var(--c-muted)">Non précisé</span>'
    st.html('<dl class="ui-kv">' + "".join(
        f'<dt>{escape(k)}</dt><dd dir="auto">{missing if v in (None, "") else linked(str(v))}</dd>'
        for k, v in rows) + "</dl>")


def source_text(source: Optional[dict]) -> str:
    """Source d'une donnée, au format du contrat, en HTML."""
    if not isinstance(source, dict) or not source.get("filename"):
        return "Source non précisée"
    pages = ", ".join(map(str, source.get("pages") or []))
    return linked(str(source["filename"])) + (f", page {escape(pages)}" if pages else "")


def quote(text: str) -> None:
    st.html(f'<div class="ui-quote" dir="auto">{escape(text)}</div>')


def short_administration(name: Optional[str], limit: int = 46) -> str:
    """Nom abrégé pour les graphiques ; le nom complet reste disponible au survol."""
    text = (name or "Administration non précisée").split("-Département")[0].split(" - ")[0].strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,") + "…"


def local_time(value: str) -> str:
    """Le backend enregistre en UTC ; l'écran affiche l'heure du poste."""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    return f"{moment.replace(tzinfo=moment.tzinfo or timezone.utc).astimezone():%d/%m/%Y %H:%M}"


def flash(message: str, tone: str = "") -> None:
    """Message affiché après le prochain rechargement."""
    st.session_state.ui_flash = (message, tone)


def show_flash() -> None:
    message = st.session_state.pop("ui_flash", None)
    if message:
        notice(message[0], message[1], "alert" if message[1] else "check")


def service_error(error: ServiceError) -> None:
    notice(str(error), "error", "alert")
    for detail in error.details:
        st.html(f"<p>{escape(detail)}</p>")


def guarded(action: Callable, *args, spinner: str = "Traitement en cours...", **kwargs):
    """Appelle un service avec état de chargement ; affiche l'erreur et renvoie None en cas d'échec."""
    try:
        with st.spinner(spinner):
            return action(*args, **kwargs)
    except ServiceError as error:
        service_error(error)
        return None
