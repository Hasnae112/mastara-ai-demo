"""Point de branchement du moteur documentaire (lecture, OCR, classification).

Ordre de choix : lecteur enregistré par `register_reader`, lecteur désigné par
MASTARA_M3_READER, OCR intégré s'il est utilisable (`ocr_reader.py`), puis lecture PDF
intégrée. Un autre moteur se branche sans modifier l'interface ni les règles :

    class LecteurOCR:
        name = "Autre OCR"
        formats = ("pdf", "jpg", "jpeg", "png")
        def read(self, content: bytes, filename: str) -> PdfText | dict: ...
        def classify(self, document, requirements): ...      # facultatif

    register_reader(LecteurOCR())

ou, sans toucher au code : MASTARA_M3_READER="modules.m3_ocr.lecteur:LecteurOCR"

L'interface n'annonce que les formats déclarés par le lecteur réellement actif.
"""
from __future__ import annotations

import hashlib
import importlib
import os
from functools import lru_cache
from pathlib import PurePath
from typing import Any, Iterable, Optional, Protocol

from .classifier import classify as classify_text
from .extractor import PDF_LOCK, PdfText, read_pdf
from .models import Classification, M3Document
from .settings import limit_megabytes


class DocumentReader(Protocol):
    name: str
    formats: tuple[str, ...]

    def read(self, content: bytes, filename: str) -> PdfText | dict[str, Any]: ...


class PdfTextReader:
    """Lecteur intégré : PDF avec texte sélectionnable, sans OCR."""

    name = "Lecture PDF locale"
    formats = ("pdf",)
    max_megabytes = 15

    def read(self, content: bytes, filename: str) -> PdfText:
        return read_pdf(content)


_default = PdfTextReader()
_registered: Optional[DocumentReader] = None
_from_env: dict[str, DocumentReader | None] = {}
load_error: Optional[str] = None


def register_reader(reader: Optional[DocumentReader]) -> None:
    """Active un lecteur ; None rétablit le lecteur intégré."""
    global _registered
    _registered = reader


def _environment_reader() -> Optional[DocumentReader]:
    global load_error
    target = os.environ.get("MASTARA_M3_READER", "").strip()
    if not target:
        return None
    if target not in _from_env:
        try:
            module, _, name = target.partition(":")
            factory = getattr(importlib.import_module(module), name)
            _from_env[target] = factory() if callable(factory) else factory
            load_error = None
        except Exception as exc:  # moteur absent ou cassé : M3 continue avec le sien
            _from_env[target] = None
            load_error = f"{target} : {type(exc).__name__}"
    return _from_env[target]


@lru_cache(maxsize=1)
def _ocr_reader() -> Optional[DocumentReader]:
    from . import ocr_reader
    return ocr_reader.create()


def active_reader() -> DocumentReader:
    from .ocr_reader import enabled
    return (_registered or _environment_reader() or (_ocr_reader() if enabled() else None)
            or _default)


def accepted_formats() -> list[str]:
    return [f.lower().lstrip(".") for f in active_reader().formats]


def format_names() -> str:
    """Formats à annoncer : « PDF, JPG, PNG »."""
    return ", ".join(f.upper() for f in accepted_formats() if f != "jpeg")


def max_megabytes() -> int:
    return limit_megabytes(getattr(active_reader(), "max_megabytes", 15))


def reads_images() -> bool:
    return "png" in accepted_formats()


def _coerce(value: PdfText | dict[str, Any], content: bytes) -> PdfText:
    if isinstance(value, dict):
        known = {k: v for k, v in value.items() if k in PdfText.__dataclass_fields__}
        value = PdfText(**known)
    value.text = value.text or ""
    value.header = value.header or "\n".join(value.text.splitlines()[:12])
    value.title = value.title or "\n".join(value.text.splitlines()[:2])
    value.page_texts = value.page_texts or [value.text]
    value.sha256 = value.sha256 or hashlib.sha256(content).hexdigest()
    return value


def read_document(content: bytes, filename: str) -> PdfText:
    """Lit un fichier avec le lecteur actif ; une panne de celui-ci ne bloque pas M3.

    PyMuPDF n'accepte pas les appels simultanés : les sessions passent une à la fois, ce qui
    limite aussi la mémoire utilisée par l'OCR.
    """
    with PDF_LOCK:
        return _read_document(content, filename)


def _read_document(content: bytes, filename: str) -> PdfText:
    reader = active_reader()
    if reader is _default:
        return _default.read(content, filename)
    try:
        return _coerce(reader.read(content, filename), content)
    except Exception as exc:
        if PurePath(filename).suffix.lower() == ".pdf":
            fallback = _default.read(content, filename)
            fallback.warnings.append("Lecture avancée indisponible : lecture PDF simple utilisée.")
            return fallback
        return PdfText(sha256=hashlib.sha256(content).hexdigest(),
                       error=f"Le moteur de lecture a échoué ({type(exc).__name__}).")


def classify_document(document: PdfText, requirements: Iterable[M3Document]) -> Classification:
    """Classification du lecteur actif s'il en propose une, sinon règles de M3."""
    requirements = list(requirements)
    custom = getattr(active_reader(), "classify", None)
    if custom and document.readable:
        try:
            result = custom(document, requirements)
            if result is not None:
                return Classification.model_validate(result)
        except Exception:
            pass  # les règles de M3 prennent le relais
    return classify_text(document, requirements)
