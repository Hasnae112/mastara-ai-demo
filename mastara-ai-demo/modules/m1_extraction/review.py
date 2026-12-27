"""Correction par l'administrateur d'une procédure extraite (avant validation)."""

import copy


class ReviewError(ValueError):
    """Une valeur saisie par l'administrateur est invalide."""


def _optional_text(value) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _optional_days(value, label: str) -> int | None:
    if value is None:
        return None

    if isinstance(value, bool):
        raise ReviewError(f"{label} : nombre de jours attendu.")

    if isinstance(value, float):
        if value != value:          # NaN renvoyé par un tableau vide
            return None
        if not value.is_integer():
            raise ReviewError(f"{label} : nombre entier de jours attendu.")
        value = int(value)

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = int(text)
        except ValueError:
            raise ReviewError(f"{label} : nombre entier de jours attendu.")

    if not isinstance(value, int) or value < 0:
        raise ReviewError(f"{label} : valeur négative ou invalide.")

    return value


def apply_edits(procedure: dict, edits: dict) -> dict:
    """Retourne une copie de `procedure` avec les corrections de l'administrateur.

    `edits` peut contenir : name, organism, description, processing_days,
    deadline_days et documents (liste de dict avec id, name, mandatory,
    validity_days). Les sources, conditions et champs non modifiés sont conservés.
    Une pièce dont l'identifiant n'est pas dans `documents` est retirée ;
    sa source et son autorité émettrice sont conservées pour les pièces gardées.
    """

    result = copy.deepcopy(procedure)

    if "name" in edits:
        name = _optional_text(edits["name"])
        if not name:
            raise ReviewError("Le nom de la procédure est obligatoire.")
        result["name"] = name

    for field in ("organism", "description"):
        if field in edits:
            result[field] = _optional_text(edits[field])

    for field, label in (
        ("processing_days", "Délai de traitement"),
        ("deadline_days", "Délai maximal"),
    ):
        if field in edits:
            result[field] = _optional_days(edits[field], label)

    if "documents" in edits:
        original = {
            doc.get("id"): doc
            for doc in procedure.get("required_documents", [])
            if isinstance(doc, dict)
        }

        documents = []

        for row in edits["documents"]:
            name = _optional_text(row.get("name"))

            if not name:
                raise ReviewError("Chaque pièce doit avoir un nom.")

            base = copy.deepcopy(original.get(row.get("id"), {}))
            base.update({
                "id": row.get("id") or base.get("id"),
                "name": name,
                "mandatory": bool(row.get("mandatory", True)),
                "validity_days": _optional_days(
                    row.get("validity_days"),
                    f"Validité de « {name} »"
                ),
            })
            base.setdefault("issued_by_procedure_id", None)
            base.setdefault("issuing_authority", None)
            base.setdefault("source", None)
            documents.append(base)

        result["required_documents"] = documents

    return result
