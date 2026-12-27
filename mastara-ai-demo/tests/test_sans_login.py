"""Parcours local sans mot de passe, sur une base temporaire."""
from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_local_spaces(monkeypatch):
    monkeypatch.setenv("MASTARA_LLM", "0")
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=90).run()

    def click(key):
        app.button(key=key).click().run()
        assert not app.exception
        assert not any(i.key == "ui_retry" for i in app.button)

    assert not app.text_input and not app.exception
    click("local_citizen")
    click("ui_nav_procedures")
    click("local_to_admin")
    assert app.session_state.ui_page == "gestion"
    app.text_input(key="ui_ready_note").set_value("Vérification sur une base temporaire")
    click("ui_ready_go")
    click("ui_sign_out")
    click("local_admin")
    for page in ("vue", "gestion", "m1", "m2", "m3"):
        click("ui_nav_" + page)
        assert app.session_state.ui_page == page
    click("ui_sign_out")
    click("local_citizen")
    click("ui_nav_procedures")
    assert any("14 démarches trouvées" in m.value for m in app.markdown)
    click("ui_nav_assistant")
    click("m3_example_0")
    assert any("Quel âge" in h.body for h in app.get("html"))
