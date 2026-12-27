"""Module M1 : extraction d'un PDF, import JSON, correction et validation des brouillons."""
from __future__ import annotations

import json

import streamlit as st

from modules.m3_verification.catalog import Catalog
from modules.m3_verification.components import notice

from .. import services
from ..components import empty, flash, guarded, header, service_error, stat, stats
from ..services import ServiceError
from . import editor

METHODS = {"native": "Texte du PDF", "text": "Texte du PDF", "ocr": "Reconnaissance optique",
           "mixed": "Texte et reconnaissance optique"}


def render(catalog: Catalog) -> None:
    header("Extraction de procédures", "Les fiches d'Idarati.ma au format commun, et la préparation de "
                                       "nouvelles procédures à partir de PDF officiels.")
    try:
        drafts = services.drafts()
    except ServiceError as error:
        service_error(error)
        return
    official, extract, load, review = st.tabs(
        ["Fiches Idarati", "Extraire un PDF", "Importer un JSON", f"Brouillons ({len(drafts)})"])
    with official:
        _official(catalog)
    with load:
        _import()
    with review:
        _review(catalog, drafts)
    with extract:  # en dernier : la vérification d'Ollama peut prendre quelques secondes
        _extract()


def _official(catalog: Catalog) -> None:
    """Les vraies fiches au format de M1, contrôlées par le même validateur, sans modification possible."""
    items = {p.procedure_id: p.name for p in services.real_procedures(catalog)}
    if not items:
        empty("Catalogue Idarati indisponible", "Aucune fiche officielle n'a pu être chargée.", "help")
        return
    chosen = st.selectbox("Fiche officielle", list(items), key="ui_m1_official", format_func=items.get)
    procedure = guarded(services.official_m1, chosen)
    report = guarded(services.validate, [procedure]) if procedure else None
    if report is None:
        return
    result = report["results"][0]
    if result["valid"]:
        notice("Fiche conforme au format commun de M1, M2 et M3.", "", "check")
    editor.show_report(result)
    with st.container(border=True, key="ui_card_official"):
        st.subheader("Données structurées et sources", anchor=False)
        editor.evidence(procedure)
        st.download_button("Exporter (JSON)", key="ui_m1_official_json", on_click="ignore", icon=":material/data_object:",
                           data=json.dumps(procedure, ensure_ascii=False, indent=2), mime="application/json",
                           file_name=f"{chosen}.json")


def _extract() -> None:
    refresh = st.session_state.pop("ui_m1_refresh_wanted", False)
    status = guarded(services.m1_status, refresh, spinner="Vérification des services...")
    if status is None:
        return
    ready = status["llm"]["ok"]
    if not ready:
        notice(status["llm"]["message"], "warning", "alert")
        st.caption("En attendant, importez un JSON déjà extrait ou ajoutez la procédure à la main.")
    if not status["ocr"]["ok"]:
        notice(status["ocr"]["message"], "warning", "alert")
    if st.button("Vérifier de nouveau", key="ui_m1_refresh", type="tertiary", icon=":material/refresh:"):
        st.session_state.ui_m1_refresh_wanted = True
        st.rerun()
    files = st.file_uploader("Fiches administratives (PDF)", type=["pdf"], accept_multiple_files=True,
                             key="ui_m1_files")
    if st.button("Extraire les procédures", key="ui_m1_extract", type="primary", disabled=not (files and ready),
                 icon=":material/document_scanner:"):
        done = {}
        for file in files:
            result = guarded(services.extract_pdf, file.name, file.getvalue(),
                             spinner=f"Extraction de {file.name}. Cela peut prendre plusieurs minutes.")
            if result:
                done[file.name] = result
        st.session_state.ui_m1_last = done
        if len(done) == len(files):  # sinon l'erreur doit rester visible
            st.rerun()
    for name, result in st.session_state.get("ui_m1_last", {}).items():
        with st.container(border=True, key=f"ui_card_extract_{name}"):
            st.subheader(name, anchor=False)
            found = result["extraction"].get("procedures", [])
            stats(stat("Procédures trouvées", len(found), "dans l'onglet Brouillons", "file"),
                  stat("Pages lues", result["pages_processed"], f"dont {result['pages_ocr']} par OCR", "list"),
                  stat("Caractères", f"{result['character_count']:,}".replace(",", " "),
                       METHODS.get(result["extraction_method"], result["extraction_method"]), "search"))
            if not found:
                notice("Aucune procédure vérifiable : chaque information doit se retrouver dans le PDF.",
                       "warning", "alert")


def _import() -> None:
    st.caption("Pour des procédures déjà extraites, au format du contrat commun.")
    version = st.session_state.setdefault("ui_import", 0)
    file = st.file_uploader("Fichier JSON", type=["json"], key=f"ui_m1_json_{version}")
    if file is None:
        return
    try:
        items = services.parse_procedures(file.getvalue())
        broken = {i: services.structure_problems(item) for i, item in enumerate(items, 1)}
        if any(broken.values()):
            raise ServiceError("Ce fichier ne respecte pas le format attendu. Rien n'a été importé.", [
                f"Procédure {i} : {' '.join(problems)}" for i, problems in broken.items() if problems])
        report = services.validate(items)
    except ServiceError as error:
        service_error(error)
        return
    st.write(f"{report['total']} procédure(s) : {report['valid']} valide(s), {report['invalid']} à corriger.")
    if st.button("Ajouter aux brouillons", key="ui_m1_import", type="primary"):
        rows = []
        for item in items:
            source = item.get("source") if isinstance(item.get("source"), dict) else {}
            rows.append({**item, "status": "draft", "source": {
                "pages": [], "excerpt": None, **source, "filename": source.get("filename") or file.name}})
        if guarded(services.add_drafts, rows) is not None:
            st.session_state.ui_import = version + 1
            flash(f"{len(items)} procédure(s) ajoutée(s) aux brouillons.")
            st.rerun()


def _review(catalog: Catalog, drafts: list) -> None:
    if not drafts:
        empty("Aucun brouillon", "Les procédures extraites ou importées apparaissent ici avant leur "
                                 "publication.", "file-check")
        return
    report = guarded(services.validate, [d["procedure"] for d in drafts])
    if report is None:
        return
    places = {d["draft_id"]: i for i, d in enumerate(drafts)}
    if st.session_state.get("ui_m1_choice") not in places:
        st.session_state.pop("ui_m1_choice", None)  # brouillon publié entre-temps
    chosen = places[st.selectbox(
        "Brouillon à relire", list(places), key="ui_m1_choice",
        format_func=lambda i: f"{drafts[places[i]]['procedure'].get('name') or 'Sans nom'} "
                              f"({'prêt' if report['results'][places[i]]['valid'] else 'à corriger'})")]
    problems = services.structure_problems(drafts[chosen]["procedure"])
    if problems:
        service_error(ServiceError("Ce brouillon est mal formé et ne peut pas être ouvert ici.", problems))
        return
    draft = editor.pinned(drafts[chosen]["draft_id"], drafts[chosen])
    procedure = draft["procedure"]
    left, right = st.columns([1.35, 1], gap="medium")
    with left, st.container(border=True, key="ui_card_review"):
        st.subheader("Corriger et valider", anchor=False)
        editor.show_report(report["results"][chosen])
        edits = editor.form(procedure, f"ui_draft_{draft['draft_id']}_{draft['revision']}", "Valider et enregistrer",
                            editor.possible_prerequisites(catalog, str(procedure.get("id"))))
        if edits:
            stored = guarded(services.publish, procedure, edits, draft, spinner="Contrôle et publication...")
            if stored:
                st.session_state.pop("ui_pins", None)
                flash(f"« {stored['procedure']['name']} » est enregistrée dans les ajouts internes.")
                st.rerun()
    with right, st.container(border=True, key="ui_card_evidence"):
        st.subheader("Données extraites et sources", anchor=False)
        editor.evidence(procedure)
        st.download_button("Exporter ce brouillon (JSON)", key="ui_m1_export", on_click="ignore",
                           data=json.dumps(procedure, ensure_ascii=False, indent=2), mime="application/json",
                           file_name=f"{procedure.get('id') or 'brouillon'}.json", icon=":material/data_object:")
