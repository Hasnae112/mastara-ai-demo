"""Catalogue central : consulter, corriger, valider, rejeter et suivre les fiches officielles."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from html import escape
from uuid import uuid4

import pandas as pd
import streamlit as st

from modules.m3_verification import presentation as show
from modules.m3_verification.adapters import adapt_procedure
from modules.m3_verification.catalog import Catalog
from modules.m3_verification.components import notice, tag
from modules.m3_verification.models import M3Procedure
from modules.m3_verification.textutils import squash

from .. import nav, services
from ..components import (ANOMALY_TYPES, facts, flash, guarded, header, linked, local_time, severity_tag,
                          short_administration, stat, stats, table)
from . import editor

STATES = {"ready": ("Prête à valider", "idarati", "file-check"), "waiting": ("En attente de confirmation", "expired", "help"),
          "validated": ("Validée et publiée", "valid", "check"), "rejected": ("Rejetée", "missing", "cross")}
FIELD_LABELS = {"administration": "Administration", "description": "Description", "name_ar": "Intitulé arabe",
                "beneficiaries": "Bénéficiaires", "fees": "Frais", "delay": "Délai", "deposit": "Lieu de dépôt",
                "category": "Catégorie", "name": "nom", "mandatory": "obligatoire", "validity_days": "validité",
                "help": "précision"}
ACTIONS = {"validated": "Validée et publiée", "rejected": "Rejetée", "draft": "Remise en brouillon",
           "corrected": "Corrigée", "restored": "Corrections annulées", "link_attest": "Prérequis attesté",
           "link_withdraw": "Prérequis retiré"}
SECTIONS = ["Fiche", "Pièces et conditions", "Sources", "Corriger", "Dépendances", "Statut", "Historique"]


def state_of(procedure: M3Procedure) -> str:
    if procedure.status in ("validated", "rejected"):
        return procedure.status
    return "waiting" if services.blockers_of(procedure) else "ready"


def state_tag(procedure: M3Procedure) -> str:
    return tag(*STATES[state_of(procedure)])


def render(catalog: Catalog) -> None:
    header("Catalogue central", "Les 20 fiches officielles d'Idarati.ma, partagées par M1, M2 et M3. Une fiche validée "
                                "est aussitôt publiée dans l'espace citoyen.")
    official, internal = st.tabs(["Fiches officielles", "Ajouts internes"])
    with official:
        _official(catalog)
    with internal:
        _internal(catalog)


# ------------------------------------------------------------------ fiches officielles

def _official(catalog: Catalog) -> None:
    for message in catalog.messages:
        notice(message, "warning", "alert")
    sheets = services.real_procedures(catalog)
    states = {p.procedure_id: state_of(p) for p in sheets}
    count = Counter(states.values())
    stats(stat("Validées", count["validated"], "publiées dans l'espace citoyen", "check"),
          stat("Prêtes à valider", count["ready"], "aucun point bloquant", "file-check"),
          stat("En attente", count["waiting"], "à confirmer par l'administration", "help",
               "warn" if count["waiting"] else ""),
          stat("Rejetées", count["rejected"], "retirées de l'espace citoyen", "cross",
               "bad" if count["rejected"] else ""))
    if count["ready"]:
        _validate_all(count["ready"])
    with st.expander("Répartition par administration"):
        by_admin: dict[str, Counter] = defaultdict(Counter)
        for p in sheets:
            by_admin[p.administration][states[p.procedure_id]] += 1
        table(["Administration", "Fiches", "Validées", "Prêtes", "En attente", "Rejetées"], [
            [escape(name), str(sum(c.values())), *(str(c[s]) for s in ("validated", "ready", "waiting", "rejected"))]
            for name, c in sorted(by_admin.items(), key=lambda x: -sum(x[1].values()))], numeric=range(1, 6))

    search, admin, status = st.columns([2, 1.8, 1.3])
    query = search.text_input("Rechercher", key="ui_adm_query", icon=":material/search:",
                              placeholder="Nom, pièce ou identifiant")
    chosen = admin.selectbox("Administration", ["", *sorted({p.administration for p in sheets})],
                             format_func=lambda v: short_administration(v, 70) if v else "Toutes", key="ui_adm_admin")
    wanted = status.selectbox("Statut", ["", *STATES], key="ui_adm_status",
                              format_func=lambda v: STATES[v][0] if v else "Tous")
    words = squash(query).split()
    found = [p for p in sheets if (not chosen or p.administration == chosen)
             and (not wanted or states[p.procedure_id] == wanted)
             and all(w in squash(" ".join([p.name, p.name_ar or "", p.procedure_id,
                                           *(d.name for d in p.documents)])) for w in words)]
    if not found:
        notice("Aucune fiche ne correspond à ces filtres.")
        return
    st.caption(f"{len(found)} fiche(s). Sélectionnez une ligne pour la gérer.")
    frame = pd.DataFrame([{
        "Procédure": p.name, "Administration": short_administration(p.administration, 60),
        "Statut": STATES[states[p.procedure_id]][0], "Pièces": len(p.documents),
        "À confirmer": len(p.unconfirmed), "Délai": p.delay or "", "Source": p.source_url} for p in found])
    picked = st.dataframe(
        frame, key=f"ui_adm_table_{query}_{chosen}_{wanted}", hide_index=True, width="stretch", on_select="rerun",
        selection_mode="single-row", height=min(430, 38 + 35 * len(found)),
        column_config={"Procédure": st.column_config.TextColumn(width="large"),
                       "Administration": st.column_config.TextColumn(width="medium"),
                       "Source": st.column_config.LinkColumn(display_text="Idarati.ma")})
    rows = [i for i in picked.selection.rows if i < len(found)]
    if rows:
        _detail(found[rows[0]], {p.procedure_id: p.name for p in sheets})


def _validate_all(number: int) -> None:
    with st.container(border=True, key="ui_card_ready"):
        text, action = st.columns([3, 1.2], vertical_alignment="bottom")
        note = text.text_input(
            f"{number} fiche(s) prêtes : justification commune", key="ui_ready_note", max_chars=500,
            placeholder="Ex. Pièces contrôlées sur Idarati.ma le 20/12/2026")
        if action.button("Valider et publier", key="ui_ready_go", type="primary", width="stretch",
                         icon=":material/published_with_changes:"):
            if not note.strip():
                notice("Indiquez la justification : elle est conservée avec chaque décision.", "error", "alert")
            elif (done := guarded(services.validate_ready, note, spinner="Validation...")) is not None:
                flash(f"{len(done)} fiche(s) validées et publiées dans l'espace citoyen.")
                st.rerun()


def _detail(procedure: M3Procedure, names: dict[str, str]) -> None:
    code = procedure.procedure_id
    with st.container(border=True, key="ui_card_detail"):
        st.html(f'<h2 class="ui-h2" style="margin:0" dir="auto">{escape(procedure.name)}</h2>'
                f'<div class="m3-tags" style="margin-top:.5rem">{state_tag(procedure)}'
                f'{tag("Idarati.ma", "idarati")}</div>')
        section = st.segmented_control("Rubrique", SECTIONS, default=SECTIONS[0], key=f"ui_section_{code}",
                                       label_visibility="collapsed") or SECTIONS[0]
        if section == "Fiche":
            facts([("Identifiant", code), ("Administration", procedure.administration),
                   ("Description", show.display_description(procedure)), ("Intitulé arabe", procedure.name_ar),
                   ("Bénéficiaires", procedure.beneficiaries), ("Frais", procedure.fees),
                   ("Délai", procedure.delay), ("Lieu de dépôt", procedure.deposit),
                   ("Adresse officielle", procedure.source_url)])
        elif section == "Pièces et conditions":
            _pieces(procedure)
        elif section == "Sources":
            _sources(procedure)
        elif section == "Corriger":
            _correct(procedure)
        elif section == "Dépendances":
            _dependencies(code, names)
        elif section == "Statut":
            _status(procedure)
        else:
            history(names, code)


def _pieces(procedure: M3Procedure) -> None:
    table(["Pièce", "Nature", "Quand elle est demandée", "Validité"], [
        [f'<span dir="auto">{escape(d.name)}</span><small>{escape(d.help or "")}</small>',
         "Obligatoire" if d.mandatory else "Facultative", escape(show.condition_text(procedure, d)),
         f"{d.validity_days} jours" if d.validity_days else "Non précisée"] for d in procedure.documents])
    if procedure.questions:
        st.markdown("**Questions posées au citoyen**")
        table(["Question", "Réponses possibles"], [
            [escape(q.label), escape(", ".join(show.option_label(q, o) for o in q.options))]
            for q in procedure.questions])
    if procedure.unconfirmed:
        st.markdown(f"**À confirmer auprès de l'administration ({len(procedure.unconfirmed)})**")
        table(["Pièce citée", "Ce que la source ne dit pas"], [
            [escape(i.name), escape(i.reason or "")] for g in procedure.unconfirmed_groups for i in g.items])


def _sources(procedure: M3Procedure) -> None:
    code = procedure.procedure_id
    proof, record = guarded(services.official_record, code), guarded(services.record, code) or {}
    for message in record.get("messages", []):
        notice(message, "warning", "alert")
    if proof:
        notice(f"Page comparée à Idarati.ma le {local_time(proof['checked'])} : contenu identique à la collecte "
               "d'origine.", "", "check")
        states = {"structured": ("Utilisée", "valid", "check"), "confirm": ("À confirmer", "expired", "help"),
                  "heading": ("Intertitre", "", "list")}
        table(["Ligne", "Pièce relevée", "État", "Remarque", "Empreinte"], [
            [str(d["line"]), f'<span dir="auto">{escape(d["text"] or "")}</span>', tag(*states[d["status"]]),
             escape(d.get("reason") or ""), f"<code>{escape((d.get('sha256') or '')[:12])}</code>"]
            for d in proof["documents"]])
    facts([("Adresse officielle", procedure.source_url), ("Textes de loi", record.get("laws")),
           ("Données ouvertes", record.get("open_data")), ("Empreinte de la page", record.get("fingerprint"))])
    st.download_button("Exporter la fiche (JSON)", key="ui_adm_json", icon=":material/data_object:",
                       data=json.dumps(procedure.model_dump(mode="json"), ensure_ascii=False, indent=2),
                       file_name=f"{code}.json", mime="application/json", on_click="ignore")


def _correct(procedure: M3Procedure) -> None:
    code = procedure.procedure_id
    latest = guarded(services.correction, code)
    if latest is None:
        return
    item = editor.pinned(f"correction_{code}", latest)
    original, current, key = item["original"], item["current"], f"ui_fix_{code}_{item['revision']}"
    st.caption("L'original relevé sur Idarati.ma est conservé. Une correction remet la fiche en brouillon : il faut la "
               "valider de nouveau pour la publier.")
    frame = pd.DataFrame([{"id": d.document_id, "name": d.name, "mandatory": d.mandatory, "validity_days": d.validity_days,
                           "help": d.help or "", "when": show.condition_text(current, d)}
                          for d in current.documents]).astype({"validity_days": "Int64"})
    with st.form(key, border=False):
        left, right = st.columns(2)
        fields = {}
        for number, name in enumerate(FIELDS_ORDER):
            place = left if number % 2 == 0 else right
            before, now = _shown(original, name), _shown(current, name)
            typed = place.text_input(FIELD_LABELS[name], now, key=f"{key}_{name}",
                                     help=f"À l'origine : {before or 'vide'}" if before != now else None)
            fields[name] = getattr(current, name) if typed == now else typed
        st.markdown("**Pièces justificatives**")
        rows = st.data_editor(
            frame, key=f"{key}_documents", hide_index=True, num_rows="fixed", width="stretch",
            column_order=["name", "mandatory", "validity_days", "help", "when"], disabled=["when"],
            column_config={
                "name": st.column_config.TextColumn("Pièce", required=True, width="large"),
                "mandatory": st.column_config.CheckboxColumn("Obligatoire"),
                "validity_days": st.column_config.NumberColumn("Validité (jours)", min_value=1, step=1),
                "help": st.column_config.TextColumn("Précision"),
                "when": st.column_config.TextColumn("Condition")})
        reference = st.text_input("Référence vérifiée (adresse, circulaire, courrier)", key=f"{key}_reference")
        note = st.text_input("Justification", key=f"{key}_note")
        save = st.form_submit_button("Enregistrer la correction", type="primary")
        restore = st.form_submit_button("Revenir à l'original") if item["changes"] else False
    if not save and not restore:
        return
    if not reference.strip() or not note.strip():
        notice("Indiquez la référence et la justification : elles sont conservées dans l'historique.", "error", "alert")
        return
    changes = {} if restore else {"fields": fields, "documents": {
        r["id"]: {"name": "" if pd.isna(r["name"]) else str(r["name"]), "mandatory": bool(r["mandatory"]),
                  "validity_days": None if pd.isna(r["validity_days"]) else int(r["validity_days"]),
                  "help": None if pd.isna(r["help"]) or not str(r["help"]).strip() else str(r["help"])}
        for r in rows.to_dict("records")}}
    if guarded(services.correct, code, changes, note, reference, item["revision"], spinner="Enregistrement..."):
        st.session_state.pop("ui_pins", None)
        flash("Original rétabli. La fiche est en brouillon." if restore else
              "Correction enregistrée. La fiche est en brouillon : validez-la pour la publier.")
        st.rerun()


def _shown(item: M3Procedure, name: str) -> str:
    """Valeur affichée, sans la mention interne que la collecte ajoute aux descriptions."""
    return show.display_description(item) if name == "description" else getattr(item, name) or ""


FIELDS_ORDER = ["administration", "delay", "fees", "deposit", "beneficiaries", "category", "name_ar", "description"]


def _dependencies(code: str, names: dict[str, str]) -> None:
    analysis = guarded(services.analyze, spinner="Analyse M2...")
    if analysis is None:
        return
    rows = [["Exige d'abord", escape(names.get(a, a)), tag("Prérequis attesté", "valid", "check")]
            for a, b in analysis.edges if b == code]
    rows += [["Nécessaire pour", escape(names.get(b, b)), tag("Prérequis attesté", "valid", "check")]
             for a, b in analysis.edges if a == code]
    rows += [["Rapprochée de", escape(names.get(other, other)), tag("Indicatif")]
             for r in analysis.links for mine, other in (
                 (r["procedure_id"], r["related_procedure_id"]), (r["related_procedure_id"], r["procedure_id"]))
             if mine == code]
    if rows:
        table(["Lien", "Fiche", "Nature"], rows)
    else:
        notice("Aucun lien relevé avec une autre fiche.")
    mine = [a for a in analysis.anomalies if code in a["procedure_ids"]]
    if mine:
        st.markdown("**Anomalies détectées par M2**")
        table(["Type", "Gravité", "Fiches concernées"], [
            [ANOMALY_TYPES.get(a["type"], a["type"]), severity_tag(a["severity"]),
             "<br>".join(escape(names.get(i, i)) for i in a["procedure_ids"])] for a in mine])
    else:
        st.caption("M2 n'a détecté aucune anomalie sur cette fiche.")
    st.button("Ouvrir l'analyse M2", key=f"ui_open_m2_{code}", on_click=nav.go, args=("m2",),
              icon=":material/account_tree:")


def _status(procedure: M3Procedure) -> None:
    code, current = procedure.procedure_id, state_of(procedure)
    blocking = services.blockers_of(procedure)
    if current == "validated":
        notice("Fiche validée : elle est publiée dans l'espace citoyen et utilisée par M3.", "", "check")
    elif current == "rejected":
        notice("Fiche rejetée : elle n'apparaît plus dans l'espace citoyen. Elle reste conservée ici.", "warning", "alert")
    elif blocking:
        notice("Fiche en attente : elle ne peut pas être validée tant que l'administration n'a pas précisé ces points.",
               "warning", "alert")
        st.html("<ul>" + "".join(f"<li>{escape(b)}</li>" for b in blocking) + "</ul>")
        table(["Pièce citée", "Ce que la source ne dit pas"], [
            [escape(i.name), escape(i.reason or "")] for g in procedure.unconfirmed_groups for i in g.items])
    else:
        notice("Aucun point bloquant : cette fiche peut être validée.", "", "check")
    version = st.session_state.setdefault("ui_decision_version", 0)
    note = st.text_area("Justification", key=f"ui_status_note_{code}_{version}", max_chars=1000,
                        placeholder="Ce qui a été vérifié, et où")
    choices = [("validated", "Valider et publier", "primary"), ("rejected", "Rejeter", "secondary"),
               ("draft", "Remettre en brouillon", "secondary")]
    shown = [c for c in choices if c[0] != procedure.status and not (c[0] == "validated" and blocking)]
    for column, (target, label, kind) in zip(st.columns(3), shown):
        if column.button(label, key=f"ui_status_{target}_{code}", type=kind, width="stretch"):
            if not note.strip():
                notice("Indiquez la justification : elle est conservée avec la décision.", "error", "alert")
            elif guarded(services.review, code, target, note, spinner="Enregistrement..."):
                st.session_state.ui_decision_version += 1
                flash({"validated": "Fiche validée. Elle est maintenant publiée dans l'espace citoyen.",
                       "rejected": "Fiche rejetée. Elle est retirée de l'espace citoyen et conservée ici.",
                       "draft": "Fiche remise en brouillon. Elle n'est plus publiée."}[target])
                st.rerun()


def history(names: dict[str, str], code: str | None = None, limit: int = 100) -> None:
    """Journal : qui a fait quoi, quand, et avec quelle preuve."""
    events = guarded(services.journal, code)
    if events is None:
        return
    if not events:
        notice("Aucune action enregistrée pour le moment.")
        return
    rows = []
    for e in events[:limit]:
        more = [f"{escape(_label(k))} : {escape(_value(a))} → {escape(_value(b))}"
                for k, a, b in e["detail"].get("changes", [])]
        if e["detail"].get("prerequisite"):
            more.append("Prérequis : " + escape(names.get(e["detail"]["prerequisite"], e["detail"]["prerequisite"])))
        if e["reference"]:
            more.append("Référence : " + linked(e["reference"]))
        what = f"<b>{escape(ACTIONS.get(e['action'], e['action']))}</b>" + (
            "" if code else f'<small dir="auto">{escape(names.get(e["procedure"], e["procedure"]))}</small>')
        rows.append([escape(local_time(e["updated"])), what,
                     escape(e["note"]) + "".join(f"<small>{m}</small>" for m in more), escape(e["author"] or "")])
    table(["Date", "Action", "Justification et détail", "Auteur"], rows)


def _label(name: str) -> str:
    if name in FIELD_LABELS:
        return FIELD_LABELS[name]
    title, _, field = name.rpartition(" : ")
    return f"{title}, {FIELD_LABELS.get(field, field)}"


def _value(value: object) -> str:
    if value is None or value == "":
        return "vide"
    if isinstance(value, bool):
        return "oui" if value else "non"
    return str(value)


# ------------------------------------------------------------------ ajouts internes

def _internal(catalog: Catalog) -> None:
    st.caption("Procédures préparées à partir de documents officiels, hors d'Idarati.ma. Elles restent internes : ni les "
               "citoyens ni M2 ne les utilisent.")
    items = guarded(services.published) or []
    if items:
        names = {p["procedure"]["id"]: p["procedure"]["name"] for p in items}
        chosen = st.selectbox("Ajout à modifier", [None, *names], key="ui_internal",
                              format_func=lambda i: names.get(i, "Choisir"))
        if chosen:
            with st.container(border=True, key="ui_card_internal"):
                _edit(catalog, adapt_procedure(next(p["procedure"] for p in items if p["procedure"]["id"] == chosen), "m1"))
    st.markdown("**Nouvelle procédure**")
    _add(catalog)


def _edit(catalog: Catalog, procedure: M3Procedure) -> None:
    code = procedure.procedure_id
    item = next((p for p in guarded(services.published) or [] if p["procedure"]["id"] == code), None)
    if item is None:
        notice("Cette procédure n'est plus dans le catalogue de M1.", "warning", "alert")
        return
    item = editor.pinned(code, item)
    edits = editor.form(item["procedure"], f"ui_edit_{code}_{item['revision']}", "Enregistrer les modifications",
                        editor.possible_prerequisites(catalog, code))
    if edits and guarded(services.update, item, edits, spinner="Enregistrement..."):
        st.session_state.pop("ui_pins", None)
        flash("Modifications enregistrées.")
        st.rerun()
    left, right = st.columns(2)
    if left.button("Repasser en brouillon", key=f"ui_unpublish_{code}", width="stretch",
                   help="La procédure revient dans M1, onglet Brouillons."):
        if guarded(services.unpublish, item):
            flash("Procédure repassée en brouillon. Elle est dans M1, onglet Brouillons.")
            st.rerun()
    with right.popover("Supprimer", width="stretch"):
        st.write("La suppression est définitive.")
        if st.button("Confirmer la suppression", key=f"ui_delete_{code}", type="primary"):
            if guarded(services.remove, item):
                flash("Procédure supprimée.")
                st.rerun()


def _add(catalog: Catalog) -> None:
    version = st.session_state.setdefault("ui_add_version", 0)
    choice = st.radio("Après l'enregistrement", ["publish", "draft"], horizontal=True, key="ui_add_mode",
                      format_func={"publish": "Enregistrer comme validée", "draft": "Garder en brouillon"}.get)
    edits = editor.form({}, f"ui_add_{version}", "Enregistrer la procédure",
                        editor.possible_prerequisites(catalog), new=True)
    if not edits:
        return
    procedure = {
        "id": f"ADM_{uuid4().hex[:12]}", "name": edits["name"], "required_documents": [],
        "conditions": [], "prerequisites": [], "status": "draft", "source": edits.pop("source")}
    if choice == "publish":
        done = guarded(services.publish, procedure, edits, spinner="Contrôle et enregistrement...")
        message = "Procédure enregistrée dans les ajouts internes."
    else:
        done = guarded(lambda: services.add_drafts([services.edited(procedure, edits)]),
                       spinner="Enregistrement...")
        message = "Brouillon enregistré. Il est dans M1, onglet Brouillons."
    if done:
        st.session_state.ui_add_version += 1
        flash(message)
        st.rerun()
