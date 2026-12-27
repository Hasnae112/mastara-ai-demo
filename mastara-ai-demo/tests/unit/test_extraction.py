"""Lecture des PDF, classification, dates et identités."""
from datetime import date
from pathlib import Path

import pymupdf
import pytest

from modules.m3_verification import demo_data
from modules.m3_verification.classifier import classify
from modules.m3_verification.extractor import extract_dates, extract_fields, read_pdf
from modules.m3_verification.validator import same_name

ROOT = Path(__file__).resolve().parents[2]


def test_synthetic_documents_are_marked_and_classified(today):
    samples = {
        "carte_identite": demo_data.identity_card(today),
        "carte_sejour": demo_data.residence_permit(today),
        "justificatif_domicile": demo_data.residence_certificate(today),
        "contrat_vente": demo_data.sale_contract(today),
        "contrat_bail": demo_data.lease(today)}
    for expected, content in samples.items():
        pdf = read_pdf(content)
        assert demo_data.MARK in pdf.text and pdf.fictional
        assert classify(pdf).doc_type == expected


def test_certificate_fields(today):
    fields, notes = extract_fields(read_pdf(demo_data.residence_certificate(today)).text,
                                   "justificatif_domicile")
    assert fields.person_name == "ZAHRAOUI Nadia"
    assert fields.id_number == "ZZ000123"
    assert fields.issue_date == date(2026, 11, 29)
    assert notes == []


def test_sale_contract_uses_the_seller_identity(today):
    fields, _ = extract_fields(read_pdf(demo_data.sale_contract(today)).text, "contrat_vente")
    assert fields.person_name == "ZAHRAOUI Nadia" and fields.id_number == "ZZ000123"


def test_word_of_another_document_does_not_change_the_type():
    """Un certificat cite la CIN ; une lettre quelconque ne devient pas une CIN."""
    letter = demo_data.make_pdf("LETTRE DE MOTIVATION", [
        ("Objet", "Candidature"), ("Pièce jointe", "copie de ma carte nationale d'identité")])
    assert classify(read_pdf(letter)).doc_type is None


@pytest.mark.parametrize("content, fragment", [
    (b"", "vide"), (b"bonjour", "pas un PDF"), (b"%PDF-1.7 donnees cassees", "endommagé"),
])
def test_unreadable_files_are_explained(content, fragment):
    pdf = read_pdf(content)
    assert not pdf.readable and fragment in pdf.error


def test_scan_and_password_are_unreadable(today):
    assert "scan" in read_pdf(demo_data.scanned_certificate(today)).error
    with pymupdf.open(stream=demo_data.identity_card(today)) as pdf:
        locked = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    assert "mot de passe" in read_pdf(locked).error


@pytest.mark.parametrize("text, kind, expected", [
    ("Valable jusqu'au 05/03/2030", "expiry", date(2030, 3, 5)),
    ("Date d'expiration : 2030-03-05", "expiry", date(2030, 3, 5)),
    ("Fait à Rabat, le 1er février 2026", "issue", date(2026, 2, 1)),
    ("Née le 14.05.1992", "birth", date(1992, 5, 14)),
    ("صالحة إلى غاية ٠٥/٠٣/٢٠٣٠", "expiry", date(2030, 3, 5)),
    ("حرر بالرباط في 12 نونبر 2026", "issue", date(2026, 11, 12)),
])
def test_dates(text, kind, expected):
    assert extract_dates(text)[0] == {kind: expected}


@pytest.mark.parametrize("text", [
    "Référence 12/13/2026", "Le 31/02/2026 expire le", "Réunion du 12/05/2026",
    "Date de délivrance : Date d'expiration : 01/01/2020",
])
def test_ambiguous_or_invalid_dates_are_not_guessed(text):
    assert extract_dates(text)[0] == {}


def test_conflicting_dates_are_reported():
    dates, notes = extract_dates("Expire le 01/01/2030\nDate d'expiration : 01/01/2031")
    assert dates == {} and "différentes" in notes[0]


@pytest.mark.parametrize("a, b, expected", [
    ("ZAHRAOUI Nadia", "Nadia Zahraoui", True), ("EL AMRANI Sara", "Elamrani Sara", True),
    ("BENALI Réda", "benali reda", True), ("ZAHRAOUI Nadia", "ZAHRAOUI Salim", False),
    ("ZAHRAOUI Nadia", "نادية الزهراوي", None),
])
def test_name_comparison(a, b, expected):
    assert same_name(a, b) is expected


@pytest.mark.skipif(not demo_data.ARABIC_FONT.is_file(), reason="police arabe absente")
def test_arabic_certificate():
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_htmlbox(
            page.rect + (40, 40, -40, -40),
            '<h1 dir="rtl">شهادة السكنى</h1><p dir="rtl">الاسم الكامل: نادية الزهراوي</p>'
            '<p dir="rtl">حرر بالرباط في 12 نونبر 2026</p>',
            css=f"@font-face{{font-family:ar;src:url({demo_data.ARABIC_FONT.name});}}"
                "*{font-family:ar} h1{font-size:24px} p{font-size:14px}",
            archive=pymupdf.Archive(str(demo_data.ARABIC_FONT.parent)))
        content = pdf.tobytes()
    read = read_pdf(content)
    assert classify(read).doc_type == "justificatif_domicile"
    fields, _ = extract_fields(read.text)
    assert fields.person_name == "نادية الزهراوي"
    assert fields.issue_date == date(2026, 11, 12)


def test_reference_form_is_a_form_not_the_documents_it_lists():
    paths = list(ROOT.glob("*DOCUMENTATION*/administratif_arabe.pdf"))
    if not paths:
        pytest.skip("administratif_arabe.pdf absent")
    pdf = read_pdf(paths[0].read_bytes())
    assert pdf.readable and "contrat de vente" in pdf.text
    assert classify(pdf).doc_type == "formulaire"
    assert extract_fields(pdf.text)[0].person_name is None  # formulaire vierge
