"""Documents équivalents, vérification humaine et états de reconnaissance, sur les vraies fiches.

Les fichiers sont fabriqués par le test : aucun document administratif réel.
"""
import io
from datetime import date

import pymupdf
import pytest
from PIL import Image, ImageDraw

from backend import official
from modules.m3_verification import engine, i18n, presentation, verify_dossier
from modules.m3_verification.classifier import default_rules
from modules.m3_verification.equivalences import equivalents, is_photo
from modules.m3_verification.pdf_generator import generate_pdf_report

TODAY = date(2026, 12, 20)
PROFILE = {"last_name": "ESSAI", "first_name": "SARA"}


@pytest.fixture(autouse=True)
def with_ocr(monkeypatch, without_ocr):
    monkeypatch.setenv("MASTARA_M3_OCR", "1")


@pytest.fixture(scope="module")
def sheets():
    return {p.procedure_id: p for p in official.catalog({}).procedures}


def find(sheets, start, only=True):
    """(fiche, pièce) : première pièce dont l'intitulé commence ainsi."""
    return next((p, d) for p in sheets.values() for d in p.documents
                if d.name.replace("’", "'").startswith(start))


def pdf(title, *lines):
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((50, 70), title, fontsize=18)
        for number, line in enumerate(lines):
            page.insert_text((50, 110 + 22 * number), line, fontsize=11)
        return document.tobytes()


def portrait():
    image = Image.new("RGB", (350, 450), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((100, 80, 250, 270), fill="#C99A7B")
    draw.rectangle((70, 290, 280, 450), fill="#34506B")
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def check(sheet, document, content, name="piece.pdf", **options):
    answers = {}
    if document.condition:
        value = document.condition.value
        answers[document.condition.field] = value[0] if isinstance(value, list) else value
    result = verify_dossier(sheet, {**PROFILE, "answers": answers},
                            [{"filename": name, "content": content, **options}], TODAY)
    return result, next(d for d in result.documents if d.document_id == document.document_id)


CARD = ("CARTE NATIONALE D'IDENTITE", "Nom : ESSAI", "Prenom : SARA", "CNIE : AB123456")
PASSPORT = ("PASSEPORT", "Nom : ESSAI", "Prenom : SARA", "Nationalite : marocaine")


@pytest.mark.parametrize("lines", [CARD, PASSPORT], ids=["carte", "passeport"])
def test_identity_titles_are_accepted_as_proof_of_identity(sheets, lines):
    sheet, proof = find(sheets, "Document justifiant l'identité")
    result, found = check(sheet, proof, pdf(*lines, "Valable jusqu'au : 01/01/2030"))
    assert found.status == "valid" and result.files[0].recognition == "reconnu"
    assert any("Correspondance possible comme justificatif d'identité. Acceptation à confirmer" in c.detail for c in found.checks)


@pytest.mark.parametrize("last, status", [
    ("Valable jusqu'au : 01/01/2020", "expired"), ("Observation : aucune", "unverifiable")])
def test_an_equivalent_title_is_still_controlled(sheets, last, status):
    sheet, proof = find(sheets, "Document justifiant l'identité")
    assert check(sheet, proof, pdf(*CARD, last))[1].status == status
    other = pdf("CARTE NATIONALE D'IDENTITE", "Nom : AUTRE", "Prenom : OMAR", "Valable jusqu'au : 01/01/2030")
    assert check(sheet, proof, other)[1].status == "inconsistent"


def test_residence_certificate_is_accepted_as_proof_of_residence(sheets):
    for start in ("Document prouvant la résidence", "Justificatif de résidence"):
        sheet, proof = find(sheets, start)
        content = pdf("CERTIFICAT DE RESIDENCE", "Nom : ESSAI", "Prenom : SARA", "Delivre le : 01/12/2026")
        assert check(sheet, proof, content)[1].status == "valid", start


def test_a_bill_never_proves_identity(sheets):
    sheet, proof = find(sheets, "Document justifiant l'identité")
    result, found = check(sheet, proof, pdf("FACTURE", "Total : 300 DH"), assigned_to=proof.document_id)
    assert found.status == "unverifiable" and result.files[0].recognition == "a_verifier"


def test_a_matching_title_alone_is_never_enough(sheets):
    """Toutes les pièces des 20 fiches : une page qui ne porte que le bon titre n'est jamais conforme."""
    for sheet in sheets.values():
        for document in sheet.documents:
            content = pdf(document.name.replace("’", "'")[:70])
            alone = document.model_copy(update={"condition": None})
            one = sheet.model_copy(update={"documents": [alone], "questions": []})
            found = check(one, alone, content, assigned_to=document.document_id)[1]
            assert found.status != "valid", (sheet.name, document.name)


def test_the_file_name_is_never_used(sheets):
    sheet, proof = find(sheets, "Document justifiant l'identité")
    result, found = check(sheet, proof, pdf("Recette de cuisine", "Farine, sucre"), "carte_nationale_identite.pdf")
    assert found.status == "missing" and result.files[0].recognition == "non_reconnu"


def test_photo_needs_a_person_and_is_never_conform(sheets):
    if not engine.reads_images():
        pytest.skip("Tesseract absent")
    sheet, photo = find(sheets, "Photo d'identité")
    result, found = check(sheet, photo, portrait(), "photo.png")
    assert found.status == "missing" and result.files[0].recognition == "non_reconnu"
    result, found = check(sheet, photo, portrait(), "photo.png", assigned_to=photo.document_id)
    assert found.status == "unverifiable" and found.human_check and not found.confirmed
    assert "photo" in found.reason and result.files[0].recognition == "a_verifier"
    result, found = check(sheet, photo, portrait(), "photo.png", assigned_to=photo.document_id, confirmed=True)
    assert found.confirmed and found.status == "unverifiable" and not result.ready
    assert result.completeness == 0 and result.confirmed_count == 1


def test_only_unverifiable_documents_can_be_confirmed(sheets):
    sheet, proof = find(sheets, "Document justifiant l'identité")
    expired = pdf(*CARD, "Valable jusqu'au : 01/01/2020")
    assert not check(sheet, proof, expired, confirmed=True)[1].confirmed
    birth = pdf("ACTE DE NAISSANCE", "Nom : ESSAI", "Prenom : SARA")
    found = check(sheet, proof, birth, assigned_to=proof.document_id, confirmed=True)[1]
    assert found.status == "unverifiable" and not found.confirmed  # reconnu comme une autre pièce


def test_dossier_with_a_confirmed_photo_is_ready_under_reserve(sheets):
    if not engine.reads_images():
        pytest.skip("Tesseract absent")
    sheet, photo = find(sheets, "Photo d'identité")
    small = sheet.model_copy(update={"documents": [photo.model_copy(update={"condition": None})], "questions": [],
                                     "unconfirmed": [], "unconfirmed_groups": []})
    file = {"filename": "photo.png", "content": portrait(), "assigned_to": photo.document_id}
    waiting = verify_dossier(small, PROFILE, [file], TODAY)
    assert presentation.verdict(waiting).title == "Des pièces restent à vérifier"
    done = verify_dossier(small, PROFILE, [{**file, "confirmed": True}], TODAY)
    assert presentation.verdict(done).title.startswith("Dossier prêt, sous réserve") and not done.ready
    with pymupdf.open(stream=generate_pdf_report(done), filetype="pdf") as report:
        shown = " ".join(" ".join(page.get_text() for page in report).split())
    assert "Vérifié par vous" in shown and "hors contrôle automatique" in shown


def test_general_requirements_are_the_only_ones_with_equivalents(sheets):
    general = {d.name for p in sheets.values() for d in p.documents if equivalents(d.name)[0]}
    assert all("identité" in n or "résidence" in n for n in general) and 2 <= len(general) <= 6, general
    assert not equivalents("Carte nationale d'identité du défunt")[0]
    assert all(t in default_rules() for n in general for t in equivalents(n)[0])
    assert is_photo("Photo d’identité couleur") and not is_photo("Photocopie du passeport")


def test_new_messages_exist_in_arabic(sheets):
    sheet, proof = find(sheets, "Document justifiant l'identité")
    results = [check(sheet, proof, pdf(*CARD, "Valable jusqu'au : 01/01/2030"))[1],
               check(*find(sheets, "Plan topographique"), pdf("PLAN TOPOGRAPHIQUE"))[1]]
    i18n.set_language("ar")
    try:
        for found in results:
            for text in [found.reason, *(c.detail for c in found.checks if c.name in ("Type", "Contenu"))]:
                assert any("\u0600" <= c <= "\u06ff" for c in i18n.te(text)), text
                assert "une personne" not in i18n.te(text) and "Correspondance possible" not in i18n.te(text)
    finally:
        i18n.set_language("fr")
