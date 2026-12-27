"""Contrôles d'une pièce : lisibilité, type, expiration, ancienneté, date, identité.

Une pièce n'est « valid » que si aucun contrôle applicable n'échoue ni ne reste en
suspens. Chaque contrôle est restitué avec son motif.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

from .ai.cross_validation import compare_names
from .classifier import TypeRule, default_rules, rule_for
from .equivalences import equivalents, is_photo
from .extractor import PdfText, normalize_id
from .models import (Check, CitizenProfile, Classification, DocumentResult, ExtractedFields,
                     M3Document, UploadedDocument)
from .textutils import squash

IDENTITY_TYPES = ("carte_identite", "carte_sejour", "passeport")
_BEST_FIRST = ["valid", "expired", "inconsistent", "unverifiable", "missing"]


@dataclass
class AnalyzedDocument:
    upload: UploadedDocument
    pdf: PdfText
    classification: Classification
    fields: ExtractedFields
    notes: list[str]
    assigned_to: Optional[str] = None   # document_id retenu
    duplicate_of: Optional[str] = None

    @property
    def manual(self) -> bool:
        return self.upload.assigned_to is not None


@dataclass
class Identity:
    name: Optional[str]
    id_number: Optional[str]
    origin: str
    from_profile: bool = False
    birth_date: Optional[date] = None


_THIRD_PARTY = re.compile(r"\b(defunte?|epoux|epouse|conjointe?|veuf|veuve|enfants?|pere|mere)\b")


def concerns_third_party(document: M3Document) -> bool:
    """« Acte de naissance du défunt », « CIN de l'époux » : pas l'identité du demandeur."""
    return bool(_THIRD_PARTY.search(squash(document.name)))


def fr(value: date) -> str:
    return value.strftime("%d/%m/%Y")


# ------------------------------------------------------------------------- identité

def same_name(a: str, b: str, allow_partial: bool = False) -> Optional[bool]:
    """Vrai, faux, ou None si la comparaison ne permet pas de conclure."""
    match = compare_names(a, b, allow_partial)
    return {"same": True, "different": False}.get(match)


def compare_identity(fields: ExtractedFields, reference: Identity) -> Check:
    match = None
    if fields.person_name and reference.name:
        match = compare_names(fields.person_name, reference.name, reference.from_profile)
    name = {"same": True, "different": False}.get(match)
    number = None
    if fields.id_number and reference.id_number:
        number = normalize_id(fields.id_number) == normalize_id(reference.id_number)
    if name is False:
        return Check(name="Identité", outcome="ko", detail=(
            f"Le nom lu (« {fields.person_name} ») diffère de celui de {reference.origin} "
            f"(« {reference.name} »)."))
    if number is False:
        return Check(name="Identité", outcome="ko", detail=(
            f"Le numéro de pièce d'identité diffère de celui de {reference.origin}."))
    if fields.birth_date and reference.birth_date and fields.birth_date != reference.birth_date:
        return Check(name="Identité", outcome="ko", detail=(
            f"La date de naissance lue ({fr(fields.birth_date)}) diffère de celle de "
            f"{reference.origin} ({fr(reference.birth_date)})."))
    if match == "variation":  # ressemblance : ni rejet, ni preuve
        close = (f"Le nom lu (« {fields.person_name} ») est une variante possible de celui de "
                 f"{reference.origin} (« {reference.name} »)")
        if number:
            return Check(name="Identité", outcome="ok",
                         detail=f"{close}, et le numéro d'identité est identique.")
        return Check(name="Identité", outcome="unknown", detail=f"{close} : à confirmer.")
    if name or number:
        return Check(name="Identité", outcome="ok",
                     detail=f"Identité cohérente avec {reference.origin}.")
    return Check(name="Identité", outcome="unknown",
                 detail=f"Identité impossible à comparer avec {reference.origin}.")


def reference_identity(profile: CitizenProfile,
                       analyzed: list[AnalyzedDocument]) -> Optional[Identity]:
    card = next((i for i in analyzed if i.classification.doc_type in IDENTITY_TYPES
                 and i.fields.person_name and not i.duplicate_of), None)
    if profile.full_name or profile.id_number:
        return Identity(profile.full_name or None, profile.id_number or None,
                        "votre profil", from_profile=True)
    if card:
        return Identity(card.fields.person_name, card.fields.id_number, "votre titre d'identité",
                        birth_date=card.fields.birth_date)
    return None


def _check_identity(item: AnalyzedDocument, nominative: bool, reference: Optional[Identity],
                    others: list[AnalyzedDocument]) -> Check:
    fields = item.fields
    if not (fields.person_name or fields.id_number):
        if nominative:
            return Check(name="Identité", outcome="unknown",
                         detail="Aucun nom ni numéro d'identité n'a pu être lu.")
        return Check(name="Identité", outcome="na", detail="Aucune identité lue dans cette pièce.")
    if reference:
        return compare_identity(fields, reference)
    for other in others:  # ni profil ni titre d'identité : les pièces se contredisent-elles ?
        if other is item or other.duplicate_of:
            continue
        check = compare_identity(fields, Identity(
            other.fields.person_name, other.fields.id_number, f"« {other.upload.filename} »"))
        if check.outcome == "ko":
            return check
    return Check(name="Identité", outcome="na",
                 detail="Aucune identité de référence à laquelle comparer.")


# ---------------------------------------------------------------------------- dates

def is_old_title(document: M3Document) -> bool:
    """« Ancien passeport » : périmé par nature, son expiration n'est pas un obstacle."""
    return bool(re.search(r"\bancien(ne)?\b", squash(document.name)))


def _check_expiry(document: M3Document, fields: ExtractedFields, needs_expiry: bool,
                  today: date) -> Check:
    if is_old_title(document):
        return Check(name="Expiration", outcome="na",
                     detail="Ancien titre demandé : son expiration n'est pas contrôlée.")
    if fields.expiry_date is None:
        if needs_expiry:
            return Check(name="Expiration", outcome="unknown",
                         detail="La date d'expiration n'a pas pu être lue.")
        return Check(name="Expiration", outcome="na", detail="Aucune date d'expiration indiquée.")
    if fields.expiry_date < today:
        return Check(name="Expiration", outcome="ko",
                     detail=f"Pièce expirée depuis le {fr(fields.expiry_date)}.")
    return Check(name="Expiration", outcome="ok",
                 detail=f"Valable jusqu'au {fr(fields.expiry_date)}.")


def _check_age(document: M3Document, fields: ExtractedFields, today: date) -> Check:
    if document.validity_days is None:
        return Check(name="Ancienneté", outcome="na",
                     detail="Aucune durée maximale n'est indiquée par la procédure.")
    if fields.issue_date is None:
        return Check(name="Ancienneté", outcome="unknown", detail=(
            f"Date de délivrance non lue : la limite de {document.validity_days} jours "
            "ne peut pas être contrôlée."))
    age = (today - fields.issue_date).days
    outcome = "ko" if age > document.validity_days else "ok"
    return Check(name="Ancienneté", outcome=outcome, detail=(
        f"Délivrée le {fr(fields.issue_date)}, soit {age} jour{'s' if age > 1 else ''} ; "
        f"maximum {document.validity_days} jours."))


def _check_dates(document: M3Document, fields: ExtractedFields, today: date) -> Optional[Check]:
    """Contradictions de dates ; None si rien à signaler."""
    issue, expiry = fields.issue_date, fields.expiry_date
    if issue and issue > today:
        return Check(name="Dates", outcome="ko",
                     detail=f"La date de délivrance ({fr(issue)}) est dans le futur.")
    if issue and expiry and issue > expiry:
        return Check(name="Dates", outcome="ko",
                     detail="La date de délivrance est postérieure à la date d'expiration.")
    if fields.birth_date and issue and fields.birth_date > issue:
        return Check(name="Dates", outcome="ko",
                     detail="La date de naissance est postérieure à la date de délivrance.")
    if document.date_rule == "same_year":
        if issue is None:
            return Check(name="Dates", outcome="unknown",
                         detail="La date de l'acte n'a pas pu être lue.")
        same = issue.year == today.year
        return Check(name="Dates", outcome="ok" if same else "ko", detail=(
            f"Acte du {fr(issue)}" + (", dans l'année en cours." if same else
                                      f", alors que vous déclarez une vente en {today.year}.")))
    return None


_CHECKED_FIELDS = {"Expiration": ("expiry_date",), "Ancienneté": ("issue_date",),
                   "Dates": ("issue_date", "expiry_date"),
                   "Identité": ("person_name", "id_number", "birth_date")}


def _withhold_unread_values(checks: list[Check], origins: dict[str, str]) -> None:
    """Une valeur corrigée ou proposée peut révéler un problème, jamais valider une pièce."""
    for check in checks:
        used = {origins[f] for f in _CHECKED_FIELDS.get(check.name, ()) if f in origins}
        if check.outcome == "ok" and used:
            who = "corrigée par vous" if "declare" in used else "proposée par l'IA locale"
            check.outcome = "unknown"
            check.detail += f" Ce contrôle repose sur une valeur {who} : elle reste à confirmer."


# ---------------------------------------------------------------------------- pièce

def accepted_types(document: M3Document) -> tuple[str, ...]:
    """Type nommé par la fiche, puis types équivalents si l'exigence est générale."""
    return document.doc_type, *equivalents(document.name)[0]


def rule_applied(document: M3Document, item: AnalyzedDocument) -> TypeRule:
    """Règles du document réellement fourni : un passeport admis comme justificatif doit être en cours."""
    found = item.classification.doc_type
    if found != document.doc_type and found in accepted_types(document):
        return default_rules()[found]
    return rule_for(document)


_CONTROLS = {"Expiration", "Ancienneté", "Dates", "Identité"}


def _check_content(item: AnalyzedDocument, checks: list[Check], custom: bool) -> Optional[Check]:
    """Un intitulé qui correspond ne suffit jamais : au moins une information doit être contrôlée."""
    if any(c.outcome == "ok" for c in checks if c.name in _CONTROLS):
        return None
    fields = item.fields
    read = any(getattr(fields, name) and name not in fields.origins
               for name in ("person_name", "id_number", "birth_date", "issue_date", "expiry_date"))
    if read and not custom:
        return None
    return Check(name="Contenu", outcome="unknown", detail=(
        "Le titre correspond, mais aucune information de ce document n'a pu être contrôlée : une personne "
        "doit le vérifier."))

def rule_custom(document: M3Document, item: AnalyzedDocument) -> bool:
    """Vrai pour une pièce connue par son seul intitulé, sans règle de contenu."""
    found = item.classification.doc_type
    return (found if found in accepted_types(document) else document.doc_type) not in default_rules()


def check_document(document: M3Document, item: AnalyzedDocument, reference: Optional[Identity],
                   others: list[AnalyzedDocument], today: date) -> DocumentResult:
    rule = rule_applied(document, item)
    checks: list[Check] = []

    def result(status: str) -> DocumentResult:
        wanted = {"valid": (), "expired": ("ko",), "inconsistent": ("ko",),
                  "unverifiable": ("unknown",)}[status]
        reasons = [c.detail for c in checks if c.outcome in wanted]
        if status == "inconsistent":  # la contradiction d'abord, l'expiration ensuite
            reasons.sort(key=lambda r: r.startswith("Pièce expirée"))
        return DocumentResult(
            document_id=document.document_id, status=status, name=document.name,
            mandatory=document.mandatory, filename=item.upload.filename, checks=checks,
            reason=" ".join(reasons) or "Tous les contrôles applicables sont satisfaits.",
            issue_date=item.fields.issue_date, expiry_date=item.fields.expiry_date)

    if item.pdf.textless or (is_photo(document.name) and item.classification.doc_type is None
                             and item.pdf.method == "ocr"):
        checks.append(Check(name="Contenu", outcome="unknown", detail=(
            "Une photo ne contient pas de texte à contrôler : une personne doit vérifier son format, son fond "
            "et sa netteté." if is_photo(document.name) else
            "Ce fichier ne contient aucun texte lisible : une personne doit le vérifier.")))
        return result("unverifiable")
    if not item.pdf.readable:
        checks.append(Check(name="Lisibilité", outcome="unknown", detail=item.pdf.error or ""))
        return result("unverifiable")
    if item.pdf.uncertain:
        checks.append(Check(name="Lisibilité", outcome="unknown", detail=item.pdf.uncertain))
    elif item.pdf.method == "ocr":
        checks.append(Check(name="Lisibilité", outcome="ok", detail=(
            f"Lu par reconnaissance optique (confiance {item.pdf.confidence} %).")))
    else:
        checks.append(Check(name="Lisibilité", outcome="ok", detail="Texte extrait avec succès."))

    if item.classification.doc_type in accepted_types(document):
        nature = equivalents(document.name)[1] if item.classification.doc_type != document.doc_type else ""
        checks.append(Check(name="Type", outcome="ok", detail=(
            f"Reconnu comme « {item.classification.label} » "
            f"(confiance {item.classification.confidence})."
            + (f" Correspondance possible comme {nature}. Acceptation à confirmer auprès de l’administration." if nature else ""))))
    elif item.classification.scores.get(document.doc_type, 0) >= 3 \
            and item.classification.doc_type is None:
        checks.append(Check(name="Type", outcome="ok", detail=(
            "Type choisi par vous et confirmé par des mentions du document.")))
    elif item.manual and item.classification.semantic_type == document.doc_type:
        checks.append(Check(name="Type", outcome="ok", detail=(
            "Type choisi par vous et cohérent avec le sens du texte, d'après l'IA locale.")))
    elif not item.manual:  # rattaché par similarité de sens seulement
        checks.append(Check(name="Type", outcome="unknown", detail=(
            f"Type proposé par l'IA locale (« {item.classification.semantic_label} ») : "
            "confirmez-le sous le fichier.")))
    else:  # choix manuel que le contenu ne confirme pas : jamais accepté d'office
        seen = item.classification.label
        checks.append(Check(name="Type", outcome="unknown", detail=(
            f"Type choisi manuellement, mais le contenu ne le confirme pas (détecté : {seen}).")))

    checks.append(_check_expiry(document, item.fields, rule.needs_expiry, today))
    checks.append(_check_age(document, item.fields, today))
    contradiction = _check_dates(document, item.fields, today)
    if contradiction:
        checks.append(contradiction)
    if concerns_third_party(document):
        checks.append(Check(name="Identité", outcome="na", detail=(
            "Pièce concernant une autre personne : le nom n'est pas comparé au vôtre.")))
    else:
        checks.append(_check_identity(item, rule.nominative, reference, others))

    content = _check_content(item, checks, rule_custom(document, item))
    if content:
        checks.append(content)
    _withhold_unread_values(checks, item.fields.origins)
    failed = {c.name for c in checks if c.outcome == "ko"}
    if failed & {"Identité", "Dates"}:
        return result("inconsistent")
    if failed:
        return result("expired")
    if any(c.outcome == "unknown" for c in checks):
        return result("unverifiable")
    return result("valid")


def evaluate_requirement(document: M3Document, candidates: list[AnalyzedDocument],
                         reference: Optional[Identity], others: list[AnalyzedDocument],
                         today: date) -> DocumentResult:
    if not candidates:
        detail = "Aucun fichier déposé ne correspond à cette pièce."
        return DocumentResult(
            document_id=document.document_id, status="missing", name=document.name,
            mandatory=document.mandatory,
            reason=detail if document.mandatory else "Pièce facultative non fournie.",
            checks=[Check(name="Présence", outcome="ko" if document.mandatory else "na",
                          detail=detail)])
    results = [check_document(document, c, reference, others, today) for c in candidates]
    best = min(results, key=lambda r: _BEST_FIRST.index(r.status))
    if len(results) > 1:
        ignored = ", ".join(f"« {r.filename} »" for r in results if r is not best)
        best.reason += f" Autre(s) fichier(s) du même type non retenu(s) : {ignored}."
    return best
