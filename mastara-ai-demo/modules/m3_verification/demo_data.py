"""Dossiers fictifs : de vrais PDF synthétiques, datés par rapport au jour d'exécution.

Le mode démonstration les génère en mémoire, les dates restent donc toujours justes.
Pour les écrire sur disque (test manuel du glisser-déposer) :

    python -m modules.m3_verification.demo_data
"""
from __future__ import annotations

import html
import io
import zipfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Optional

import pymupdf

from .catalog import DEMO_PATH
from .extractor import PDF_LOCK
from .models import CitizenProfile, UploadedDocument
from .settings import FONTS

MARK = "DOCUMENT FICTIF - TEST"
# La police intégrée à PyMuPDF produit un texte arabe non relisible : on utilise Arial ou,
# à défaut, la police DejaVu fournie avec l'application.
_FONTS = [Path("C:/Windows/Fonts/arial.ttf"), FONTS / "DejaVuSans.ttf"]
ARABIC_FONT = next((f for f in _FONTS if f.is_file()), _FONTS[-1])
OUTPUT = DEMO_PATH.parent / "dossiers"

NAME = ("ZAHRAOUI", "Nadia")
ID_NUMBER = "ZZ000123"
ADDRESS = "12 rue Imaginaire, Ville-Exemple"
OTHER = ("BERRADA", "Karim")
FOREIGNER = ("MARTIN", "Claire")
FOREIGN_ID = "Z000456X"

_CSS = """
* { font-family: sans-serif; color: #1c2b3a; }
.mark { font-size: 10px; font-weight: bold; text-align: center; color: #b42318; }
h1 { font-size: 22px; text-align: center; margin: 26px 0 4px 0; }
h2 { font-size: 13px; margin: 18px 0 4px 0; }
.ar { font-family: ar; font-size: 22px; font-weight: bold; text-align: center; margin: 0 0 18px 0; }
p { font-size: 12px; margin: 7px 0; }
"""


def _fr(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def make_pdf(title: str, rows: list[tuple[str, str]], intro: str = "", closing: str = "",
             arabic_title: str = "") -> bytes:
    body = [f'<p class="mark">{MARK} / SPÉCIMEN - FICTIF, SANS VALEUR</p>',
            f"<h1>{html.escape(title)}</h1>"]
    if arabic_title and ARABIC_FONT.is_file():
        body.append(f'<p class="ar" dir="rtl">{arabic_title}</p>')
    if intro:
        body.append(f"<p>{html.escape(intro)}</p>")
    for label, value in rows:
        body.append(f"<p><b>{html.escape(label)} :</b> {html.escape(value)}</p>" if value
                    else f"<h2>{html.escape(label)}</h2>")
    if closing:
        body.append(f"<p>{html.escape(closing)}</p>")
    body.append(f'<p class="mark">{MARK}</p>')
    with PDF_LOCK, pymupdf.open() as pdf:
        page = pdf.new_page()
        page.draw_rect(page.rect + (34, 34, -34, -34), color=(0.8, 0.84, 0.88))
        css, options = _CSS, {}
        if ARABIC_FONT.is_file():
            css = f"@font-face {{font-family: ar; src: url({ARABIC_FONT.name});}}" + css
            options["archive"] = pymupdf.Archive(str(ARABIC_FONT.parent))
        page.insert_htmlbox(page.rect + (56, 48, -56, -48), "".join(body), css=css, **options)
        pdf.subset_fonts()
        pdf.set_metadata({"title": f"{title} ({MARK})", "producer": "MASTARA AI M3"})
        return pdf.tobytes(garbage=4, deflate=True)


def identity_card(today: date, expired: bool = False, person=NAME,
                  days: Optional[int] = None) -> bytes:
    """`days` : jours restants avant l'expiration, pour tester les alertes."""
    expiry = today + timedelta(days=days if days is not None else -45 if expired else 4 * 365)
    return make_pdf("CARTE NATIONALE D'IDENTITÉ", [
        ("Nom", person[0]), ("Prénom", person[1]), ("Date de naissance", "14/05/1992"),
        ("N° CIN", ID_NUMBER), ("Adresse", "3 avenue Fictive, Ville-Exemple"),
        ("Date de délivrance", _fr(expiry - timedelta(days=10 * 365))),
        ("Date d'expiration", _fr(expiry))], arabic_title="البطاقة الوطنية للتعريف")


def residence_permit(today: date) -> bytes:
    return make_pdf("CARTE DE SÉJOUR", [
        ("Nom", FOREIGNER[0]), ("Prénom", FOREIGNER[1]), ("Nationalité", "Pays-Exemple"),
        ("Carte de séjour N°", FOREIGN_ID),
        ("Date de délivrance", _fr(today - timedelta(days=200))),
        ("Valable jusqu'au", _fr(today + timedelta(days=900)))], arabic_title="بطاقة الإقامة")


def residence_certificate(today: date, age: int = 20, person=NAME,
                          id_number: str = ID_NUMBER) -> bytes:
    return make_pdf("CERTIFICAT DE RÉSIDENCE", [
        ("Nom et prénom", " ".join(person)),
        ("Titulaire de la carte nationale d'identité N°", id_number),
        ("Adresse", ADDRESS)],
        intro="Le présent certificat atteste que la personne ci-dessous réside à l'adresse "
              "indiquée.",
        closing=f"Fait à Ville-Exemple, le {_fr(today - timedelta(days=age))}",
        arabic_title="شهادة السكنى")


def sale_contract(today: date) -> bytes:
    signed = max(date(today.year, 1, 1), today - timedelta(days=60))
    return make_pdf("CONTRAT DE VENTE", [
        ("VENDEUR", ""), ("Nom et prénom", " ".join(NAME)), ("CIN N°", ID_NUMBER),
        ("ACQUÉREUR", ""), ("Nom et prénom", "IDRISSI Youssef"), ("CIN N°", "ZZ000789"),
        ("BIEN VENDU", ""), ("Désignation", "Appartement fictif, 8 rue Inventée"),
        ("Prix de vente", "Montant fictif")],
        closing=f"Fait à Ville-Exemple, le {_fr(signed)}")


def lease(today: date) -> bytes:
    return make_pdf("CONTRAT DE BAIL", [
        ("Locataire", " ".join(NAME)), ("CIN N°", ID_NUMBER),
        ("Bailleur", "Société Imaginaire"), ("Loyer", "Montant fictif")],
        closing=f"Fait à Ville-Exemple, le {_fr(today - timedelta(days=100))}")


def scanned_certificate(today: date, dpi: int = 40, quality: int = 20) -> bytes:
    """Image seule, sans texte sélectionnable ; illisible par défaut, nette à 150 ppp."""
    content = residence_certificate(today)
    with PDF_LOCK, pymupdf.open(stream=content, filetype="pdf") as source:
        picture = source[0].get_pixmap(dpi=dpi).tobytes("jpeg", jpg_quality=quality)
    with PDF_LOCK, pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_image(page.rect, stream=picture)
        return pdf.tobytes(deflate=True)


@dataclass
class Scenario:
    id: str
    title: str
    summary: str
    procedure_id: str
    profile: CitizenProfile
    build: Callable[[date], list[UploadedDocument]]
    expected: int = 0
    expected_statuses: dict[str, str] = field(default_factory=dict)

    def documents(self, today: Optional[date] = None) -> list[UploadedDocument]:
        return self.build(today or date.today())


def _doc(filename: str, content: bytes, assigned_to: Optional[str] = None) -> UploadedDocument:
    return UploadedDocument(filename=filename, content=content, assigned_to=assigned_to)


def _citizen(**answers: str) -> CitizenProfile:
    return CitizenProfile(last_name=NAME[0], first_name=NAME[1], id_number=ID_NUMBER,
                          answers=answers)


_MOVED = {"nationalite": "marocaine", "adresse_differente": "oui", "bien_vendu": "non"}

SCENARIOS: list[Scenario] = [
    Scenario("complet", "Dossier complet",
             "Trois pièces exigées, toutes conformes.", "DEMO_TH_TSC",
             _citizen(**{**_MOVED, "bien_vendu": "oui"}),
             lambda t: [_doc("cin.pdf", identity_card(t)),
                        _doc("certificat_residence.pdf", residence_certificate(t)),
                        _doc("contrat_vente.pdf", sale_contract(t))], 100,
             {"carte_identite": "valid", "justificatif_domicile": "valid",
              "contrat_vente": "valid"}),
    Scenario("incomplet", "Dossier incomplet",
             "Adresse différente de la CIN, mais certificat de résidence oublié.", "DEMO_TH_TSC",
             _citizen(**_MOVED), lambda t: [_doc("cin.pdf", identity_card(t))], 50,
             {"carte_identite": "valid", "justificatif_domicile": "missing"}),
    Scenario("expire", "Pièce expirée",
             "La CIN a dépassé sa date d'expiration.", "DEMO_TH_TSC", _citizen(**_MOVED),
             lambda t: [_doc("cin.pdf", identity_card(t, expired=True)),
                        _doc("certificat_residence.pdf", residence_certificate(t))], 50,
             {"carte_identite": "expired", "justificatif_domicile": "valid"}),
    Scenario("bientot", "Pièce bientôt expirée",
             "La CIN expire dans 5 jours : encore valable, mais une alerte le signale.", "DEMO_TH_TSC",
             _citizen(**_MOVED),
             lambda t: [_doc("cin.pdf", identity_card(t, days=5)),
                        _doc("certificat_residence.pdf", residence_certificate(t))], 100,
             {"carte_identite": "valid", "justificatif_domicile": "valid"}),
    Scenario("ancien", "Certificat trop ancien",
             "Certificat de 140 jours pour un maximum fictif de 90.", "DEMO_PASSEPORT",
             _citizen(),
             lambda t: [_doc("cin.pdf", identity_card(t)),
                        _doc("certificat_residence.pdf", residence_certificate(t, age=140))], 50,
             {"carte_identite": "valid", "justificatif_domicile": "expired"}),
    Scenario("illisible", "Document illisible",
             "Certificat numérisé en image : rien à lire, donc rien à valider.", "DEMO_TH_TSC",
             _citizen(**_MOVED),
             lambda t: [_doc("cin.pdf", identity_card(t)),
                        _doc("scan_certificat.pdf", scanned_certificate(t),
                             "justificatif_domicile")], 50,
             {"carte_identite": "valid", "justificatif_domicile": "unverifiable"}),
    Scenario("incoherent", "Identité incohérente",
             "Le certificat de résidence est au nom d'une autre personne.", "DEMO_TH_TSC",
             _citizen(**_MOVED),
             lambda t: [_doc("cin.pdf", identity_card(t)),
                        _doc("certificat_residence.pdf",
                             residence_certificate(t, person=OTHER, id_number="ZZ000999"))], 50,
             {"carte_identite": "valid", "justificatif_domicile": "inconsistent"}),
    Scenario("facultatif", "Pièce facultative absente",
             "Le plan du local manque, sans pénaliser le dossier.", "DEMO_AUTORISATION",
             _citizen(local="oui"),
             lambda t: [_doc("cin.pdf", identity_card(t)), _doc("bail.pdf", lease(t))], 100,
             {"carte_identite": "valid", "contrat_bail": "valid", "plan_local": "missing"}),
    Scenario("etranger", "Résident étranger",
             "La carte de séjour remplace la CIN dans la liste des pièces.", "DEMO_TH_TSC",
             CitizenProfile(last_name=FOREIGNER[0], first_name=FOREIGNER[1],
                            id_number=FOREIGN_ID,
                            answers={"nationalite": "etrangere", "residence_maroc": "oui",
                                     "bien_vendu": "non"}),
             lambda t: [_doc("carte_sejour.pdf", residence_permit(t))], 100,
             {"carte_sejour": "valid"}),
]


# Proposé seulement si la reconnaissance optique est active.
OCR_SCENARIO = Scenario(
    "scan", "Certificat numérisé",
    "Scan net du certificat de résidence, lu par reconnaissance optique.", "DEMO_TH_TSC",
    _citizen(**_MOVED),
    lambda t: [_doc("cin.pdf", identity_card(t)),
               _doc("scan_net.pdf", scanned_certificate(t, dpi=170, quality=85))], 100,
    {"carte_identite": "valid", "justificatif_domicile": "valid"})


def available_scenarios() -> list[Scenario]:
    from .engine import reads_images
    return [*SCENARIOS, OCR_SCENARIO] if reads_images() else SCENARIOS


def sample_archive(today: Optional[date] = None) -> bytes:
    """Tous les dossiers fictifs dans un ZIP : de quoi tester le dépôt sans document réel."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for scenario in [*SCENARIOS, OCR_SCENARIO]:
            for document in scenario.documents(today):
                archive.writestr(f"{scenario.id}/{document.filename}", document.content)
    return buffer.getvalue()


def write_all(folder: Path = OUTPUT, today: Optional[date] = None) -> list[Path]:
    paths = []
    for scenario in [*SCENARIOS, OCR_SCENARIO]:
        target = folder / scenario.id
        target.mkdir(parents=True, exist_ok=True)
        for document in scenario.documents(today):
            path = target / document.filename
            path.write_bytes(document.content)
            paths.append(path)
    return paths


if __name__ == "__main__":
    for created in write_all():
        print(created)
