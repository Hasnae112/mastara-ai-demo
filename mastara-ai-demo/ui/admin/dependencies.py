"""Module M2 : graphe, anomalies, boucles administratives et prérequis attestés."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from html import escape

import streamlit as st

from modules.m3_verification.catalog import Catalog
from modules.m3_verification.components import icon, notice, tag

from .. import graph, services
from ..components import (ANOMALY_TYPES, SEVERITY, SEVERITY_ORDER, empty, flash, header, linked,
                          quote, service_error, severity_tag, short_administration, source_text, stat, stats,
                          status_tag, table)
from ..services import Analysis, ServiceError


def render(catalog: Catalog) -> None:
    header("Dépendances et anomalies", "Analyse des fiches officielles d'Idarati.ma : prérequis, "
                                       "contradictions et parcours qui tournent en rond.")
    try:
        only = st.toggle("Fiches validées seulement", key="ui_m2_validated")
        with st.spinner("Analyse des dépendances..."):
            analysis = services.analyze(only)
    except ServiceError as error:
        service_error(error)
        return
    if analysis.partial:
        notice("Analyse partielle : une partie du catalogue n'a pas pu être lue. Les chiffres ci-dessous ne "
               "couvrent que le reste.", "warning", "alert")
    for message in analysis.messages:
        notice(message, "warning", "alert")
    if not analysis.nodes:
        notice("Aucune procédure validée pour le moment. Désactivez le filtre pour analyser les brouillons."
               if only else "Aucune procédure à analyser.")
        return
    names = {p.procedure_id: p.name for p in catalog.procedures}
    names.update({n["id"]: n["name"] for n in analysis.nodes})
    organisms = {n["id"]: n["organism"] for n in analysis.nodes}
    high = sum(a["severity"] in ("critical", "high") for a in analysis.anomalies)
    stats(stat("Procédures", len(analysis.nodes), "analysées", "file"),
          stat("Dépendances", len(analysis.edges), "prérequis entre procédures", "list"),
          stat("Anomalies", len(analysis.anomalies),
               f"dont {high} graves ou critiques" if high else analysis.coverage, "alert",
               "bad" if analysis.anomalies else ""),
          stat("Boucles", len(analysis.cycles) if analysis.can_find_loops else "–",
               "parcours sans issue" if analysis.can_find_loops else "non vérifiable : aucun prérequis", "clock",
               "bad" if analysis.cycles else ""),
          stat("Prérequis introuvables", len(analysis.unresolved), "absents du catalogue", "help",
               "warn" if analysis.unresolved else ""))
    tabs = ["Graphe", f"Anomalies ({len(analysis.anomalies)})",
            f"Boucles administratives ({len(analysis.cycles)})", "Prérequis introuvables",
            f"Prérequis attestés ({len(analysis.proofs)})"]
    shown = st.tabs(tabs)
    with shown[0]:
        _graph(analysis)
    with shown[1]:
        _anomalies(analysis, names, organisms)
    with shown[2]:
        _loops(analysis, names, organisms)
    with shown[3]:
        _unresolved(analysis, names)
    with shown[4]:
        _proofs(analysis, names)


# ------------------------------------------------------------------ graphe

def _graph(analysis: Analysis) -> None:
    links = [[r["related_procedure_id"], r["procedure_id"]] for r in analysis.links]
    by_node: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for anomaly in analysis.anomalies:
        text = f"{ANOMALY_TYPES.get(anomaly['type'], anomaly['type'])} ({SEVERITY[anomaly['severity']][0].lower()})"
        for node in dict.fromkeys(anomaly["procedure_ids"]):
            by_node[node].append((anomaly["severity"], text))
    nodes = analysis.nodes
    joined = {n for e in [*analysis.edges, *links] for n in e}
    if any(n["id"] in joined for n in nodes) and any(n["id"] not in joined for n in nodes):
        if st.toggle("Masquer les procédures sans lien", key="ui_m2_hide"):
            nodes = [n for n in nodes if n["id"] in joined]
    page, height = graph.build(nodes, analysis.edges, links, [a["procedure_ids"] for a in analysis.cycles],
                               by_node)
    st.iframe(page, height=height)
    legend = ["Une flèche va du prérequis vers la procédure qui en dépend."]
    if links:
        legend.append("En pointillé : rapprochement relevé dans le catalogue, sans valeur de prérequis.")
    if analysis.cycles:
        legend.append("En rouge : boucle.")
    legend.append("Cliquez sur une procédure pour isoler ses liens. Ctrl + molette pour zoomer.")
    st.caption(" ".join(legend))
    if not analysis.edges:
        notice("Aucune fiche ne déclare de prérequis. M2 ne peut donc trouver ni boucle ni contradiction entre "
               "procédures. Attestez un prérequis à partir de sa source pour enrichir l'analyse.")


# ------------------------------------------------------------------ anomalies

def _readable(text: str, names: dict[str, str]) -> str:
    """Remplace les identifiants par les noms, sans toucher au reste du message de M2."""
    codes = sorted(names, key=len, reverse=True)
    return re.sub(r"\b(" + "|".join(map(re.escape, codes)) + r")\b",
                  lambda m: f"« {names[m[1]]} »", text) if codes else text


def _proof(anomaly: dict, analysis: Analysis, names: dict[str, str]) -> None:
    st.markdown("**Preuves**")
    for item in anomaly["evidence"] or ["Aucune preuve enregistrée."]:
        quote(_readable(item, names))
    involved = set(anomaly["procedure_ids"])
    for link in analysis.proofs:
        if {link["dependent"], link["prerequisite"]} <= involved:
            st.html(f"<p><b>Prérequis attesté :</b> {linked(link['reference'])}</p>")
            quote(link["excerpt"])
    source = anomaly.get("source")
    st.html(f"<p><b>Source :</b> {source_text(source)}</p>")
    if source and source.get("excerpt"):
        st.caption(source["excerpt"])


def _controls(analysis: Analysis) -> None:
    st.markdown("**Ce que M2 a contrôlé**")
    table(["Contrôle", "État", "Sur quelles données"], [
        [f"<b>{escape(c['controle'])}</b>",
         tag("Effectué", "valid", "check") if c["effectue"] else tag("Impossible", "expired", "help"),
         escape(c["detail"])] for c in analysis.controls])


def _anomalies(analysis: Analysis, names: dict[str, str], organisms: dict[str, str]) -> None:
    _controls(analysis)
    if not analysis.anomalies:
        notice("Aucune anomalie dans les contrôles effectués. Ce résultat ne dit rien des contrôles impossibles.")
        return
    left, right = st.columns(2)
    severities = [s for s in SEVERITY_ORDER if any(a["severity"] == s for a in analysis.anomalies)]
    types = sorted({a["type"] for a in analysis.anomalies})
    wanted = left.multiselect("Gravité", severities, key="ui_m2_severity", placeholder="Toutes",
                              format_func=lambda s: SEVERITY[s][0])
    kinds = right.multiselect("Type", types, key="ui_m2_type", placeholder="Tous",
                              format_func=lambda k: ANOMALY_TYPES.get(k, k))
    shown = sorted((a for a in analysis.anomalies if (not wanted or a["severity"] in wanted)
                    and (not kinds or a["type"] in kinds)), key=lambda a: SEVERITY_ORDER.index(a["severity"]))
    if not shown:
        notice("Aucune anomalie ne correspond à ces filtres.")
    for anomaly in shown:
        title = " et ".join(names.get(i, i) for i in dict.fromkeys(anomaly["procedure_ids"]))
        with st.expander(f"{ANOMALY_TYPES.get(anomaly['type'], anomaly['type'])} : {title}",
                         expanded=len(shown) == 1):
            st.html(f'<div class="m3-tags">{severity_tag(anomaly["severity"])}</div>')
            st.write(_readable(anomaly["description"], names))
            table(["Procédure", "Administration", "Identifiant"], [
                [f'<b dir="auto">{escape(names.get(i, i))}</b>',
                 escape(organisms.get(i, services.NO_ORGANISM)), f"<code>{escape(i)}</code>"]
                for i in dict.fromkeys(anomaly["procedure_ids"])])
            _proof(anomaly, analysis, names)


# ------------------------------------------------------------------ boucles

def _loops(analysis: Analysis, names: dict[str, str], organisms: dict[str, str]) -> None:
    if not analysis.can_find_loops:
        empty("Recherche de boucles impossible", "Aucune fiche officielle ne déclare de prérequis. Attestez-en un "
                                                 "à partir de sa source pour lancer la recherche.", "help")
    elif not analysis.cycles:
        empty("Aucune boucle détectée", "Une boucle apparaît quand une procédure finit par s'exiger "
                                        "elle-même, par une ou plusieurs étapes.", "check")
    else:
        present = sorted({organisms[i] for c in analysis.cycles for i in c["procedure_ids"]})
        chosen = st.selectbox("Administration", ["", *present], key="ui_m2_loop_admin",
                              format_func=lambda v: v or "Toutes les administrations")
        for number, cycle in enumerate(analysis.cycles, 1):
            members = cycle["procedure_ids"]
            involved = list(dict.fromkeys(organisms[i] for i in members))
            if chosen and chosen not in involved:
                continue
            with st.container(border=True, key=f"ui_card_loop_{cycle['id']}"):
                st.subheader(f"Boucle {number} : {len(members)} procédures, {len(involved)} administration(s)",
                             anchor=False)
                st.html(f'<div class="m3-tags">{severity_tag(cycle["severity"])}</div>')
                steps = [f'<div class="step"><b dir="auto">{escape(names.get(i, i))}</b>'
                         f"<small>{escape(organisms[i])}</small></div>" for i in [*members, members[0]]]
                st.html('<div class="ui-loop">' + '<span class="arrow" aria-label="puis">→</span>'.join(steps)
                        + "</div>")
                st.write("Chaque étape exige la précédente : le citoyen ne peut en terminer aucune.")
                with st.expander("Preuves et source"):
                    _proof(cycle, analysis, names)
    _by_administration(analysis, organisms)


def _by_administration(analysis: Analysis, organisms: dict[str, str]) -> None:
    st.markdown("**Par administration**")
    count = Counter(organisms.values())
    loops, problems, flows = Counter(), Counter(), Counter()
    for anomaly in analysis.anomalies:
        for name in {organisms[i] for i in anomaly["procedure_ids"] if i in organisms}:
            problems[name] += 1
            loops[name] += anomaly["type"] == "circular_dependency"
    for a, b in analysis.edges:
        flows[organisms[a], organisms[b]] += 1
    table(["Administration", "Procédures", "Anomalies", "Boucles"], [
        [escape(name), str(total), str(problems[name]),
         f"{icon('alert', 15)} {loops[name]}" if loops[name] else "0"]
        for name, total in sorted(count.items(), key=lambda x: (-loops[x[0]], -x[1]))], numeric=[1, 2, 3])
    between = {k: v for k, v in flows.items() if k[0] != k[1]}
    if between:
        st.markdown("**Passages d'une administration à l'autre**")
        table(["De", "Vers", "Dépendances", "Aller-retour"], [
            [escape(short_administration(a, 70)), escape(short_administration(b, 70)), str(n),
             tag("Oui", "expired", "alert") if (b, a) in between else "Non"]
            for (a, b), n in sorted(between.items(), key=lambda x: -x[1])], numeric=[2])


def _unresolved(analysis: Analysis, names: dict[str, str]) -> None:
    if not analysis.can_find_loops and not analysis.excluded:
        empty("Aucun prérequis déclaré", "Les fiches officielles n'en citent pas : il n'y a rien à rechercher.", "help")
        return
    if not analysis.unresolved and not analysis.excluded:
        empty("Tous les prérequis sont connus", "Chaque prérequis déclaré correspond à une procédure du jeu "
                                                "analysé.", "check")
        return
    table(["Procédure", "Prérequis cité", "Situation"],
          [[escape(names.get(a, a)), f"<code>{escape(b)}</code>", tag("Absent du catalogue", "missing", "cross")]
           for a, b in analysis.unresolved]
          + [[escape(names.get(a, a)), escape(names.get(b, b)), "Écarté par le filtre " + status_tag("draft")]
             for a, b in analysis.excluded])


# ------------------------------------------------------------------ prérequis attestés

def _proofs(analysis: Analysis, names: dict[str, str]) -> None:
    st.caption("Pour les fiches du catalogue principal, un prérequis n'est compté que si une source l'exige "
               "explicitement. Une pièce alternative ou un rapprochement ne suffit pas. Chaque ajout et chaque "
               "retrait sont conservés.")
    for number, link in enumerate(analysis.proofs):
        with st.container(border=True, key=f"ui_card_link_{number}"):
            text, action = st.columns([4, 1], vertical_alignment="center")
            with text:
                st.html(f'<p dir="auto"><b>{escape(names.get(link["dependent"], link["dependent"]))}</b> exige '
                        f'<b>{escape(names.get(link["prerequisite"], link["prerequisite"]))}</b></p>'
                        f"<p>{linked(link['reference'])}</p>")
                quote(link["excerpt"])
            if action.button("Retirer", key=f"ui_link_remove_{number}", width="stretch"):
                try:
                    services.record_link(link["dependent"], link["prerequisite"], withdraw=True)
                except ServiceError as error:
                    service_error(error)
                else:
                    flash("Prérequis retiré. Son retrait est conservé dans le journal.")
                    st.rerun()
    with st.container(border=True, key="ui_card_new_link"):
        st.subheader("Attester un prérequis", anchor=False)
        codes = [n["id"] for n in analysis.nodes]
        version = st.session_state.setdefault("ui_link_version", 0)
        with st.form(f"ui_link_{version}", border=False):
            left, right = st.columns(2)
            dependent = left.selectbox("Cette procédure", codes, None, key=f"ui_link_a_{version}",
                                       format_func=lambda i: names.get(i, i), placeholder="Choisir")
            prerequisite = right.selectbox("exige d'abord", codes, None, key=f"ui_link_b_{version}",
                                           format_func=lambda i: names.get(i, i), placeholder="Choisir")
            reference = st.text_input("Source (adresse officielle, ou document et page)",
                                      key=f"ui_link_ref_{version}")
            excerpt = st.text_area("Extrait qui établit l'obligation", key=f"ui_link_text_{version}")
            if not st.form_submit_button("Attester", type="primary"):
                return
        if not dependent or not prerequisite or not reference.strip() or not excerpt.strip():
            notice("Choisissez les deux procédures, puis indiquez la source et l'extrait.", "error", "alert")
        elif dependent == prerequisite:
            notice("Choisissez deux procédures différentes.", "error", "alert")
        else:
            try:
                services.record_link(dependent, prerequisite, reference, excerpt)
            except ServiceError as error:
                service_error(error)
            else:
                st.session_state.ui_link_version += 1
                flash("Prérequis attesté. L'analyse est à jour.")
                st.rerun()

