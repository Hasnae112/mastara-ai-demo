"""Chaque procédure du catalogue, du questionnaire au résultat."""
import itertools
import json
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules.m3_verification import verify_dossier
from modules.m3_verification.catalog import FULL_CATALOG_PATH, catalog_paths, load_catalog
from modules.m3_verification.conditions import split_documents

APP = Path(__file__).with_name("m3_app.py")
pytestmark = pytest.mark.skipif(not FULL_CATALOG_PATH.is_file(), reason="catalogue absent")


def raw_procedures():
    return json.loads(catalog_paths()[0].read_text(encoding="utf-8"))["procedures"]


def test_every_combination_of_answers():
    """Recalcule les pièces attendues depuis le JSON brut, indépendamment du moteur."""
    loaded = {p.procedure_id: p for p in load_catalog().procedures if p.origin == "catalog"}
    assert len(loaded) == len(raw_procedures())
    combinations = 0
    for raw in raw_procedures():
        procedure = loaded[raw["procedure_id"]]
        names = [q["id"] for q in raw["questions"]]
        for values in itertools.product(*([None, *q["options"]] for q in raw["questions"])):
            combinations += 1
            answers = {k: v for k, v in zip(names, values) if v is not None}
            expected = {"yes": [], "no": [], "unknown": []}
            for document in raw["documents"]:
                rule = document["condition"]
                if rule is None or answers.get(rule["field"]) == rule["value"]:
                    key = "yes"
                else:
                    key = "no" if rule["field"] in answers else "unknown"
                expected[key].append(document["document_id"])
            found = [[d.document_id for d in group] for group in split_documents(procedure, answers)]
            assert found == [expected["yes"], expected["no"], expected["unknown"]]
            result = verify_dossier(procedure, {"answers": answers}, [], date(2026, 12, 19))
            mandatory = {d["document_id"] for d in raw["documents"] if d["mandatory"]}
            assert result.mandatory_total == len(mandatory & set(expected["yes"]))
            if expected["yes"] and mandatory & set(expected["yes"]):
                assert result.completeness == 0 and not result.ready
    assert combinations > len(loaded)


def _html(at) -> str:
    return " ".join(str(e.proto.body) for e in at.get("html"))


@pytest.mark.parametrize("half", [0, 1])
def test_every_procedure_in_the_interface(half):
    at = AppTest.from_file(str(APP), default_timeout=40).run()
    for raw in raw_procedures()[half::2]:
        at.session_state.m3_step = 2
        at.session_state.m3_limit = 999
        at.run()
        at.button(key=f"m3_select_catalog:{raw['procedure_id']}").click().run()
        assert not at.exception and len(at.radio) == min(1, len(raw["questions"])), raw["name"]
        assert ("en cours de validation" in _html(at)) == (raw["status"] == "draft")
        for question in raw["questions"]:  # une question à la fois
            widget = next(w for w in at.radio if w.key.endswith(question["id"]))
            assert len(widget.options) == len(question["options"])
            widget.set_value(question["options"][0]).run()
            at.button(key="m3_question_next").click().run()
        at.button(key="m3_next_4").click().run()
        at.button(key="m3_next_5").click().run()
        assert not at.exception, raw["name"]
        assert "<h1>Votre bilan</h1>" in _html(at)
        assert len(at.get("download_button")) == 2
