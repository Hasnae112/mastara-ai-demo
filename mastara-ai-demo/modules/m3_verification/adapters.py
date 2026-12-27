"""Passerelles entre les formats de l'équipe et le modèle interne de M3.

- format « catalogue » (collecte, démonstration) : procedure_id / questions / documents ;
- format `shared.models.Procedure` (M1)  : id / required_documents / conditions.

Le modèle partagé ne relie pas une condition à une pièce. L'adaptateur établit ce lien
uniquement quand l'explication ou l'extrait source de M1 cite la pièce ; sinon il le
signale à l'utilisateur au lieu de supposer.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

from .classifier import mentioned_types, resolve_type
from .conditions import _OPERATORS
from .models import M3Condition, M3Document, M3Procedure, M3Question, VerificationResult
from .textutils import humanize, slug, squash


def _as_dict(obj: Any) -> dict:
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if isinstance(obj, dict):
        return obj
    raise TypeError(f"Procédure de type non pris en charge : {type(obj).__name__}")


def find_procedures(payload: Any) -> list[dict]:
    """Retrouve les procédures dans un JSON, quel que soit leur niveau d'imbrication."""
    if isinstance(payload, list):
        return [p for item in payload for p in find_procedures(item)]
    if isinstance(payload, dict):
        if "name" in payload and ({"procedure_id", "required_documents"} & payload.keys()):
            return [payload]
        return [p for key, value in payload.items() if key != "source"
                for p in find_procedures(value)]
    return []


def adapt_procedure(obj: Any, origin: Optional[str] = None) -> M3Procedure:
    if isinstance(obj, M3Procedure):
        return obj
    data = _as_dict(obj)
    if "required_documents" in data:
        return _from_shared(data, origin or "m1")
    return _from_catalog(data, origin or "catalog")


def _unique_documents(documents: Iterable[M3Document], warnings: list[str]) -> list[M3Document]:
    seen: dict[str, M3Document] = {}
    for document in documents:
        if document.document_id in seen:
            warnings.append(f"Pièce « {document.name} » ignorée : identifiant en double.")
            continue
        document.doc_type = resolve_type(document.document_id, document.name)
        seen[document.document_id] = document
    return list(seen.values())


def _from_catalog(data: dict, origin: str) -> M3Procedure:
    procedure = M3Procedure.model_validate({**data, "origin": origin})
    procedure.documents = _unique_documents(procedure.documents, procedure.warnings)
    known = {q.id for q in procedure.questions}
    for document in procedure.documents:
        condition = document.condition
        if not condition or condition.field in known:
            continue
        # Condition sans question associée : on la pose, sans présumer de la réponse.
        values = condition.value if isinstance(condition.value, list) else [condition.value]
        question = M3Question(id=condition.field, label=humanize(condition.field),
                              options=values)
        if _OPERATORS.get(squash(condition.operator)) in ("eq", "ne", "in", "not_in"):
            question.options.append("non" if question.options == ["oui"] else "autre")
        else:
            question.options = []
        procedure.questions.append(question)
        known.add(condition.field)
    return procedure


def _short_value(value: Any) -> bool:
    return isinstance(value, bool) or len(str(value).split()) <= 3


def _condition_text(condition: dict) -> Optional[str]:
    """Texte explicatif d'une condition : `text` (contrat v2), ou `explanation` (ancien format)."""
    return condition.get("text") or condition.get("explanation")


def _linked_document(condition: dict, documents: list[M3Document]) -> Optional[M3Document]:
    """Pièce visée par une condition M1 : la première que cite l'explication ou l'extrait."""
    by_type = {d.doc_type: d for d in documents}
    source = condition.get("source") or {}
    for text in (_condition_text(condition), source.get("excerpt")):
        for document in documents:
            if text and squash(document.name) in squash(text):
                return document
        for type_id in mentioned_types(text or ""):
            if type_id in by_type:
                return by_type[type_id]
    return None


def _from_shared(data: dict, origin: str) -> M3Procedure:
    source = data.get("source") or {}
    pages = ", ".join(map(str, source.get("pages") or []))
    detail = source.get("filename") or ""
    if pages:
        detail += f" (page {pages})"
    warnings: list[str] = []
    raw_documents = [d for d in data.get("required_documents") or [] if isinstance(d, dict)]
    documents = _unique_documents(
        (M3Document(document_id=str(d["id"]), name=d["name"],
                    mandatory=d.get("mandatory", True),
                    condition=d.get("condition"),
                    validity_days=d.get("validity_days") or None,
                    issuing_authority=d.get("issuing_authority")) for d in raw_documents),
        warnings)

    questions: dict[str, M3Question] = {}
    for item in data.get("conditions") or []:
        item = _as_dict(item)
        field, value = str(item.get("field") or ""), item.get("value")
        if not field or value is None:
            continue
        document = _linked_document(item, documents)
        if document is None:
            warnings.append("Condition extraite par M1 mais non rattachée à une pièce : "
                            f"{_condition_text(item) or f'{field} {value}'}")
            continue
        key = slug(field)
        if _short_value(value):  # ex. nationalite eq marocaine
            question = questions.setdefault(key, M3Question(
                id=key, label=humanize(field), options=[]))
            if str(value) not in question.options:
                question.options.append(str(value))
            condition = M3Condition(field=key, operator=item.get("operator") or "eq",
                                    value=value, explanation=_condition_text(item))
        else:  # M1 formule la condition en toutes lettres : on demande si elle est remplie
            while key in questions:
                key += "_2"
            questions[key] = M3Question(
                id=key, label=f"Êtes-vous dans ce cas ? {value}", options=["oui", "non"],
                help=_condition_text(item))
            condition = M3Condition(field=key, value="oui",
                                    explanation=_condition_text(item))
        if document.condition is None:
            document.condition = condition
            # M1 note « mandatory: false » les pièces exigées sous condition.
            document.mandatory = True
        else:
            warnings.append(f"Plusieurs conditions visent « {document.name} » : seule la "
                            "première est appliquée.")
    for question in questions.values():
        if question.options != ["oui", "non"]:
            question.options.append("autre")

    _add_nationality_question(raw_documents, documents, questions)
    return M3Procedure(
        procedure_id=str(data["id"]), name=data["name"],
        description=data.get("description"), administration=data.get("organism"),
        source="m1", source_detail=detail or None, status=data.get("status") or "draft",
        questions=list(questions.values()), documents=documents, warnings=warnings,
        delay=f"{data['processing_days']} jours" if data.get("processing_days") else None,
        origin=origin)


def _add_nationality_question(raw: list[dict], documents: list[M3Document],
                              questions: dict[str, M3Question]) -> None:
    """CNI « pour les marocains » / carte de séjour « pour les étrangers ».

    M1 rend ces deux pièces alternatives toutes deux obligatoires ; la distinction figure
    dans leur libellé ou leur extrait source, que l'on exploite tel quel.
    """
    wanted = {"carte_identite": ("marocain", "marocaine"), "carte_sejour": ("etranger", "etrangere")}
    texts = {str(d["id"]): squash(f"{d.get('name')} {(d.get('source') or {}).get('excerpt') or ''}")
             for d in raw}
    matched = {d.doc_type: d for d in documents
               if d.doc_type in wanted and d.condition is None
               and re.search(rf"\b{wanted[d.doc_type][0]}s?\b", texts[d.document_id])}
    if len(matched) < 2 or "nationalite" in questions:
        return
    questions["nationalite"] = M3Question(
        id="nationalite", label="Votre nationalité", options=["marocaine", "etrangere"])
    for type_id, document in matched.items():
        document.condition = M3Condition(field="nationalite", value=wanted[type_id][1],
                                         explanation=f"Déduit du libellé « {document.name} ».")


# ------------------------------------------------------------------ vers l'équipe

def announced_days(text: Optional[str]) -> Optional[int]:
    """« 60 jours » devient 60. Toute autre formulation reste inconnue : on n'interprète pas."""
    match = re.fullmatch(r"(\d{1,4})\s*jours?", squash(text))
    return int(match[1]) if match else None


def to_shared_procedure(procedure: M3Procedure):
    """Convertit vers `shared.models.Procedure` (pour M2 par exemple).

    Le délai publié est un maximum annoncé (`deadline_days`). La durée réelle n'est pas publiée :
    `processing_days` reste inconnu.
    """
    from shared.models import Procedure

    filename = procedure.source_detail or procedure.source_url or procedure.source
    return Procedure.model_validate({
        "id": procedure.procedure_id, "name": procedure.name,
        "description": procedure.description or None,
        "organism": procedure.administration or None,
        "required_documents": [
            {"id": d.document_id, "name": d.name, "mandatory": d.mandatory,
             "validity_days": d.validity_days, "issuing_authority": d.issuing_authority}
            for d in procedure.documents],
        "conditions": [
            {"field": d.condition.field, "operator": d.condition.operator,
             "value": ", ".join(map(str, d.condition.value))
             if isinstance(d.condition.value, list) else str(d.condition.value),
             "text": f"{d.name} : pièce demandée sous cette condition."}
            for d in procedure.documents if d.condition],
        "deadline_days": announced_days(procedure.delay),
        "status": "validated" if procedure.status == "validated" else "draft",
        "source": {"filename": filename},
    })


def to_team_result(result: VerificationResult) -> Any:
    """Convertit le résultat riche de M3 en `shared.models.VerificationResult` (contrat v2).

    Le modèle partagé est volontairement plus petit que celui de M3 : on en extrait le contrat
    (dossier, complétude, une ligne par pièce, fichiers non reconnus, recommandations) au lieu
    de recopier tous les champs internes. Les détails riches restent dans le rapport PDF.
    """
    from shared.models import VerificationResult as TeamResult

    if "dossier_id" not in TeamResult.model_fields:
        return TeamResult.model_validate(result.model_dump(mode="json"))
    detected = {f.filename: f.detected_type for f in result.files}
    documents = [{
        "document_id": d.document_id,
        "filename": d.filename,
        "detected_type": detected.get(d.filename) if d.filename else None,
        "extracted_fields": {f.name: f.value for f in d.fields},
        "mandatory": d.mandatory,
        "status": d.status,
    } for d in result.documents]

    return TeamResult.model_validate({
        # Pas d'identifiant de dossier côté M3 : on le compose à partir de la démarche et de la date.
        "dossier_id": f"{result.procedure_id}_{result.reference_date.isoformat()}",
        "procedure_id": result.procedure_id,
        "completeness": float(result.completeness),
        "documents": documents,
        "unmatched_files": [f.filename for f in result.files if f.assigned_to is None],
        "recommendations": list(result.recommendations),
    })
