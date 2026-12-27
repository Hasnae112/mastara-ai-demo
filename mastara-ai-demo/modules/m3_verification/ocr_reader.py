"""Adaptateur entre le composant OCR (`modules.m3_ocr`) et M3.

Principes :
- un PDF contenant du texte garde la lecture de M3, plus précise sur les titres ;
- l'OCR n'est utilisé que pour les images et les pages sans texte ;
- le classement et les contrôles restent ceux de M3 : le type proposé par l'OCR peut
  confondre une pièce citée avec la pièce elle-même, il n'est donc pas retenu ;
- une lecture incertaine rend la pièce « non vérifiable », jamais conforme.

Désactivation : MASTARA_M3_OCR=0. Sans Tesseract ou sans modèles, M3 revient tout seul à
la lecture PDF et n'annonce que ce format.
"""
from __future__ import annotations

import os
import warnings
from typing import Any, Optional

from .extractor import MIN_CHARS, PdfText, read_pdf
from .textutils import squash

_ERRORS = {
    "unsupported_format": "Ce format n'est pas pris en charge.",
    "invalid_image": "L'image est endommagée ou illisible.",
    "invalid_pdf": "Le PDF est endommagé ou illisible.",
    "encrypted_pdf": "Le PDF est protégé par un mot de passe.",
    "page_limit": "Le document dépasse 12 pages, ce que la lecture des scans n'accepte pas.",
    "size_limit": "Le fichier dépasse 12 Mo.",
    "pixel_limit": "L'image est trop grande. Réduisez sa définition.",
    "pixel_or_frame_limit": "L'image est trop grande ou animée.",
    "timeout": "La lecture a pris trop de temps. Déposez une image plus simple.",
    "empty_or_invalid": "Le fichier est vide.",
}
_TECHNICAL = "La lecture automatique a échoué. Déposez un PDF contenant du texte."
_UNCERTAIN = {"low_confidence", "uncertain_word", "partial_ocr", "date_uncertain",
              "date_conflict", "partial_languages"}


def _component():
    with warnings.catch_warnings():  # le composant importe « fitz », ancien nom de PyMuPDF
        warnings.simplefilter("ignore", FutureWarning)
        from modules import m3_ocr
        from modules.m3_ocr import engine
    return m3_ocr, engine


class OCRReader:
    """Lecteur combiné : texte natif d'abord, reconnaissance optique ensuite."""

    name = "Lecture PDF et reconnaissance optique locale"
    formats = ("pdf", "jpg", "jpeg", "png")
    max_megabytes = 12

    def __init__(self) -> None:
        self._ocr, _ = _component()

    def read(self, content: bytes, filename: str) -> PdfText:
        is_pdf = b"%PDF" in content[:1024]
        native = read_pdf(content) if is_pdf else None
        if native and native.error and "scan" not in native.error:
            return native  # protégé, endommagé, vide : l'OCR n'y changerait rien
        result = self._ocr.analyze(content)
        scanned = [p for p in result.pages if p.method != "native"]
        if native and native.readable and not scanned:
            self._suggest_split(native, result)  # PDF entièrement numérique
            return native
        if native and native.readable and result.errors:
            native.warnings.append("Certaines pages numérisées n'ont pas pu être lues.")
            return native
        return self._from_ocr(result, native)

    @staticmethod
    def _suggest_split(document: PdfText, result: Any) -> None:
        if result.possible_starts:
            pages = ", ".join(map(str, result.possible_starts))
            document.warnings.append(
                f"Ce fichier semble contenir plusieurs documents (page {pages}). Déposez une "
                "pièce par fichier.")

    def _from_ocr(self, result: Any, native: Optional[PdfText]) -> PdfText:
        document = PdfText(pages=len(result.pages), method="ocr")
        codes = [*result.errors, *(e for p in result.pages for e in p.errors)]
        document.page_texts = [p.text for p in result.pages]
        document.text = "\n".join(p.text for p in result.pages if p.text)
        if len(squash(document.text).replace(" ", "")) < MIN_CHARS:
            document.error = (_ERRORS.get(codes[0], _TECHNICAL) if codes else
                              "Aucun texte n'a pu être lu, même par reconnaissance optique.")
            return document
        scores = [p.confidence for p in result.pages if p.confidence is not None]
        document.confidence = round(min(scores)) if scores else None
        doubts = {w for p in result.pages for w in p.warnings} & _UNCERTAIN
        if doubts or codes:
            document.uncertain = (
                "La reconnaissance optique est incertaine"
                + (f" (confiance {document.confidence} %)" if document.confidence else "")
                + ". Relisez ce document ou déposez une image plus nette.")
        if native and native.title:  # première page numérique, suite numérisée
            document.title, document.header = native.title, native.header
        else:
            lines = [line for line in document.text.splitlines() if line.strip()
                     and not any(m in squash(line) for m in ("document fictif", "specimen"))]
            document.title = "\n".join(lines[:2])
            document.header = "\n".join(lines[:12])
        self._suggest_split(document, result)
        return document


def enabled() -> bool:
    return os.environ.get("MASTARA_M3_OCR", "1").strip().lower() not in ("0", "non", "false")


def create() -> Optional[OCRReader]:
    """Lecteur OCR si le composant, Tesseract et les modèles sont présents, sinon None."""
    try:
        _, engine = _component()
        if not engine.executable() or not any(engine.MODELS.glob("*.traineddata")):
            return None
        return OCRReader()
    except Exception:  # composant absent ou incompatible : lecture PDF seule
        return None
