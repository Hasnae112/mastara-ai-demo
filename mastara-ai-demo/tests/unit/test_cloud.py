"""Mode cloud : sans Ollama, catalogue complet ou de liens, avec les bons avertissements."""
import io
import json
import re
import threading
import zipfile
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from streamlit.testing.v1 import AppTest
from test_ui import APP, click, html, load

from modules.m3_verification import demo_data, engine, pdf_generator, settings, verify_dossier
from modules.m3_verification.ai.chatbot import Conversation, respond
from modules.m3_verification.ai.llm_provider import LocalLLM
from modules.m3_verification.ai.rag_service import catalog_index
from modules.m3_verification.ai.retriever import guess_subject_light
from modules.m3_verification.catalog import FULL_CATALOG_PATH, LINKS_CATALOG_PATH, load_catalog
from modules.m3_verification.textutils import squash

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def cloud(monkeypatch, local_mode, without_llm):
    monkeypatch.setenv("MASTARA_MODE", "cloud")
    monkeypatch.setenv("MASTARA_LLM", "1")  # même si quelqu'un active l'IA, le cloud la refuse


@pytest.fixture
def links(monkeypatch):
    """Variante sans contenu repris d'Idarati.ma."""
    monkeypatch.setenv("MASTARA_CATALOGUE", "liens")


@pytest.fixture
def app():
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    return at


def ask(*messages):
    llm, talk, reply = LocalLLM(), Conversation(), None
    for message in messages:
        reply = respond(message, talk, catalog_index(load_catalog(), llm), llm)
    return reply


# ------------------------------------------------------------------------------ modèle

def test_no_network_call_is_made_for_a_model(monkeypatch):
    llm = LocalLLM()
    for name in ("get", "post"):
        monkeypatch.setattr(llm._session, name, lambda *a, **k: pytest.fail("réseau utilisé"))
    state = llm.status(refresh=True)
    assert not state.chat and not state.embedding and "installée localement" in state.reason
    assert llm.chat([]) is None and llm.embed(["x"]) is None


@pytest.mark.parametrize("value, path, expected", [
    ("auto", "/mount/src/mastara-ai-m3", True), ("auto", "/srv/projet", False),
    ("local", "/mount/src/mastara-ai-m3", False), ("cloud", "/srv/projet", True)])
def test_mode_detection(monkeypatch, value, path, expected):
    from pathlib import PurePosixPath
    monkeypatch.setenv("MASTARA_MODE", value)
    monkeypatch.setattr(settings, "ROOT", PurePosixPath(path))
    assert settings.is_cloud() is expected


# --------------------------------------------------------------------------- catalogue

def test_the_26_procedures_are_available_online():
    catalog = load_catalog()
    assert catalog.path == FULL_CATALOG_PATH and not catalog.messages
    assert len([p for p in catalog.procedures if p.origin == "catalog"]) == 26


def test_links_variant(links):
    catalog = load_catalog()
    assert catalog.path == LINKS_CATALOG_PATH and catalog.references_only and not catalog.messages
    links = [p for p in catalog.procedures if p.reference_only]
    assert len(links) == 20
    assert all(p.source_url.startswith("https://idarati.ma/") and not p.documents for p in links)


def test_links_variant_contains_no_copied_text():
    """Aucun intitulé de pièce ni description du catalogue complet ne doit y figurer."""
    if not FULL_CATALOG_PATH.is_file():
        pytest.skip("catalogue complet absent : rien à comparer")
    public = LINKS_CATALOG_PATH.read_text(encoding="utf-8")
    full = json.loads(FULL_CATALOG_PATH.read_text(encoding="utf-8"))["procedures"]
    texts = [x for p in full if p["source"] == "idarati"
             for x in [p["description"], *(d["name"] for d in p["documents"])]]
    assert texts and not [x for x in texts if len(x) > 30 and x in public]


# --------------------------------------------------------------------------- assistant

@pytest.mark.parametrize("variant", ["complet", "liens"])
@pytest.mark.parametrize("messages, words", [
    (["Je souhaite faire un passeport pour mon fils.", "10 ans", "En France"], "moins de 12 ans"),
    (["Bghit ndir passeport l weldi.", "14 3am", "f franca"], "12 à 18 ans"),
    (["Quels sont les documents nécessaires pour construire ?"], "Permis de construire"),
    (["J'habite en France et je souhaite renouveler ma CIN."], "carte nationale"),
    (["أريد الحصول على رخصة البناء"], "Permis de construire"),
    (["J'ai perdu mon livret de famille", "Au Maroc"], "uplicata")])
def test_assistant_finds_the_sheet(messages, words, variant, monkeypatch):
    monkeypatch.setenv("MASTARA_CATALOGUE", variant)
    reply = ask(*messages)
    assert words in reply.suggestions[0].name and not reply.generated
    assert reply.suggestions[0].url.startswith("https://idarati.ma/")


@pytest.mark.parametrize("text", ["permis de conduire", "recette de tajine", "bghit nchri tomobil",
                                  "كيف أحصل على رخصة السياقة؟", "Comment créer une entreprise ?"])
def test_unknown_request_is_not_invented(text):
    reply = ask(text)
    assert reply.kind == "not_found" and not reply.suggestions


def test_light_search_is_a_question_not_an_answer():
    assert guess_subject_light("agrandir mon logement") == "construire"
    reply = ask("agrandir mon logement")
    assert reply.kind == "question" and "permis de construire" in reply.text


def test_facts_come_from_the_sheet_or_are_declared_missing(monkeypatch):
    reply = ask("Je veux un permis de construire", "quel délai ?")
    assert "60 jours" in reply.text
    monkeypatch.setenv("MASTARA_CATALOGUE", "liens")
    reply = ask("Je veux un permis de construire", "combien ça coûte ?")
    assert "n'est pas disponible" in reply.text


# --------------------------------------------------------------------------- interface

def test_warning_on_every_page(app):
    for key in ("m3_start", "m3_nav_assistant", "m3_nav_help", "m3_foot_privacy", "m3_nav_home"):
        assert "Ne déposez aucun document personnel réel" in html(app)
        click(app, key)


def test_no_sentence_claims_a_personal_computer(app):
    pages = []
    for key in ("m3_nav_home", "m3_start", "m3_nav_assistant", "m3_foot_about", "m3_foot_privacy"):
        click(app, key)
        pages.append(html(app) + " ".join(str(m.value) for m in app.markdown))
    assert not re.search(r"sur ce poste|sur cet ordinateur|sur l.ordinateur qui", " ".join(pages))
    assert "États-Unis" in pages[-1]


def test_assistant_page_is_honest(app):
    click(app, "m3_path_guided_go")
    page = html(app)
    assert "Sans modèle génératif" in page and "IA locale active" not in page
    app.chat_input(key="m3_chat_input").set_value("Quels documents pour construire ?").run()
    assert not app.exception and "Réponse construite à partir de la fiche" in html(app)
    assert not [b for b in app.button if b.key.startswith("m3_explain")]


def test_examples_are_visible_and_links_open_the_source(links, app):
    click(app, "m3_start")
    assert app.button(key="m3_select_demo:DEMO_TH_TSC")
    assert "Attestation de non-imposition locale" in html(app)
    app.text_input(key="m3_search").set_value("construire").run()
    assert not app.exception and app.get("link_button")


def test_real_procedure_from_search_to_result(app):
    click(app, "m3_start")
    app.text_input(key="m3_search").set_value("démolition").run()
    key = next(b.key for b in app.button if b.key.startswith("m3_select_catalog:IDR_"))
    click(app, key)
    while app.session_state.m3_step == 3 and app.radio:
        click(app, "m3_question_skip")
    click(app, "m3_next_4")
    click(app, "m3_next_5")
    assert "Votre bilan" in html(app) and len(app.get("download_button")) == 2


def test_upload_requires_a_commitment(app):
    load(app, "incomplet")
    assert not app.file_uploader[0].proto.label.startswith("Glissez")
    app.checkbox(key="m3_fictional_only").check().run()
    assert app.file_uploader[0].proto.label.startswith("Glissez")


@pytest.mark.parametrize("scenario", ["complet", "bientot", "incoherent"])
def test_full_verification_and_downloads(app, scenario):
    load(app, scenario)
    click(app, "m3_next_5")
    assert "Règle appliquée" in html(app) and len(app.get("download_button")) == 2


# -------------------------------------------------------------------------- ressources

def test_limits_protect_the_shared_server():
    assert engine.max_megabytes() <= 5 and settings.max_files() <= 8


def test_fictional_archive():
    with zipfile.ZipFile(io.BytesIO(demo_data.sample_archive())) as archive:
        names = archive.namelist()
        assert len(names) >= 15 and all(n.endswith(".pdf") for n in names)
        assert archive.read(names[0]).startswith(b"%PDF")


def test_sessions_are_separate():
    first = AppTest.from_file(str(APP), default_timeout=60).run()
    second = AppTest.from_file(str(APP), default_timeout=60).run()
    load(first, "complet")
    second.run()
    assert first.session_state.m3_files and second.session_state.m3_files == []
    assert first.session_state.m3_chat is not second.session_state.m3_chat


def test_simultaneous_readings():
    """PyMuPDF ne supporte pas les appels simultanés : le verrou doit les mettre en file."""
    today, errors = date.today(), []
    procedure = next(p for p in load_catalog().procedures if p.procedure_id == "DEMO_TH_TSC")

    def work():
        try:
            for _ in range(3):
                card = demo_data.identity_card(today)
                result = verify_dossier(procedure, {"nationalite": "marocaine", "bien_vendu": "non",
                                                    "adresse_differente": "non"},
                                        [{"filename": "c.pdf", "content": card}], today)
                assert result.completeness == 100
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))
    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []


# -------------------------------------------------------------------------- portabilité

def _forget_fonts():
    """ReportLab garde la première police enregistrée sous un nom, même entre deux tests."""
    from reportlab.pdfbase import pdfmetrics
    pdf_generator._fonts.cache_clear()
    for name in ("M3", "M3-Bold"):
        pdfmetrics._fonts.pop(name, None)


def test_documents_and_report_without_windows_fonts(monkeypatch):
    """Sous Linux, seule la police fournie est disponible ; l'arabe doit rester lisible."""
    bundled = settings.FONTS / "DejaVuSans.ttf"
    monkeypatch.setattr(demo_data, "ARABIC_FONT", bundled)
    monkeypatch.setattr(pdf_generator, "_FONT_CANDIDATES", pdf_generator._FONT_CANDIDATES[-1:])
    _forget_fonts()
    try:
        assert pdf_generator._fonts()[0] == "M3"
        today = date.today()
        card = demo_data.identity_card(today)
        assert squash("البطاقة الوطنية للتعريف") in squash(engine.read_document(card, "c.pdf").text)
        procedure = next(p for p in load_catalog().procedures if p.procedure_id == "DEMO_TH_TSC")
        result = verify_dossier(procedure, {"nationalite": "marocaine"},
                                [{"filename": "c.pdf", "content": card}], today)
        report = pdf_generator.generate_pdf_report(result)
        with pymupdf.open(stream=report, filetype="pdf") as pdf:
            fonts = {font[3] for page in pdf for font in page.get_fonts()}
        assert any("DejaVu" in name for name in fonts)
    finally:
        _forget_fonts()


def test_code_has_no_private_path():
    bad = re.compile(r"[A-Z]:[/\\\\]+(?:Users|MASTARA)|01-CLAUDE|02-CODEX|MASTARA-AI-" "LLM", re.I)
    skipped = {".venv", ".git", "ai_index", "__pycache__", ".pytest_cache"}
    found = []
    for path in ROOT.rglob("*"):
        if path.is_file() and not skipped & set(path.parts) and path.suffix in (
                ".py", ".json", ".md", ".toml", ".txt", ".ps1", ".yml", ".sh", ".example"):
            if path.name not in (Path(__file__).name, "check_release.py") and bad.search(path.read_text(encoding="utf-8")):
                found.append(str(path.relative_to(ROOT)))
    assert found == []
