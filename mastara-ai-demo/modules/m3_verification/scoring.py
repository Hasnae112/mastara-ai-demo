"""Taux de complétude : pièces obligatoires applicables conformes / total applicable."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .models import DocumentResult


@dataclass
class Score:
    completeness: int
    valid: int
    total: int
    computable: bool
    note: Optional[str] = None


def compute_score(documents: list[DocumentResult], pending: int = 0,
                  uncovered: bool = False) -> Score:
    """`documents` ne contient que des pièces applicables.

    `pending` : pièces obligatoires dont la condition reste à clarifier.
    `uncovered` : situation que la source de la procédure ne couvre pas.
    """
    mandatory = [d for d in documents if d.mandatory]
    valid = sum(d.status == "valid" for d in mandatory)
    total = len(mandatory)
    if total:
        note = None
        if pending:
            note = ("Taux provisoire : " + ("une pièce reste" if pending == 1 else
                                            f"{pending} pièces restent")
                    + " à clarifier dans le questionnaire.")
        return Score(int(100 * valid / total + 0.5), valid, total, True, note)
    if pending:
        return Score(0, 0, 0, False,
                     "Taux non calculable : complétez le questionnaire pour déterminer vos pièces.")
    if uncovered:
        return Score(0, 0, 0, False,
                     "Taux non calculable : la source ne précise pas les pièces de votre situation.")
    # Convention du document « Organisation et décisions communes », section 4.
    return Score(100, 0, 0, True, "Aucune pièce obligatoire dans votre situation.")
