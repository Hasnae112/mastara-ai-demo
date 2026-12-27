"""Recommandations concrètes, déduites des contrôles effectués (aucun texte générique)."""
from __future__ import annotations

from .equivalences import is_photo
from .models import DocumentResult, FileResult, M3Document, PendingDocument

_ORDER = {"missing": 0, "expired": 1, "inconsistent": 2, "unverifiable": 3}


def recommend(document: M3Document, result: DocumentResult) -> str | None:
    name = document.name
    failed = {c.name for c in result.checks if c.outcome == "ko"}
    unknown = {c.name for c in result.checks if c.outcome == "unknown"}
    if result.status == "valid":
        return None
    if result.status == "missing":
        if not document.mandatory:
            return None
        text = f"Ajoutez la pièce « {name} »"
        if document.validity_days:
            text += f", délivrée depuis {document.validity_days} jours au maximum"
        if document.issuing_authority:
            text += f" (à demander auprès de : {document.issuing_authority})"
        return text + "."
    if result.status == "expired":
        if "Ancienneté" in failed and document.validity_days:
            return (f"Demandez un nouvel exemplaire de « {name} » : il doit dater de "
                    f"{document.validity_days} jours au maximum.")
        return f"Renouvelez « {name} » puis déposez le nouveau document : il n'est plus valable."
    if result.status == "inconsistent":
        if "Identité" in failed:
            text = (f"Vérifiez le titulaire de « {name} » ({result.filename}) : l'identité ne "
                    "correspond pas au reste du dossier.")
        else:
            text = f"Vérifiez les dates de « {name} » ({result.filename}) : elles se contredisent."
        if "Expiration" in failed:
            text += " Cette pièce est également expirée."
        return text
    if result.confirmed:
        return f"Pièce vérifiée par vous : « {name} ». Présentez l'original à l'administration."
    if "Contenu" in unknown and not unknown - {"Contenu", "Type"}:
        wish = ("son format, son fond et sa netteté" if is_photo(name) else "son contenu, ses dates et son titulaire")
        return (f"Vérifiez vous-même « {name} » ({result.filename}) : {wish}. Confirmez ensuite la pièce à "
                "l'étape « Documents ».")
    if "Lisibilité" in unknown:
        return (f"Déposez une version plus lisible de « {name} » : de préférence un PDF contenant "
                "du texte, non protégé par mot de passe, ou une image nette et droite.")
    if "Type" in unknown:
        return f"Vérifiez que « {result.filename} » est bien la pièce « {name} »."
    missing = {"Expiration": "la date d'expiration", "Ancienneté": "la date de délivrance",
               "Dates": "la date de l'acte", "Identité": "l'identité du titulaire"}
    wanted = " et ".join(label for key, label in missing.items() if key in unknown)
    return f"Contrôlez vous-même « {name} » : {wanted} n'a pas pu être vérifiée automatiquement."


def build_recommendations(documents: list[M3Document], results: list[DocumentResult],
                          pending: list[PendingDocument], files: list[FileResult]) -> list[str]:
    by_id = {d.document_id: d for d in documents}
    output = [f"Répondez à la question « {question} » pour savoir si certaines pièces "
              "vous concernent." for question in dict.fromkeys(p.question for p in pending)]
    for result in sorted(results, key=lambda r: (not r.mandatory, _ORDER.get(r.status, 9))):
        result.recommendation = recommend(by_id[result.document_id], result)
        if result.recommendation:
            output.append(result.recommendation)
    for file in files:
        if file.duplicate_of:
            output.append(f"Retirez « {file.filename} » : il fait double emploi avec "
                          f"« {file.duplicate_of} ».")
        elif file.assigned_to is None and not file.readable:
            output.append(f"Remplacez « {file.filename} » ou indiquez de quelle pièce il s'agit : "
                          "son contenu n'a pas pu être lu.")
    return output
