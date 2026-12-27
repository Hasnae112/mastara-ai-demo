"""Correspondances possibles pour une exigence formulée de façon générale.

« Document justifiant l'identité du demandeur » ne nomme aucun titre : une carte d'identité ou un
passeport peut correspondre. Seule l’administration confirme son acceptation. Une équivalence désigne la pièce, elle ne la valide pas : expiration, identité et
dates restent contrôlées. Le type déduit de la fiche (`doc_type`) n'est pas modifié.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .textutils import squash

# (libellé de l'exigence, types candidats, nature de la preuve)
_PROOFS = (
    (r"\b(justifi\w+|prouv\w+)\b.{0,12}\bidentite\b|\bpiece d'identite\b",
     ("carte_identite", "passeport"), "justificatif d'identité"),
    (r"\bprouv\w+ la residence\b", ("justificatif_domicile", "carte_sejour"), "preuve de résidence"),
    (r"\bjustificatif de (residence|domicile)\b", ("justificatif_domicile",), "preuve de résidence"),
)
# Titres courants d'un document que la fiche nomme autrement.
_TITLES = (
    (r"^acte de mariage|\bpreuve du mariage\b", ("acte de mariage",)),
    (r"^(copie (du|de) )?livret de famille", ("livret de famille",)),
    (r"\bcertificat de deces\b", ("certificat de décès", "acte de décès")),
    (r"\bfacture .*\b(eau|electricite)\b", ("facture d'électricité", "facture d'eau")),
    (r"^certificat de propriete|\bprouvant la propriete\b", ("certificat de propriété",)),
    (r"^attestation d'immatriculation consulaire", ("attestation d'immatriculation consulaire",)),
)
_PHOTO = re.compile(r"^photo(graphies?|s)?\b")


@lru_cache(maxsize=2048)
def equivalents(name: str) -> tuple[tuple[str, ...], str]:
    """(types candidats, nature) pour un intitulé ; vide si l'exigence nomme une pièce précise."""
    flat = squash(name)
    return next(((types, nature) for pattern, types, nature in _PROOFS if re.search(pattern, flat)), ((), ""))


def titles(name: str) -> list[str]:
    flat = squash(name)
    return [title for pattern, values in _TITLES if re.search(pattern, flat) for title in values]


def is_photo(name: str) -> bool:
    """« Photo d'identité », « Photographies du bâtiment » : une image, sans texte à contrôler."""
    return bool(_PHOTO.search(squash(name)))
