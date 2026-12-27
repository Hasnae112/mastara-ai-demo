"""Page Streamlit du module M1 : extraction, correction et validation des procédures."""

import json

import streamlit as st

from modules.m1_extraction import catalog
from modules.m1_extraction.review import ReviewError, apply_edits
from modules.m1_extraction.service import ExtractionError, process_pdf
from modules.m1_extraction.validator import validate_procedure, validate_procedures

from modules.m1_extraction.status import ollama_status, tesseract_status

RESULTS_KEY = "m1_results"      # {nom_de_fichier: résultat d'extraction}
IMPORTS_KEY = "m1_imports"      # {nom_de_fichier: résultat importé depuis un JSON}


# ------------------------------------------------------------------
# Aides
# ------------------------------------------------------------------

def show_source(source) -> None:
    if not isinstance(source, dict):
        return

    parts = [source.get("filename")]
    pages = source.get("pages") or []

    if pages:
        parts.append("page(s) " + ", ".join(str(page) for page in pages))

    label = " · ".join(str(part) for part in parts if part)

    if label:
        st.caption(f"📄 {label}")

    if source.get("excerpt"):
        st.info(f"Extrait : {source['excerpt']}")


def show_validation(report: dict) -> None:
    for error in report.get("errors", []):
        st.error(error)

    for warning in report.get("warnings", []):
        st.warning(warning)

    if report.get("valid") and not report.get("warnings"):
        st.success("Aucune erreur détectée.")


# ------------------------------------------------------------------
# Revue et validation d'une procédure
# ------------------------------------------------------------------

def render_procedure_review(procedure: dict, key: str) -> None:
    """Formulaire de correction + bouton de validation pour une procédure."""

    title = f"{procedure.get('name', 'Sans nom')} — {procedure.get('id', '?')}"

    with st.expander(title, expanded=False):
        report = validate_procedure(procedure)
        show_validation(report)

        with st.form(f"m1_form_{key}"):
            name = st.text_input("Nom", procedure.get("name") or "", key=f"{key}_name")
            col1, col2, col3 = st.columns(3)
            organism = col1.text_input(
                "Organisme", procedure.get("organism") or "", key=f"{key}_organism"
            )
            processing = col2.text_input(
                "Délai de traitement (jours)",
                "" if procedure.get("processing_days") is None else str(procedure["processing_days"]),
                key=f"{key}_processing",
            )
            deadline = col3.text_input(
                "Délai maximal (jours)",
                "" if procedure.get("deadline_days") is None else str(procedure["deadline_days"]),
                key=f"{key}_deadline",
            )
            description = st.text_area(
                "Description", procedure.get("description") or "", key=f"{key}_description"
            )

            st.markdown("**Pièces requises**")
            rows = [
                {
                    "id": doc.get("id"),
                    "name": doc.get("name"),
                    "mandatory": bool(doc.get("mandatory", True)),
                    "validity_days": doc.get("validity_days"),
                }
                for doc in procedure.get("required_documents", [])
            ]
            edited_rows = st.data_editor(
                rows,
                key=f"{key}_documents",
                num_rows="fixed",
                hide_index=True,
                column_config={
                    "id": st.column_config.TextColumn("Identifiant", disabled=True),
                    "name": st.column_config.TextColumn("Libellé"),
                    "mandatory": st.column_config.CheckboxColumn("Obligatoire"),
                    "validity_days": st.column_config.NumberColumn(
                        "Validité (jours)", min_value=1, step=1
                    ),
                },
            ) if rows else []

            submitted = st.form_submit_button("✅ Valider et ajouter au catalogue", type="primary")

        if procedure.get("prerequisites"):
            st.markdown("**Prérequis** : " + ", ".join(map(str, procedure["prerequisites"])))

        for index, condition in enumerate(procedure.get("conditions", []), 1):
            st.markdown(f"**Condition {index}** — {condition.get('text') or condition.get('value')}")
            show_source(condition.get("source"))

        st.markdown("**Source de la procédure**")
        show_source(procedure.get("source"))

        if submitted:
            try:
                edited = apply_edits(procedure, {
                    "name": name,
                    "organism": organism,
                    "description": description,
                    "processing_days": processing,
                    "deadline_days": deadline,
                    "documents": list(edited_rows) if rows else [],
                })
                stored = catalog.publish_procedure(edited)
            except ReviewError as error:
                st.error(str(error))
            except catalog.PublicationError as error:
                st.error("Validation refusée :")
                for message in error.errors:
                    st.write(f"- {message}")
            else:
                st.success(
                    f"Procédure « {stored['name']} » ajoutée au catalogue "
                    f"(identifiant {stored['id']}). Elle est maintenant visible dans M2 et M3."
                )


def render_results(results: dict, prefix: str) -> None:
    for filename, data in results.items():
        procedures = data.get("extraction", {}).get("procedures", [])

        st.markdown(f"### 📄 {filename}")

        if "pages_processed" in data:
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Pages traitées", data["pages_processed"])
            col2.metric("Pages OCR", data.get("pages_ocr", 0))
            col3.metric("Caractères", f"{data.get('character_count', 0):,}")
            col4.metric("Méthode", data.get("extraction_method", "—"))

        if not procedures:
            st.warning(
                "Aucune procédure vérifiable n'a été trouvée : chaque information "
                "doit pouvoir être retrouvée dans le PDF."
            )
            continue

        summary = validate_procedures(procedures)
        st.caption(
            f"{summary['total']} procédure(s) : {summary['valid']} valide(s), "
            f"{summary['invalid']} à corriger."
        )

        for index, procedure in enumerate(procedures):
            render_procedure_review(procedure, f"{prefix}_{filename}_{index}")


# ------------------------------------------------------------------
# Onglets
# ------------------------------------------------------------------

def tab_extract() -> None:
    ok, message = ollama_status()
    (st.success if ok else st.warning)(message)

    files = st.file_uploader(
        "Fiches administratives (PDF)",
        type=["pdf"],
        accept_multiple_files=True,
        key="m1_files",
    )

    if files and st.button("Lire le texte et les pages OCR"):
        from backend.pdf_parser import extract_text_from_pdf
        from backend.uploads import validate, PDF_LOCK
        for file in files:
            try:
                content = file.getvalue()
                validate(file.name, content, pdf_only=True)
                with PDF_LOCK:
                    doc = extract_text_from_pdf(content)
                st.text(f"{file.name} · {doc['pages_processed']} pages · {doc['pages_ocr']} OCR")
                st.code(doc["text"], language=None, wrap_lines=True)
            except ValueError as error:
                st.error(str(error))

    if st.button("🔍 Extraire les procédures", type="primary", disabled=not files or not ok):
        results = st.session_state.setdefault(RESULTS_KEY, {})

        for file in files:
            with st.spinner(f"Extraction de {file.name}…"):
                try:
                    results[file.name] = process_pdf(file.getvalue(), file.name)
                except ExtractionError as error:
                    st.error(str(error))
                except Exception as error:
                    st.error(f"{file.name} : extraction impossible ({error}).")

    if not ok:
        st.info(
            "Sans Ollama, vous pouvez importer des procédures déjà extraites "
            "(onglet « Importer un JSON »)."
        )

    results = st.session_state.get(RESULTS_KEY, {})

    if results:
        render_results(results, "pdf")

        st.download_button(
            "⬇️ Télécharger les extractions (JSON)",
            json.dumps(results, ensure_ascii=False, indent=2),
            file_name="extractions_m1.json",
            mime="application/json",
        )


def parse_import(raw: bytes) -> list[dict]:
    """Lit un fichier JSON de procédures (liste, ou objet avec la clé `procedures`)."""

    if len(raw) > 2_000_000:
        raise ValueError("Limite JSON de 2 Mo dépassée.")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"JSON illisible : {error}")

    if isinstance(data, dict) and isinstance(data.get("procedures"), list):
        data = data["procedures"]

    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ValueError("Le fichier doit contenir une liste de procédures.")

    from shared.models import Procedure
    if len(data) > 100:
        raise ValueError("Limite de 100 procédures par import.")
    return [Procedure.model_validate(p).model_dump(mode="json") for p in data]


def tab_import() -> None:
    st.caption(
        "Mode de repli (LLM indisponible) : importez des procédures déjà extraites, "
        "puis corrigez-les et validez-les comme une extraction normale."
    )

    file = st.file_uploader("Fichier JSON de procédures", type=["json"], key="m1_json")

    if file is not None:
        try:
            procedures = parse_import(file.getvalue())
        except ValueError as error:
            st.error(str(error))
        else:
            st.session_state.setdefault(IMPORTS_KEY, {})[file.name] = {
                "extraction": {"procedures": procedures}
            }

    imports = st.session_state.get(IMPORTS_KEY, {})

    if imports:
        render_results(imports, "json")


def tab_catalog() -> None:
    procedures = catalog.read_list(catalog.catalog_path())

    if not procedures:
        st.info("Le catalogue validé est vide. Validez une procédure pour l'ajouter.")
        return

    st.success(f"{len(procedures)} procédure(s) validée(s) — lues par M2 et M3.")

    st.dataframe(
        [
            {
                "ID": item.get("id"),
                "Nom": item.get("name"),
                "Pièces": len(item.get("required_documents", [])),
                "Conditions": len(item.get("conditions", [])),
                "Source": (item.get("source") or {}).get("filename"),
            }
            for item in procedures
        ],
        hide_index=True,
        use_container_width=True,
    )

    col1, col2 = st.columns([3, 1])
    chosen = col1.selectbox("Retirer une procédure", [item.get("id") for item in procedures])

    if col2.button("Retirer"):
        catalog.remove_procedure(chosen)
        st.rerun()

    st.download_button(
        "⬇️ Télécharger le catalogue (JSON)",
        json.dumps(procedures, ensure_ascii=False, indent=2),
        file_name="procedures.json",
        mime="application/json",
    )


def render_m1_page() -> None:
    """Page « Extraction des procédures » (module M1), appelée par app.py."""

    st.title("📄 Extraction des procédures")
    st.caption(
        "Module M1 : PDF → procédures structurées avec sources, à corriger puis valider."
    )

    ocr_ok, ocr_message = tesseract_status()
    st.caption(("🟢 " if ocr_ok else "🟠 ") + ocr_message)

    extract, imported, validated = st.tabs(
        ["Extraire depuis un PDF", "Importer un JSON", "Catalogue validé"]
    )

    with extract:
        tab_extract()

    with imported:
        tab_import()

    with validated:
        tab_catalog()
