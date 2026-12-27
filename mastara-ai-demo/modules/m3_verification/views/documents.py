"""Dépôt, lecture et classement des documents."""
from __future__ import annotations

from datetime import date
from html import escape

import streamlit as st

from .. import presentation as show
from .. import state
from ..ai.intelligent_extractor import (DATE_FIELDS, FIELD_LABELS, describe, extract_with_llm,
                                        show_value)
from ..ai.llm_provider import local_llm
from ..components import (icon, list_item, notice, page_title, section, tag,
                          unconfirmed_section)
from ..conditions import relevant_unconfirmed, split_documents
from ..engine import accepted_formats, max_megabytes
from ..extractor import extract_fields
from ..i18n import t, te
from ..models import M3Procedure
from ..service import OTHER, analyze_documents, recognition, verify_dossier
from ..settings import is_cloud, max_files
from ..validator import AnalyzedDocument


def _analyze(procedure: M3Procedure) -> list[AnalyzedDocument]:
    applicable = split_documents(procedure, st.session_state.m3_answers)[0]
    uploads, cache = state.uploads(), st.session_state.m3_cache
    if all(u.content in cache for u in uploads):
        return analyze_documents(procedure, uploads, applicable, cache)
    with st.spinner(t("Analyse en cours...")):  # affiché seulement pendant une vraie lecture
        return analyze_documents(procedure, uploads, applicable, cache)


def render(procedure: M3Procedure) -> None:
    page_title(t("Vos documents"), show.display_name(procedure))
    files, side = st.columns([1.6, 1], gap="large")
    with files:
        allowed = not is_cloud() or _only_fictional()
        uploads = allowed and st.file_uploader(
            t("Glissez vos fichiers ici ou parcourez votre ordinateur"), type=accepted_formats(),
            accept_multiple_files=True, key=f"m3_upload_{st.session_state.m3_uploader}",
            max_upload_size=max_megabytes())
        if uploads:
            if not state.add_files(uploads):
                st.session_state.m3_flash = t("Limite de {n} fichiers atteinte.", n=max_files())
            st.rerun()
        flash = st.session_state.pop("m3_flash", None)
        if flash:
            notice(flash, "warning", "alert")
        analyzed = _analyze(procedure)
        _files(procedure, analyzed, _to_confirm(procedure, analyzed))
    with side, st.container(border=True, key="m3_card_needed"):
        _requirements(procedure, analyzed)
    back, _, forward = st.columns([1, .8, 1.4])
    back.button(t("Retour"), key="m3_back_3", width="stretch", on_click=state.go,
                args=(state.PROFILE,))
    forward.button(t("Vérifier mon dossier"), key="m3_next_5", type="primary", width="stretch",
                   on_click=state.go, args=(state.RESULTS,), icon=":material/fact_check:")


def _to_confirm(procedure: M3Procedure, analyzed: list[AnalyzedDocument]) -> dict[str, str]:
    """{nom du fichier : pièce} que seule une personne peut vérifier."""
    if not analyzed:
        return {}
    result = verify_dossier(procedure, state.profile(), state.uploads(), date.today(), st.session_state.m3_cache)
    return {d.filename: d.name for d in result.documents if d.human_check}


def _only_fictional() -> bool:
    """En ligne : le dépôt s'ouvre seulement après l'engagement de n'utiliser que du fictif."""
    notice(t("Serveur de test partagé : ne déposez jamais une vraie pièce d'identité ni un document "
             "personnel."),
           "warning", "alert")
    return st.checkbox(t("Je confirme que je dépose uniquement des documents fictifs."),
                       key="m3_fictional_only")


def _requirements(procedure: M3Procedure, analyzed: list[AnalyzedDocument]) -> None:
    applicable, _, pending = split_documents(procedure, st.session_state.m3_answers)
    received = {a.assigned_to for a in analyzed if a.assigned_to and not a.duplicate_of}
    done = sum(d.document_id in received for d in applicable)
    st.subheader(t("Vos pièces à fournir"), anchor=False)
    if applicable:
        st.html(f'<div class="m3-count"><b>{done} / {len(applicable)}</b>'
                f'<span>{escape(t("pièces avec un document"))}</span></div>')
    required, optional = [], []
    for document in applicable:
        here = document.document_id in received
        label = (tag(t("Document reçu"), "valid", "check") if here
                 else tag(t("En attente"), icon_name="circle"))
        (required if document.mandatory else optional).append(list_item(
            "file-check" if here else "file", document.name, [], "" if here else "wait",
            f'<div class="m3-tags" style="margin-top:.3rem">{label}</div>'))
    waiting = [list_item("help", d.name, [], "ask") for d in pending]
    html = (section(t("Obligatoires dans votre situation"), required)
            + section(t("À clarifier"), waiting, t("Répondez au questionnaire pour savoir si elles vous "
                                                   "concernent."))
            + section(t("Facultatives"), optional))
    st.html(html or f"<p>{escape(t('Aucune pièce certaine à ce stade.'))}</p>")
    unconfirmed_section(relevant_unconfirmed(procedure, st.session_state.m3_answers),
                        procedure.source_url)
    st.caption(t("« Document reçu » ne veut pas dire « conforme » : le contrôle se fait à l'étape "
                 "suivante."))


def _size(content: bytes) -> str:
    size = len(content) / 1024
    return (t("{n} Mo", n=f"{size / 1024:.1f}") if size >= 1024
            else t("{n} Ko", n=max(1, round(size))))


def _files(procedure: M3Procedure, analyzed: list[AnalyzedDocument], to_confirm: dict[str, str]) -> None:
    files = st.session_state.m3_files
    if not files:
        notice(t("Aucun document pour le moment. Vous pouvez aussi lancer la vérification pour "
                 "obtenir la liste de ce qui manque."))
        return
    names = {d.document_id: d.name for d in procedure.documents}
    st.subheader(t("Documents déposés ({n})", n=len(files)), anchor=False)
    for file, item in zip(files, analyzed):
        with st.container(border=True, key=f"m3_card_file_{file['id']}"):
            _file(file, item, names, recognition(item, procedure.documents))
            expected = to_confirm.get(file["filename"])
            if expected and names.get(item.assigned_to or "") == expected and not item.duplicate_of:
                key = f"m3_confirm_{file['id']}"
                st.checkbox(t("J'ai vérifié ce document moi-même : il correspond à « {name} ».", name=expected),
                            value=bool(file.get("confirmed")), key=key, on_change=state.confirm_file,
                            args=(file["id"], key),
                            help=t("MASTARA ne peut pas contrôler ce document. Il restera signalé comme vérifié "
                                   "par vous, jamais comme conforme."))


def _read_values(item: AnalyzedDocument) -> str:
    """Valeurs tirées d'une image : le citoyen peut repérer une erreur de lecture."""
    fields = item.fields
    values = [(t("Nom"), fields.person_name), (t("Numéro"), fields.id_number),
              (t("Délivrance"), fields.issue_date and f"{fields.issue_date:%d/%m/%Y}"),
              (t("Expiration"), fields.expiry_date and f"{fields.expiry_date:%d/%m/%Y}")]
    shown = " ; ".join(f"{label} {value}" for label, value in values if value)
    return t("Informations lues : {values}.", values=shown) if shown else t("Aucune date ni identité lue.")


_RECOGNITION = {"reconnu": ("Reconnu", "valid", "check"), "a_verifier": ("À vérifier", "expired", "help"),
                "non_reconnu": ("Non reconnu", "missing", "cross")}


def _file(file: dict, item: AnalyzedDocument, names: dict[str, str], known: str) -> None:
    found = item.classification
    label, css, sign = _RECOGNITION[known]
    tags = tag(t(label), css, sign)
    if item.pdf.textless:
        detail = t("Aucun texte dans ce fichier. Si c'est une photo ou un plan, indiquez ci-dessous de quelle "
                   "pièce il s'agit, puis vérifiez-la vous-même.")
    elif not item.pdf.readable:
        tags, detail = tag(t("Erreur de lecture"), "missing", "cross"), te(item.pdf.error or "")
    elif found.doc_type:
        tags += tag(found.label)
        detail = t("Reconnu grâce au contenu : {clues}.", clues=te(", ".join(found.evidence))) + " " + (
            t("Certitude forte : le titre du document correspond.") if found.confidence == "élevée"
            else t("Certitude moyenne : vérifiez le type."))
        if item.assigned_to is None:
            detail += " " + t("Ce document n'est pas demandé pour cette démarche.")
        elif known == "a_verifier" and item.manual:
            detail += " " + t("Il ne correspond pas à la pièce que vous avez choisie.") * (not item.pdf.uncertain)
    elif found.semantic_label:
        tags += tag(t("Proposition de l'IA locale")) + tag(found.semantic_label)
        detail = t("D'après le sens du texte. Ce n'est pas une preuve : confirmez la pièce ci-dessous.")
    else:
        detail = t("Type non reconnu. Indiquez ci-dessous de quelle pièce il s'agit.")
    if item.pdf.readable and item.pdf.method == "ocr":
        if item.pdf.uncertain:
            tags += tag(t("Lecture incertaine"), "expired", "alert")
            detail += " " + te(item.pdf.uncertain)
        else:
            detail += " " + t("Lu par reconnaissance optique, confiance {n} %. Vérifiez les "
                              "informations lues.", n=item.pdf.confidence)
        detail += " " + _read_values(item)
    if item.pdf.warnings:
        detail += " " + te(" ".join(item.pdf.warnings))
    if item.duplicate_of:
        tags += tag(t("Doublon"), "expired", "alert")
        detail = t("Identique à « {name} » : ce fichier sera ignoré.", name=item.duplicate_of)
    st.html(f'<div class="m3-file">{icon("file", 24)}<div><b dir="auto">{escape(file["filename"])}</b> '
            f'<span style="color:var(--c-muted)">({escape(_size(file["content"]))})</span>'
            f'<div class="m3-tags">{tags}</div><small>{escape(detail)}</small></div></div>')
    choice, replace, remove = st.columns([2.3, 1.15, 1.15], vertical_alignment="bottom")
    automatic = names.get(item.assigned_to or "") if file["assigned_to"] is None else None
    key, options = f"m3_type_{file['id']}", [None, *names, OTHER]

    def label(option: str | None) -> str:
        if option is None:
            return t("Automatique : {name}", name=automatic or t("aucune pièce"))
        return t("Autre document, hors dossier") if option == OTHER else names[option]

    choice.selectbox(
        t("Pièce correspondante"), options, key=key, format_func=label,
        index=options.index(file["assigned_to"]) if file["assigned_to"] in options else 0,
        on_change=state.assign_file, args=(file["id"], key))
    with replace.popover(t("Remplacer"), width="stretch"):
        replace_key = f"m3_replace_{file['id']}"
        st.file_uploader(t("Nouveau fichier"), type=accepted_formats(), key=replace_key,
                         on_change=state.replace_file, args=(file["id"], replace_key),
                         max_upload_size=max_megabytes())
    remove.button(t("Supprimer"), key=f"m3_delete_{file['id']}", on_click=state.remove_file,
                  args=(file["id"],), width="stretch")
    if item.pdf.readable and not item.duplicate_of:
        _information(file, item)


def _information(file: dict, item: AnalyzedDocument) -> None:
    """Informations lues, avec leur preuve ; le citoyen peut signaler et corriger une erreur."""
    pages = item.pdf.page_texts or [item.pdf.text]
    values = {f.name: f for f in describe(item.fields, pages)}
    with st.expander(t("Informations lues ({n})", n=len(values))):
        origins = {"lecture": t("lue dans le document"), "ia": t("proposée par l'IA locale"),
                   "declare": t("corrigée par vous")}
        for name, label in FIELD_LABELS.items():
            found = values.get(name)
            if found is None:
                st.html(f"<span>{escape(t(label))} : <i>{escape(t('inconnue'))}</i></span>")
                continue
            proof = (f" {escape(t('Page {n}', n=found.page))} : « {escape(found.excerpt or '')} »"
                     if found.page else "")
            st.html(f'<span class="m3-fields">{escape(t(label))} : <b dir="auto">{escape(found.value)}</b>'
                    f" <small>({escape(origins[found.origin])}).{proof}</small></span>")
        llm = local_llm()
        if llm.status().chat and len(values) < len(FIELD_LABELS):
            if st.button(t("Chercher les informations manquantes avec l'IA locale"),
                         key=f"m3_ai_{file['id']}", icon=":material/auto_awesome:"):
                with st.spinner(t("Analyse en cours...")):
                    proposal = extract_with_llm(pages, item.fields, llm)
                state.propose_values(file["id"], proposal)
                st.session_state.m3_flash = t(
                    "L'IA locale a trouvé {n} information(s), à vérifier.", n=len(proposal))
                st.rerun()
        st.caption(t("Une erreur ? Corrigez la valeur, ou videz le champ. Une valeur corrigée sert aux "
                     "alertes mais ne suffit pas à valider une pièce."))
        with st.form(f"m3_fix_{file['id']}", border=False):
            entered = {name: st.text_input(
                t(label), values[name].value if name in values else "",
                key=f"m3_field_{file['id']}_{name}",
                placeholder=t("JJ/MM/AAAA") if name in DATE_FIELDS else "")
                for name, label in FIELD_LABELS.items()}
            if st.form_submit_button(t("Enregistrer mes corrections")):
                read = extract_fields(item.pdf.text, item.classification.doc_type)[0]
                state.correct_file(file["id"], {
                    name: value for name, value in entered.items()
                    if value.strip() != show_value(getattr(read, name) or "")
                    and not (name in values and values[name].origin == "ia"
                             and values[name].value == value.strip())})
                st.rerun()
