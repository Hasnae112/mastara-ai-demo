
"""
PDF text extraction with automatic OCR fallback.
Supports French, Arabic and English.
"""

import fitz
import pytesseract
from PIL import Image
import io
import os


# Configuration du chemin Tesseract
def _find_tesseract():
    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
    ]

    for path in candidates:
        if os.path.isfile(path):
            return path

    return "tesseract"


pytesseract.pytesseract.tesseract_cmd = os.environ.get(
    "MASTARA_TESSERACT"
) or _find_tesseract()

# Langues OCR souhaitées : français + arabe + anglais
OCR_LANGUAGES = "fra+ara+eng"

# Modèles de langue fournis avec le projet (partagés avec M3).
PROJECT_TESSDATA = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "ocr_models"
)


def _ocr_languages() -> str:
    """
    Langues OCR réellement disponibles.

    Si les modèles du projet (data/ocr_models) sont présents, on les
    utilise : le résultat est alors identique sur toutes les machines.
    Sinon on utilise les langues installées avec Tesseract.
    """

    wanted = OCR_LANGUAGES.split("+")

    if (
        "TESSDATA_PREFIX" not in os.environ
        and os.path.isfile(os.path.join(PROJECT_TESSDATA, "fra.traineddata"))
    ):
        os.environ["TESSDATA_PREFIX"] = PROJECT_TESSDATA

    try:
        available = set(pytesseract.get_languages(config=""))
    except Exception:
        return OCR_LANGUAGES

    languages = [code for code in wanted if code in available]

    return "+".join(languages) if languages else OCR_LANGUAGES

# Seuil de détection des pages scannées
MIN_CHARS = 50

# Résolution de l'image pour l'OCR
RENDER_DPI = 300


def _render_page(page: fitz.Page) -> Image.Image:
    """Convertit une page PDF en image."""

    zoom = RENDER_DPI / 72
    matrix = fitz.Matrix(zoom, zoom)

    pix = page.get_pixmap(
        matrix=matrix,
        colorspace=fitz.csRGB
    )

    return Image.open(
        io.BytesIO(pix.tobytes("png"))
    )



def _ocr_page(page: fitz.Page) -> str:
    """Run improved OCR with image preprocessing."""

    img = _render_page(page)

    # Conversion en niveaux de gris
    img = img.convert("L")

    # Amélioration du contraste
    from PIL import ImageEnhance, ImageFilter

    img = ImageEnhance.Contrast(img).enhance(1.8)

    # Réduction du bruit
    img = img.filter(ImageFilter.MedianFilter(size=3))

    # OCR français + arabe + anglais
    text = pytesseract.image_to_string(
        img,
        lang=_ocr_languages(),
        config="--psm 3 --oem 3"
    )

    return text.strip()



def extract_text_from_pdf(file_bytes: bytes) -> dict:
    """
    Extracts text from PDF bytes.

    Uses native extraction when possible.
    Uses OCR for scanned pages.

    Returns:
        text
        pages_processed
        pages_ocr
        character_count
        extraction_method
        page_methods
    """

    doc = fitz.open(
        stream=file_bytes,
        filetype="pdf"
    )

    all_text = []
    pages_ocr = 0
    page_methods = []

    try:
        for i, page in enumerate(doc):

            label = f"\n--- Page {i + 1} ---\n"
            native = page.get_text().strip()

            native_length = len(
                native.replace(" ", "").replace("\n", "")
            )

            if native_length >= MIN_CHARS:

                all_text.append(label + native)
                page_methods.append("native")

            else:

                try:
                    ocr_text = _ocr_page(page)

                    if ocr_text:
                        all_text.append(label + ocr_text)
                        page_methods.append("ocr")
                    else:
                        all_text.append(
                            label + "[Page appears blank or unreadable]"
                        )
                        page_methods.append("ocr_empty")

                except Exception as error:

                    all_text.append(
                        label
                        + native
                        + f"\n[OCR failed: {str(error)[:150]}]"
                    )

                    page_methods.append("ocr_failed")

                pages_ocr += 1

    finally:
        doc.close()

    full_text = "\n".join(all_text).strip()

    if pages_ocr == 0:
        method = "native"
    elif pages_ocr == len(page_methods):
        method = "ocr"
    else:
        method = "mixed"

    return {
        "text": full_text,
        "pages_processed": len(page_methods),
        "pages_ocr": pages_ocr,
        "character_count": len(full_text),
        "extraction_method": method,
        "page_methods": page_methods,
    }
