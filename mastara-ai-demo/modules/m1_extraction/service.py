"""Chaîne de traitement de M1 : PDF → texte → LLM → vérification → validation.

Utilisée par la page Streamlit (appel direct) et par l'API FastAPI (`backend/main.py`).
"""

from backend.contracts import ExtractionError
from backend.extractor import extract_information
from backend.pdf_parser import extract_text_from_pdf
from modules.m1_extraction import catalog
from modules.m1_extraction.validator import validate_procedures


def process_pdf(
    file_bytes: bytes,
    filename: str,
    model: str | None = None,
    save_drafts: bool = True,
) -> dict:
    """Traite un PDF et retourne le même dictionnaire que l'endpoint `/extract`."""

    if not filename or not filename.lower().endswith(".pdf"):
        raise ExtractionError(f"{filename}: only PDF files are supported", 400)

    from backend.uploads import validate, PDF_LOCK
    try:
        validate(filename, file_bytes, pdf_only=True)
    except ValueError as exc:
        raise ExtractionError(str(exc), 400) from exc
    with PDF_LOCK:
        document = extract_text_from_pdf(file_bytes)

    if not document["text"].strip():
        raise ExtractionError(f"{filename}: no text could be extracted", 400)

    result = extract_information(
        text=document["text"],
        filename=filename,
        model=model,
    )

    procedures = result.get("procedures", [])
    validation = validate_procedures(procedures)

    saved_to = None

    if procedures and save_drafts:
        catalog.add_drafts([catalog._dump(p) for p in procedures])
        saved_to = str(catalog.drafts_path())

    return {
        "success": True,
        "filename": filename,
        "pages_processed": document["pages_processed"],
        "pages_ocr": document["pages_ocr"],
        "character_count": document["character_count"],
        "extraction_method": document["extraction_method"],
        "page_methods": document["page_methods"],
        "extraction": result,
        "validation": validation,
        "saved_to": saved_to,
    }
