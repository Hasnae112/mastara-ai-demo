"""Génère les PDF de test de M1 (documents fictifs). Usage : python tests/fixtures/m1/generate_fixtures.py"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
FONT = HERE.parents[2] / "data" / "fonts" / "DejaVuSans.ttf"

PAGE_1 = [
    "FICHE ADMINISTRATIVE - Certificat de résidence",
    "SPÉCIMEN - FICTIF",
    "",
    "Organisme : Commune urbaine (document de démonstration)",
    "",
    "1. Description",
    "Le certificat de résidence atteste le domicile du demandeur.",
    "",
    "2. Pièces à fournir",
    "1. Copie de la carte nationale d'identité",
    "2. Justificatif de domicile de moins de 3 mois",
    "3. Procuration si le demandeur est représenté par un tiers",
    "",
    "3. Conditions",
    "Le demandeur doit résider dans la commune.",
]

PAGE_2 = [
    "4. Délais",
    "Délai de traitement : 5 jours ouvrables.",
    "Lieu de dépôt : bureau d'état civil de la commune.",
]


def native_pdf(path: Path, pages: list[list[str]]) -> None:
    pdfmetrics.registerFont(TTFont("DejaVu", str(FONT)))
    pdf = canvas.Canvas(str(path), pagesize=A4)

    for lines in pages:
        pdf.setFont("DejaVu", 12)
        y = 800
        for line in lines:
            pdf.drawString(60, y, line)
            y -= 22
        pdf.showPage()

    pdf.save()


def scanned_pdf(path: Path, lines: list[str]) -> None:
    """PDF sans texte sélectionnable : la page est une image."""

    image = Image.new("RGB", (1654, 2339), "white")      # A4 à 200 dpi
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT), 44)
    y = 150

    for line in lines:
        draw.text((120, y), line, fill="black", font=font)
        y += 80

    image.save(path, "PDF", resolution=200)


if __name__ == "__main__":
    native_pdf(HERE / "fiche_certificat_residence.pdf", [PAGE_1, PAGE_2])
    scanned_pdf(
        HERE / "fiche_scannee.pdf",
        ["Certificat de residence", "Pieces a fournir", "Copie de la carte nationale d'identite"],
    )
    native_pdf(HERE / "page_vide.pdf", [[]])
    print("PDF générés dans", HERE)
