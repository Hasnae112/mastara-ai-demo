"""Questionnaire dynamique : quelles pièces s'appliquent à la situation du citoyen ?

Logique à trois valeurs : True, False, ou None quand la réponse manque ou que la
règle n'est pas interprétable. None n'est jamais converti silencieusement.
"""
from __future__ import annotations

from typing import Any, Optional

from .models import (M3Condition, M3Document, M3Notice, M3Procedure, M3Question,
                     UnconfirmedGroup, UnconfirmedItem)
from .textutils import squash

_OPERATORS = {
    "eq": "eq", "equals": "eq", "equal": "eq", "==": "eq", "=": "eq",
    "ne": "ne", "neq": "ne", "not_equals": "ne", "!=": "ne", "different_from": "ne",
    "in": "in", "not_in": "not_in",
    "gt": "gt", ">": "gt", "gte": "gte", ">=": "gte",
    "lt": "lt", "<": "lt", "lte": "lte", "<=": "lte",
}


def _norm(value: Any) -> str:
    if isinstance(value, bool):
        return "oui" if value else "non"
    text = squash(str(value))
    return {"true": "oui", "yes": "oui", "false": "non", "no": "non"}.get(text, text)


def _compare(operator: str, answer: Any, expected: Any) -> Optional[bool]:
    op = _OPERATORS.get(squash(operator))
    if op in ("eq", "ne"):
        return (_norm(answer) == _norm(expected)) == (op == "eq")
    if op in ("in", "not_in"):
        if not isinstance(expected, (list, tuple, set)):
            expected = str(expected).split(",")
        return (_norm(answer) in {_norm(v) for v in expected}) == (op == "in")
    if op:
        try:
            a, b = float(str(answer).replace(",", ".")), float(str(expected).replace(",", "."))
        except ValueError:
            return None
        return {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[op]
    return None


def evaluate(condition: Optional[M3Condition], answers: dict[str, Any],
             procedure: M3Procedure, _depth: int = 0) -> Optional[bool]:
    if condition is None:
        return True
    question = next((q for q in procedure.questions if q.id == condition.field), None)
    if question and question.show_if:
        if _depth > 10:  # questions qui se conditionnent en boucle
            return None
        visible = evaluate(question.show_if, answers, procedure, _depth + 1)
        if visible is not True:  # question sans objet -> condition non remplie
            return visible
    answer = answers.get(condition.field)
    if answer is None or str(answer).strip() == "":
        return None
    return _compare(condition.operator, answer, condition.value)


def visible_questions(procedure: M3Procedure, answers: dict[str, Any]) -> list[M3Question]:
    return [q for q in procedure.questions
            if evaluate(q.show_if, answers, procedure) is True]


def split_documents(
    procedure: M3Procedure, answers: dict[str, Any]
) -> tuple[list[M3Document], list[M3Document], list[M3Document]]:
    """Renvoie (applicables, non applicables, à clarifier)."""
    buckets: dict[Optional[bool], list[M3Document]] = {True: [], False: [], None: []}
    for document in procedure.documents:
        buckets[evaluate(document.condition, answers, procedure)].append(document)
    return buckets[True], buckets[False], buckets[None]


def relevant_unconfirmed(procedure: M3Procedure,
                         answers: dict[str, Any]) -> list[UnconfirmedGroup]:
    """Pièces ambiguës à montrer, sans celles d'un cas que les réponses excluent.

    N'influence pas le verdict : il reste bloqué tant que la procédure en contient.
    """
    groups = procedure.unconfirmed_groups
    if not groups and procedure.unconfirmed:
        groups = [UnconfirmedGroup(
            items=[UnconfirmedItem(name=name) for name in procedure.unconfirmed])]
    return [g for g in groups if evaluate(g.condition, answers, procedure) is not False] or groups


def active_notices(procedure: M3Procedure, answers: dict[str, Any]) -> list[M3Notice]:
    return [n for n in procedure.notices
            if evaluate(n.condition, answers, procedure) is True]
