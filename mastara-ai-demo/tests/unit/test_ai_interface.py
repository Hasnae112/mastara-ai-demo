"""Interface de l'assistant et du diagnostic, sans modèle (cas « Ollama arrêté »)."""
import pytest
from streamlit.testing.v1 import AppTest
from test_ui import APP, click, html, load

from modules.m3_verification.catalog import load_catalog


@pytest.fixture
def app():
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    return at


def ask(at, text):
    at.chat_input(key="m3_chat_input").set_value(text).run()
    assert not at.exception
    return at


def press(at, label):
    button = next(b for b in at.button if b.label == label)
    button.click().run()
    assert not at.exception
    return at


def test_home_offers_two_paths(app):
    page = html(app)
    assert "Je connais ma démarche" in page and "Laissez-vous guider par l'IA" in page.replace("&#x27;", "'")
    click(app, "m3_path_manual_go")
    assert app.session_state.m3_step == 2
    click(app, "m3_nav_assistant")
    assert app.session_state.m3_page == "assistant"


def test_conversation_leads_to_the_questionnaire(app):
    if load_catalog().references_only:
        pytest.skip("catalogue complet absent")
    click(app, "m3_path_guided_go")
    assert "Assistant génératif indisponible" in html(app)  # dit clairement, rien n'est simulé
    ask(app, "J'habite en France et je souhaite renouveler ma CIN.")
    page = html(app)
    assert "Renouvellement de la carte nationale" in page and "idarati.ma" in page
    assert "sans IA générative" in page
    start = next(b for b in app.button if b.key.startswith("m3_chat_start_"))
    click(app, start.key)
    assert app.session_state.m3_step == 3 and app.session_state.m3_page is None


def test_choices_new_conversation_and_return_to_catalog(app):
    click(app, "m3_path_guided_go")
    ask(app, "Je souhaite faire un passeport pour mon fils.")
    press(app, "Moins de 12 ans")
    press(app, "À l'étranger")
    assert "moins de 12 ans" in html(app)
    click(app, "m3_chat_new")
    assert not app.session_state.m3_chat["messages"]
    click(app, "m3_chat_catalog")
    assert app.session_state.m3_step == 2


def test_arabic_bubble_is_right_to_left(app):
    click(app, "m3_path_guided_go")
    ask(app, "أريد الحصول على رخصة البناء")
    assert 'class="m3-bubble" dir="rtl"' in html(app)


def test_hostile_message_is_escaped(app):
    click(app, "m3_path_guided_go")
    ask(app, "<script>alert(1)</script> passeport")
    assert "<script>alert" not in html(app)


def test_results_show_alert_explanation_and_comparison(app):
    load(app, "bientot")
    click(app, "m3_next_5")
    page = html(app)
    assert "dans 5 jours" in page and "Expiration imminente" in page
    assert "Règle appliquée" in page and "Document détecté" in page
    assert "Valeurs comparées" in page


def test_citizen_correction_is_marked(app):
    load(app, "complet")
    field = next(i for i in app.text_input if i.key.endswith("_expiry_date"))
    field.set_value("01/01/2020")
    press(app, "Enregistrer mes corrections")
    assert "corrigée par vous" in html(app)


def test_erase_session(app):
    load(app, "complet")
    app.session_state.m3_chat["messages"].append({"role": "user", "text": "passeport"})
    click(app, "m3_foot_privacy")
    click(app, "m3_erase")
    assert app.session_state.m3_files == [] and app.session_state.m3_chat["messages"] == []
    assert app.session_state.m3_step == 1


def test_assistant_in_arabic(app):
    click(app, "m3_path_guided_go")
    click(app, "m3_lang_toggle")
    assert "المساعد التوليدي غير متوفر" in html(app)
    ask(app, "أريد الحصول على رخصة البناء")
    assert "المصدر" in html(app)
