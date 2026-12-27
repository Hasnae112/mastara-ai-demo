"""Navigation de l'interface, exécutée par le moteur de test de Streamlit."""
import json
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules.m3_verification.demo_data import SCENARIOS, identity_card, residence_certificate

APP = Path(__file__).with_name("m3_app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(tmp_path / "absent.json"))
    at = AppTest.from_file(str(APP), default_timeout=40).run()
    assert not at.exception
    return at


def html(at) -> str:
    return " ".join(str(element.proto.body) for element in at.get("html"))


def click(at, key):
    at.button(key=key).click().run()
    assert not at.exception
    return at


def load(at, scenario_id):
    at.selectbox(key="m3_scenario_choice").select(scenario_id).run()
    return click(at, "m3_load_demo")


def answer(at, suffix, value):
    radio(at, suffix).set_value(value).run()
    return click(at, "m3_question_next")


def radio(at, suffix):
    return next(r for r in at.radio if r.key.endswith(suffix))


def test_full_path_without_documents(app):
    assert "Préparez votre dossier en toute confiance" in html(app)
    click(app, "m3_start")
    click(app, "m3_select_demo:DEMO_TH_TSC")
    assert len(app.radio) == 1 and "Question 1 sur 2" in html(app)
    answer(app, "nationalite", "marocaine")  # la question sur l'adresse apparaît
    assert "Question 2 sur 3" in html(app)
    answer(app, "adresse_differente", "oui")
    answer(app, "bien_vendu", "non")
    assert not app.radio and "Vos réponses" in [s.value for s in app.subheader]
    click(app, "m3_next_4")
    click(app, "m3_next_5")
    assert "Votre dossier doit être corrigé" in html(app) and "0 %" in html(app)
    click(app, "m3_fix")
    assert app.session_state.m3_step == 4
    click(app, "m3_back_3")
    click(app, "m3_edit_nationalite")
    assert radio(app, "nationalite").value == "marocaine"  # réponses conservées
    answer(app, "nationalite", "etrangere")  # une nouvelle question devient nécessaire
    assert "Résidez-vous au Maroc" in html(app)


def test_unknown_answer_keeps_documents_to_clarify(app):
    click(app, "m3_start")
    click(app, "m3_select_demo:DEMO_TH_TSC")
    click(app, "m3_question_skip")
    answer(app, "bien_vendu", "non")
    assert "Sans réponse" in html(app)
    click(app, "m3_next_4")
    click(app, "m3_next_5")
    assert "Votre situation reste à préciser" in html(app)


def test_previous_question_then_change_of_procedure(app):
    click(app, "m3_start")
    click(app, "m3_select_demo:DEMO_TH_TSC")
    answer(app, "nationalite", "marocaine")
    click(app, "m3_question_back")
    assert radio(app, "nationalite").value == "marocaine"
    click(app, "m3_question_back")
    assert app.session_state.m3_step == 2
    click(app, "m3_select_demo:DEMO_AUTORISATION")
    assert app.session_state.m3_answers.get("nationalite") is None and "locataire" in html(app)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_every_demo_scenario_reaches_its_result(app, scenario):
    load(app, scenario.id)
    assert "Identités et documents fictifs" in html(app)
    click(app, "m3_next_5")
    assert f"{scenario.expected} %" in html(app)
    assert len(app.get("download_button")) == 2
    click(app, "m3_new")
    assert app.session_state.m3_step == 2 and app.session_state.m3_files == []


def test_delete_and_reassign_a_file(app):
    load(app, "complet")
    file_id = app.session_state.m3_files[1]["id"]
    app.selectbox(key=f"m3_type_{file_id}").select("autre").run()
    click(app, f"m3_delete_{app.session_state.m3_files[0]['id']}")
    assert len(app.session_state.m3_files) == 2
    click(app, "m3_next_5")
    assert "33 %" in html(app)


def test_search(app):
    click(app, "m3_start")
    app.text_input(key="m3_search").set_value("PASSEPORT").run()
    assert "Demande de passeport" in html(app) and "Attestation de non" not in html(app)
    app.text_input(key="m3_search").set_value("introuvable").run()
    assert "Aucune démarche ne correspond" in html(app)
    click(app, "m3_reset")
    assert "Attestation de non" in html(app)


def test_filenames_cannot_inject_html(app):
    load(app, "incomplet")
    app.session_state.m3_files[0]["filename"] = "<script>x</script>.pdf"
    app.run()
    assert "<script>x" not in html(app)
    click(app, "m3_next_5")
    assert "<script>x" not in html(app)


def test_upload_then_replace(app):
    today = date.today()
    load(app, "incomplet")
    app.file_uploader[0].upload(
        "depot.pdf", identity_card(today, expired=True), "application/pdf").run()
    assert not app.exception
    files = app.session_state.m3_files
    assert [f["filename"] for f in files] == ["cin.pdf", "depot.pdf"]
    app.file_uploader(key=f"m3_replace_{files[1]['id']}").upload(
        "certificat.pdf", residence_certificate(today), "application/pdf").run()
    assert not app.exception
    assert [f["filename"] for f in app.session_state.m3_files] == ["cin.pdf", "certificat.pdf"]
    click(app, "m3_next_5")
    assert "Votre dossier est complet" in html(app)


def test_embedded_in_another_application():
    def host():
        import streamlit as st
        from modules.m3_verification import render_m3_page
        st.title("Application commune")
        render_m3_page(embedded=True)

    at = AppTest.from_function(host, default_timeout=40).run()
    assert not at.exception
    keys = {b.key for b in at.button}
    assert not any(k.startswith(("m3_nav_", "m3_foot_")) for k in keys)
    assert at.button(key="m3_start")


def test_catalog_update_appears_in_an_open_session(app, tmp_path):
    """Le catalogue est complété puis modifié : une simple actualisation suffit."""
    click(app, "m3_start")
    assert "Procédure neuve" not in html(app)
    path = tmp_path / "absent.json"  # chemin défini par la fixture `app`
    item = {"procedure_id": "N1", "name": "Procédure neuve", "source": "demo", "questions": [
        {"id": "age", "label": "Êtes-vous majeur ?", "options": ["oui", "non"]}], "documents": [
        {"document_id": "CIN", "name": "Carte nationale", "mandatory": True, "validity_days": None,
         "condition": {"field": "age", "operator": "eq", "value": "oui"}}]}
    path.write_text(json.dumps({"procedures": [item]}), encoding="utf-8")
    app.run()
    assert "Procédure neuve" in html(app) and "à confirmer" not in html(app)
    click(app, "m3_detail_catalog:N1")
    assert "Demandée si vous répondez « Oui » à : Êtes-vous majeur ?" in html(app)
    click(app, "m3_detail_back")
    path.write_text(json.dumps({"procedures": [
        item, {**item, "procedure_id": "N2", "name": "Procédure suivante"}]}), encoding="utf-8")
    app.run()
    assert "Procédure suivante" in html(app)
    click(app, "m3_select_catalog:N2")
    answer(app, "age", "oui")
    assert "Carte nationale" in html(app)


# ---------------------------------------------------------- navigation, langues, design

def test_header_footer_and_information_pages(app):
    for page in ("about", "help", "privacy", "sources", "limits"):
        click(app, f"m3_foot_{page}")
        assert app.session_state.m3_page == page and "m3-page-title" in html(app)
    click(app, "m3_nav_dossier")  # aucun dossier en cours : le catalogue
    assert app.session_state.m3_step == 2 and app.session_state.m3_page is None
    click(app, "m3_select_demo:DEMO_TH_TSC")
    click(app, "m3_nav_help")
    click(app, "m3_nav_dossier")  # reprend le dossier là où il en était
    assert app.session_state.m3_step == 3


def test_arabic_interface_is_rtl_and_keeps_administrative_texts(app):
    # AppTest relit les listes déroulantes hors session, donc en français : on passe en arabe
    # sur une page qui n'en contient pas, et l'accueil est vérifié en dernier.
    load(app, "incoherent")
    click(app, "m3_next_5")
    click(app, "m3_lang_toggle")
    assert "direction: rtl" in html(app) and "ملفك يحتاج إلى تصحيح" in html(app)
    assert "الاسم المقروء" in html(app)
    assert "Copie de la carte nationale d" in html(app)  # contenu administratif d'origine
    assert len(app.get("download_button")) == 2
    click(app, "m3_lang_toggle")
    assert "Votre dossier doit être corrigé" in html(app) and "direction: rtl" not in html(app)
    click(app, "m3_lang_toggle")
    click(app, "m3_nav_home")
    assert "حضّر ملفك الإداري بكل ثقة" in html(app)


def test_stylesheet_survives_the_html_filter(app):
    """st.html supprime une feuille de style qui contient « < »."""
    style = next(e.proto.body for e in app.get("html") if e.proto.body.startswith("<style>"))
    assert "<" not in style.removeprefix("<style>").removesuffix("</style>")


def test_only_supported_formats_are_announced(app):
    load(app, "incomplet")
    assert "PDF, 15 Mo" in html(app)
    assert "JPG" not in html(app) and "PNG" not in html(app)


def test_undetermined_requirement_never_gives_a_final_verdict(app, tmp_path, monkeypatch):
    """100 % sur les pièces contrôlées, mais une pièce ambiguë : taux provisoire, pas « complet »."""
    url = "https://exemple.test/fiche"
    monkeypatch.setenv("MASTARA_M3_CATALOG", str(tmp_path / "procedures.json"))
    (tmp_path / "procedures.json").write_text(json.dumps({"procedures": [{
        "procedure_id": "A", "name": "Fiche ambiguë", "source": "idarati", "source_url": url,
        "documents": [{"document_id": "CIN", "name": "Carte nationale", "mandatory": True}]}]}),
        encoding="utf-8")
    (tmp_path / "metadata.json").write_text(json.dumps({"records": [{
        "procedure_id": "A", "documents": [
            {"document_id": "CIN", "name": "Carte nationale", "review": False},
            {"document_id": "x", "name": "Plan du bâtiment, indiquant son…", "review": True,
             "original_condition": "Plan du bâtiment, indiquant son orientation et…"},
            {"document_id": "y", "name": "Reçu de paiement", "review": True}]}]}), encoding="utf-8")
    click(app, "m3_start")
    click(app, "m3_select_catalog:A")
    click(app, "m3_next_4")
    app.file_uploader[0].upload("cin.pdf", identity_card(date.today()), "application/pdf").run()
    click(app, "m3_next_5")
    page = html(app)
    assert "100 %" in page and "provisoire" in page
    assert "Votre dossier est complet" not in page and "liste à confirmer" in page
    assert page.count("La source officielle cite aussi ces pièces") == 1  # une seule explication
    assert "<b dir=\"auto\">Plan du bâtiment\u00a0*</b>" in page
    assert "Plan du bâtiment, indiquant son orientation et…" in page  # énoncé consultable
    assert any(e.label == "Pièces à confirmer (2)" for e in app.expander)
    assert any(link.proto.url == url for link in app.get("link_button"))
