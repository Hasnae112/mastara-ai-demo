"""Diagnostic explicable : pour chaque pièce, ce qui était attendu, lu, contrôlé et décidé.

Tout est déduit des contrôles Python. Un modèle local peut reformuler le texte final
(`simplify`), jamais le statut ; sa reformulation est rejetée si elle introduit un
nombre, une date ou un statut absent de l'original.
"""
from __future__ import annotations

import re
from typing import Optional

from ..models import STATUS_LABELS, DocumentResult, Explanation, M3Document
from ..textutils import fold, squash

_RULES = {
    "Expiration": "Le document ne doit pas être expiré à la date de la vérification.",
    "Dates": "Les dates du document ne doivent pas se contredire.",
    "Identité": "Le document doit être au nom de la personne concernée.",
    "Type": "Le contenu doit correspondre à la pièce demandée.",
    "Lisibilité": "Le texte du document doit être lisible.",
    "Contenu": "Un titre qui correspond ne suffit pas : le contenu doit être contrôlé, sinon une personne le vérifie.",
    "Présence": "Cette pièce est demandée par la procédure.",
}


def _rule(document: M3Document, result: DocumentResult) -> str:
    """Règle(s) à l'origine du statut ; si tout est conforme, les règles contrôlées."""
    blocking = [c.name for c in result.checks if c.outcome in ("ko", "unknown")]
    names = blocking or [c.name for c in result.checks if c.outcome == "ok"]
    texts = []
    for name in dict.fromkeys(names):
        if name == "Ancienneté":
            texts.append(f"La procédure demande un document de {document.validity_days} jours au "
                         "maximum.")
        elif name in _RULES and not (name == "Lisibilité" and not blocking):
            texts.append(_RULES[name])
    return " ".join(texts)


def _information(result: DocumentResult) -> Optional[str]:
    """Valeurs lues qui ont compté dans le résultat."""
    wanted = {"Expiration": ["expiry_date"], "Ancienneté": ["issue_date"],
              "Dates": ["issue_date", "expiry_date"], "Identité": ["person_name", "id_number"]}
    blocking = [c.name for c in result.checks if c.outcome in ("ko", "unknown")]
    names = {f for check in (blocking or list(wanted)) for f in wanted.get(check, [])}
    shown = [f"{f.label} : {f.value}" for f in result.fields if f.name in names]
    return " ; ".join(shown) or None


def explain(document: M3Document, result: DocumentResult, detected: Optional[str],
            reference: str, reference_url: Optional[str]) -> Explanation:
    optional = result.status == "missing" and not document.mandatory
    action = result.recommendation or (
        "Aucune action nécessaire." if result.status == "valid" or optional else
        "Contrôlez ce document avant votre démarche.")
    return Explanation(
        expected=document.name, detected=detected or "Aucun document",
        status="Non fournie (facultative)" if optional else
        "Vérifié par vous" if result.confirmed else STATUS_LABELS[result.status],
        information=_information(result), rule=_rule(document, result), reason=result.reason,
        action=action, reference=reference, reference_url=reference_url)


# ------------------------------------------------------------------- reformulation par le LLM

_STATUS_WORDS = {
    "valid": r"conforme|valide|en regle|correct", "missing": r"manqu|absent|pas (?:ete )?(?:fourni|depos)",
    "expired": r"expire|perime|plus valable|depasse|trop ancien",
    "unverifiable": r"verifi|lire|lisible|confirm|control",
    "inconsistent": r"incoheren|differ|correspond|contredi",
}


def is_faithful(original: str, rewritten: str, status: str) -> bool:
    """Garde-fou : aucun nombre nouveau, et le sens du statut doit rester présent."""
    numbers = set(re.findall(r"\d+", fold(original)))
    if set(re.findall(r"\d+", fold(rewritten))) - numbers:
        return False
    flat = squash(rewritten)
    if status != "valid" and re.search(r"(?<!pas )(?<!non )\b(?:est|reste) (?:conforme|valide|en regle)", flat):
        return False
    return bool(re.search(_STATUS_WORDS[status], flat)) and 20 <= len(rewritten) <= 900


def simplify(explanation: Explanation, status: str, llm) -> Optional[str]:
    """Reformulation en langage courant par le modèle local ; None si indisponible ou infidèle."""
    from .prompts import SIMPLIFY
    facts = (f"Pièce : {explanation.expected}. Statut : {explanation.status}. Motif : "
             f"{explanation.reason} À faire : {explanation.action}")
    answer = llm.chat([{"role": "system", "content": SIMPLIFY}, {"role": "user", "content": facts}],
                      max_tokens=160)
    if answer and is_faithful(facts, answer, status):
        return answer
    return None
