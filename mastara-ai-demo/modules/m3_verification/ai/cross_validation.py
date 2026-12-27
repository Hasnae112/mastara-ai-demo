"""Vérification croisée : les documents d'une même personne se contredisent-ils ?

Une ressemblance n'est jamais une preuve d'identité. Une variation d'orthographe ou une
transcription arabe/français plausible n'entraîne ni rejet ni validation : elle est
signalée et reste à confirmer, sauf si un numéro d'identité identique la corrobore.
"""
from __future__ import annotations

import re
from datetime import date
from difflib import SequenceMatcher
from typing import Literal, Optional

from ..models import CrossCheck, ExtractedFields
from ..textutils import is_arabic, squash

NameMatch = Literal["same", "variation", "different", "incomparable"]

_PARTICLES = {"el", "al", "ben", "ibn", "bint", "ait", "ould"}


def _tokens(name: str) -> list[str]:
    return squash(name).replace("-", " ").replace("'", " ").split()


def _joined(tokens: list[str]) -> set[str]:
    """Rotations du nom sans espaces : « El Amrani » = « Elamrani »."""
    return {"".join(tokens[i:] + tokens[:i]) for i in range(len(tokens))}


# ------------------------------------------------------------ transcription arabe / français

_ARABIC = {"ب": "b", "ت": "t", "ث": "t", "ج": "j", "ح": "h", "خ": "k", "د": "d", "ذ": "d", "ر": "r",
           "ز": "z", "س": "s", "ش": "s", "ص": "s", "ض": "d", "ط": "t", "ظ": "d", "غ": "j", "ف": "f",
           "ق": "k", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "ڭ": "j", "گ": "j", "پ": "b"}
_LATIN = [("kh", "k"), ("ch", "s"), ("sh", "s"), ("gh", "j"), ("th", "t"), ("dh", "d"), ("ph", "f"),
          ("ss", "s"), ("c", "k"), ("q", "k"), ("g", "j"), ("v", "f"), ("p", "b"), ("x", "ks")]


def _skeleton(token: str) -> str:
    """Consonnes seules, dans un alphabet commun ; les voyelles ne se transcrivent pas de façon fiable."""
    if is_arabic(token):
        token = re.sub(r"^ال", "", token)
        token = re.sub(r"ه$", "", token)  # ة finale, devenue « ه » après normalisation
        letters = "".join(_ARABIC.get(c, "") for c in token)
    else:
        for source, target in _LATIN:
            token = token.replace(source, target)
        letters = re.sub(r"[^bdfhjklmnrstz]", "", token)
        letters = re.sub(r"(?<=.)h$", "", letters)
    return re.sub(r"(.)\1+", r"\1", letters)


def _same_transcription(a: list[str], b: list[str]) -> bool:
    def skeletons(tokens: list[str]) -> str:
        kept = [t for t in tokens if t not in _PARTICLES and t not in ("بن", "ايت")]
        return "".join(sorted(filter(None, (_skeleton(t) for t in kept))))
    left, right = skeletons(a), skeletons(b)
    return len(left) >= 3 and left == right


# ------------------------------------------------------------------------------- noms

def _close(a: str, b: str) -> bool:
    return a == b or (a[0] == b[0] and abs(len(a) - len(b)) <= 2
                      and SequenceMatcher(None, a, b).ratio() >= .72)


def _is_variation(a: list[str], b: list[str]) -> bool:
    """Mêmes mots à une lettre près : « Mohamed » / « Mohammed », « Amrani » / « Amrany »."""
    if max(SequenceMatcher(None, x, y).ratio() for x in _joined(a) for y in _joined(b)) >= .9:
        return True
    small, large = sorted((a, b), key=len)
    remaining = list(large)
    for token in small:
        match = next((t for t in remaining if _close(token, t)), None)
        if match is None:
            return False
        remaining.remove(match)
    return len(small) >= 2 and not [t for t in remaining if t not in _PARTICLES]


def compare_names(a: str, b: str, allow_partial: bool = False) -> NameMatch:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return "incomparable"
    if is_arabic(a) != is_arabic(b):
        return "variation" if _same_transcription(ta, tb) else "incomparable"
    small, large = sorted((set(ta), set(tb)), key=len)
    if small <= large and (len(small) >= 2 or len(large) == 1 or allow_partial):
        return "same"
    if _joined(ta) & _joined(tb):
        return "same"
    return "variation" if _is_variation(ta, tb) else "different"


# ----------------------------------------------------------------------- comparaison deux à deux

def _show(value) -> str:
    return value.strftime("%d/%m/%Y") if isinstance(value, date) else str(value)


def _compare_address(a: str, b: str) -> str:
    ta, tb = set(_tokens(a)), set(_tokens(b))
    return "concordant" if ta and (ta <= tb or tb <= ta) else "different"


def cross_check(left_name: str, left: ExtractedFields, right_name: str, right: ExtractedFields,
                address_may_differ: bool = False) -> list[CrossCheck]:
    """Compare les champs présents des deux côtés ; un champ absent n'est pas une anomalie."""
    output = []

    def add(field: str, a, b, outcome: str, message: str) -> None:
        output.append(CrossCheck(field=field, left=left_name, right=right_name, left_value=_show(a),
                                 right_value=_show(b), outcome=outcome, message=message))

    same_number: Optional[bool] = None
    if left.id_number and right.id_number:
        same_number = left.id_number == right.id_number
        add("Numéro d'identité", left.id_number, right.id_number,
            "concordant" if same_number else "different",
            "Numéros identiques." if same_number else "Les numéros diffèrent.")
    if left.person_name and right.person_name:
        match = compare_names(left.person_name, right.person_name)
        if match == "same":
            add("Nom et prénom", left.person_name, right.person_name, "concordant",
                "Même nom, sans tenir compte des accents, des espaces ni de l'ordre.")
        elif match == "variation":
            add("Nom et prénom", left.person_name, right.person_name, "variation",
                "Orthographes ou transcriptions proches" + (
                    ", et numéro d'identité identique." if same_number else
                    " : à confirmer, une ressemblance ne prouve pas l'identité."))
        elif match == "different":
            add("Nom et prénom", left.person_name, right.person_name, "different",
                "Noms différents : incohérence possible si les deux pièces concernent la même "
                "personne.")
        else:
            add("Nom et prénom", left.person_name, right.person_name, "incomparable",
                "Alphabets différents : comparaison automatique impossible.")
    if left.birth_date and right.birth_date:
        same = left.birth_date == right.birth_date
        add("Date de naissance", left.birth_date, right.birth_date,
            "concordant" if same else "different",
            "Dates identiques." if same else "Les dates de naissance diffèrent.")
    if left.address and right.address:
        outcome = _compare_address(left.address, right.address)
        if outcome == "concordant":
            message = "Adresses concordantes."
        elif address_may_differ:
            outcome, message = "accepted", ("Adresses différentes, ce qui correspond à votre "
                                            "situation.")
        else:
            message = "Adresses différentes. Aucune règle de la procédure n'impose qu'elles soient " \
                      "identiques."
            outcome = "accepted"
        add("Adresse", left.address, right.address, outcome, message)
    return output
