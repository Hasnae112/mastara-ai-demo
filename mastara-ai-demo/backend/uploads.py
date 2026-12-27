from io import BytesIO
from pathlib import Path

import fitz
from PIL import Image
from modules.m3_verification.extractor import PDF_LOCK

LIMIT = 15 * 1024**2


def validate(name, content, pdf_only=False):
    if not name or len(name) > 200 or any(c in name for c in "/\\:\0\r\n"):
        raise ValueError("Nom de fichier invalide.")
    if not 0 < len(content) <= LIMIT:
        raise ValueError("Fichier vide ou supérieur à 15 Mo.")
    ext = Path(name).suffix.lower()
    try:
        if ext == ".pdf" and content.startswith(b"%PDF-"):
            with PDF_LOCK, fitz.open(stream=content, filetype="pdf") as pdf:
                if pdf.is_pdf and not pdf.needs_pass and 0 < len(pdf) <= 40 and all(
                    0 < max(page.rect.width, page.rect.height) <= 2000 for page in pdf
                ):
                    return
        elif not pdf_only and ext in (".png", ".jpg", ".jpeg"):
            with Image.open(BytesIO(content)) as image:
                if image.format == ("PNG" if ext == ".png" else "JPEG") and image.width * image.height <= 20000000:
                    image.verify()
                    return
    except Exception as exc:
        raise ValueError("Fichier illisible ou endommagé.") from exc
    raise ValueError("Format, dimensions ou nombre de pages non autorisé.")
