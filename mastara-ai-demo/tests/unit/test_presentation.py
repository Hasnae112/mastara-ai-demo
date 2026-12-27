"""Traductions, mise en mots et branchement d'un moteur de lecture externe."""
import ast
import re
from pathlib import Path

import pytest

import modules.m3_verification as package
from modules.m3_verification import demo_data as demo
from modules.m3_verification import engine, i18n, verify_dossier
from modules.m3_verification import presentation as show
from modules.m3_verification.catalog import load_catalog

ROOT = Path(package.__file__).parent


@pytest.fixture(autouse=True)
def restore():
    yield
    i18n.set_language("fr")
    engine.register_reader(None)


def _literals(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _literals(node.body) + _literals(node.orelse)
    return []


def test_every_interface_text_has_an_arabic_version():
    texts = set()
    for path in [*ROOT.glob("*.py"), *ROOT.glob("views/*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t" and node.args:
                texts.update(_literals(node.args[0]))
    assert len(texts) > 150
    assert sorted(t for t in texts if t not in i18n.AR) == []


def test_placeholders_match_between_languages():
    for french, arabic in i18n.AR.items():
        assert sorted(re.findall(r"{\w+}", french)) == sorted(re.findall(r"{\w+}", arabic)), french


def test_engine_messages_are_translated(procedures, today):
    i18n.set_language("ar")
    for scenario in demo.SCENARIOS:
        result = verify_dossier(procedures[scenario.procedure_id], scenario.profile,
                                scenario.documents(today), today)
        texts = [*result.recommendations, *(d.reason for d in result.documents),
                 *(c.detail for d in result.documents for c in d.checks)]
        for text in texts:
            # hors noms cités entre guillemets et noms de fichiers, plus de mot français
            rest = re.sub(r"«.*?»|\(?[\w.]+\.pdf\)?", "", i18n.te(text))
            assert not re.search(r"[a-zà-ÿ]{4,}", rest), (text, rest)


def test_actions_keep_every_recommendation(procedures, today):
    for scenario in demo.SCENARIOS:
        result = verify_dossier(procedures[scenario.procedure_id], scenario.profile,
                                scenario.documents(today), today)
        actions = show.actions(result)
        assert sorted(a.text for a in actions) == sorted(result.recommendations)
        assert (show.verdict(result).tone == "success") == result.ready


def test_kinds_and_missing_fields_are_not_invented():
    for procedure in load_catalog().procedures:
        assert show.kind(procedure) in show.KINDS
        if procedure.source == "demo":
            assert procedure.fees is None and procedure.beneficiaries is None


# ------------------------------------------------------------------- moteur de lecture

class FakeOCR:
    name = "OCR de test"
    formats = ("pdf", "png")

    def read(self, content, filename):
        if content == b"panne":
            raise RuntimeError
        return {"text": "CERTIFICAT DE RÉSIDENCE\nNom et prénom : ZAHRAOUI Nadia\n"
                        "Fait à Ville-Exemple, le 01/12/2026", "pages": 1}


def test_external_reader_enables_its_formats_without_touching_the_rules(procedures, today):
    assert engine.accepted_formats() == ["pdf"]
    engine.register_reader(FakeOCR())
    assert engine.accepted_formats() == ["pdf", "png"]
    result = verify_dossier(
        procedures["DEMO_PASSEPORT"], {"last_name": "ZAHRAOUI", "first_name": "Nadia"},
        [{"filename": "cin.pdf", "content": b"panne"}, {"filename": "c.png", "content": b"image"}],
        today)
    assert {d.document_id: d.status for d in result.documents} == {
        "carte_identite": "missing", "justificatif_domicile": "valid"}


def test_failing_reader_falls_back_to_the_builtin_one(today):
    class Broken:
        name, formats = "cassé", ("pdf", "jpg")

        def read(self, content, filename):
            raise RuntimeError("modèle absent")

    engine.register_reader(Broken())
    pdf = engine.read_document(demo.identity_card(today), "cin.pdf")
    assert pdf.readable and "ZAHRAOUI" in pdf.text and pdf.warnings
    assert not engine.read_document(b"image", "cin.jpg").readable


def test_unknown_reader_module_is_ignored(monkeypatch):
    monkeypatch.setenv("MASTARA_M3_READER", "module.absent:Lecteur")
    assert engine.accepted_formats() == ["pdf"] and "ModuleNotFoundError" in engine.load_error
