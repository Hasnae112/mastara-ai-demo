"""Mise en mots des procédures et des résultats, commune à l'écran et au rapport PDF.

Aucune règle métier ici : tout est déduit de ce que le moteur a déjà décidé.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Optional

from .i18n import t
from .models import (M3Document, M3Procedure, M3Question, UnconfirmedGroup,
                     VerificationResult)
from .textutils import humanize

KINDS = {"idarati": "Idarati.ma", "documentary": "Source documentaire",
         "reference": "Lien officiel", "fictional": "Fictive"}


def kind(procedure: M3Procedure) -> str:
    if procedure.source == "demo" or procedure.name.startswith("[Fictif]"):
        return "fictional"
    if procedure.reference_only:
        return "reference"
    return "idarati" if procedure.source == "idarati" else "documentary"


def display_name(procedure: M3Procedure) -> str:
    return re.sub(r"^\[Fictif\]\s*", "", procedure.name)


def display_description(procedure: M3Procedure) -> str:
    """Retire la mention interne de la collecte, remplacée à l'écran par le statut en clair."""
    text = re.sub(r"^Brouillon partiel, contrôle humain requis\.\s*", "", procedure.description)
    return text.replace("Formulaire de Salma, annexes", "Formulaire administratif, annexes")


def consulted(procedure: M3Procedure) -> Optional[str]:
    """Date de consultation de la source, au format français."""
    parts = (procedure.consulted_on or "").split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 else procedure.consulted_on


def is_validated(procedure: M3Procedure) -> bool:
    return procedure.status == "validated"


def question_label(procedure: M3Procedure, field: str) -> str:
    return next((q.label for q in procedure.questions if q.id == field), humanize(field))


def option_label(question: Optional[M3Question], value: Any) -> str:
    if question and str(value) in question.option_labels:
        return question.option_labels[str(value)]
    return t(humanize(str(value)))


def _values(procedure: M3Procedure, document: M3Document) -> str:
    condition = document.condition
    question = next((q for q in procedure.questions if q.id == condition.field), None)
    values = condition.value if isinstance(condition.value, list) else [condition.value]
    return t(" ou ").join(option_label(question, v) for v in values)


def condition_text(procedure: M3Procedure, document: M3Document) -> str:
    """Pour la fiche : dans quel cas la pièce est demandée."""
    if document.condition is None:
        return t("Demandée dans tous les cas")
    return t("Demandée si vous répondez « {answer} » à : {question}",
             answer=_values(procedure, document),
             question=question_label(procedure, document.condition.field))


def answer_text(procedure: M3Procedure, document: M3Document) -> str:
    """Rappel court de la réponse qui déclenche la pièce."""
    return f"{question_label(procedure, document.condition.field)} {_values(procedure, document)}"


UNCONFIRMED_NOTE = (
    "La source officielle cite aussi ces pièces, sans préciser clairement qui doit les fournir ou "
    "dans quel cas. Elles ne comptent pas dans le taux, mais votre dossier ne peut pas être déclaré "
    "complet avant leur confirmation par l'administration.")
ABRIDGED_NOTE = "* Énoncé abrégé dans notre catalogue. Le texte intégral figure sur la page officielle."


def unconfirmed_count(groups: list[UnconfirmedGroup]) -> int:
    """Nombre de lignes affichées : une même pièce compte dans chaque cas qui la demande."""
    return sum(len(group.items) for group in groups)


def is_provisional(result: VerificationResult) -> bool:
    """Le taux peut encore changer : pièces à clarifier ou à confirmer."""
    return bool(result.to_clarify or result.unconfirmed)


def reason_text(procedure: M3Procedure, document: M3Document) -> str:
    """Pour le citoyen : pourquoi cette pièce figure dans sa liste."""
    if document.condition is None:
        return t("Demandée à toutes les personnes pour cette démarche.")
    return t("Demandée car vous avez répondu « {answer} » à : {question}",
             answer=_values(procedure, document),
             question=question_label(procedure, document.condition.field))


def question_purpose(procedure: M3Procedure, question: M3Question) -> str:
    """À quoi sert la question : les pièces et questions qui en dépendent réellement."""
    names = [d.name for d in procedure.documents
             if d.condition and d.condition.field == question.id]
    if names:
        return t("Votre réponse détermine si cette pièce vous est demandée : {names}.",
                 names=" ; ".join(names))
    if any(q.show_if and q.show_if.field == question.id for q in procedure.questions):
        return t("Votre réponse détermine les questions suivantes.")
    return t("Votre réponse précise votre situation.")


# ------------------------------------------------------------------------- résultats

@dataclass
class Verdict:
    title: str
    summary: str
    tone: str  # success | warning


def verdict(result: VerificationResult) -> Verdict:
    all_valid = result.mandatory_valid == result.mandatory_total
    if result.ready:
        if not result.mandatory_total:
            return Verdict(t("Aucune pièce obligatoire dans votre situation"),
                           t("Confirmez-le auprès de l'administration avant de vous déplacer."),
                           "success")
        return Verdict(t("Votre dossier est complet"),
                       t("Toutes les pièces obligatoires ont passé les contrôles."), "success")
    if not result.computable:
        return Verdict(t("Votre situation reste à préciser"),
                       t("Nous ne pouvons pas encore établir la liste sûre de vos pièces."),
                       "warning")
    if result.to_clarify and all_valid:
        return Verdict(t("Il reste des pièces à clarifier"),
                       t("Répondez aux questions restantes pour terminer la vérification."),
                       "warning")
    if result.unconfirmed and all_valid:
        return Verdict(t("Pièces contrôlées conformes, liste à confirmer"),
                       t("La source cite d'autres pièces de façon incomplète. Faites-les confirmer "
                         "par l'administration."), "warning")
    blocked = result.count("missing") + result.count("expired") + result.count("inconsistent")
    if not blocked and result.mandatory_valid + result.confirmed_count == result.mandatory_total:
        return Verdict(t("Dossier prêt, sous réserve de vos vérifications"),
                       t("{n} pièce(s) vérifiée(s) par vous, sans contrôle automatique. L'administration décide.",
                         n=result.confirmed_count), "warning")
    if not blocked:
        return Verdict(t("Des pièces restent à vérifier"),
                       t("Vos pièces sont déposées, mais MASTARA ne peut pas toutes les contrôler. Vérifiez "
                         "celles qui sont signalées."), "warning")
    return Verdict(t("Votre dossier doit être corrigé"),
                   t("Certaines pièces obligatoires manquent ou ne passent pas les contrôles."),
                   "warning")


@dataclass
class Action:
    priority: str  # high | medium | low
    text: str


PRIORITY_LABELS = {"high": "À faire en priorité", "medium": "À vérifier", "low": "Bon à savoir"}


def actions(result: VerificationResult) -> list[Action]:
    """Répartit les recommandations du moteur par priorité, sans en ajouter ni en perdre."""
    by_text = {}
    for document in result.documents:
        if document.recommendation:
            urgent = document.mandatory and document.status in (
                "missing", "expired", "inconsistent")
            by_text[document.recommendation] = "high" if urgent else "medium"
    output = []
    for text in result.recommendations:
        if text in by_text:
            priority = by_text[text]
        elif text.startswith("Répondez à la question"):
            priority = "high"
        elif text.startswith(("Retirez", "Vos pièces obligatoires")):
            priority = "low"
        else:
            priority = "medium"
        output.append(Action(priority, text))
    return sorted(output, key=lambda a: ("high", "medium", "low").index(a.priority))


def reference(result: VerificationResult) -> str:
    """Référence stable : le même dossier vérifié le même jour donne la même référence."""
    digest = hashlib.sha256(result.model_dump_json().encode()).hexdigest()[:8].upper()
    return f"M3-{result.reference_date:%Y%m%d}-{digest}"
