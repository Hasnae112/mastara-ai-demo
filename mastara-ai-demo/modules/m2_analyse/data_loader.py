import json
from pathlib import Path

from pydantic import ValidationError

from shared.models import Procedure

# Nombre maximal d'erreurs détaillées dans le message (lisibilité)
MAX_REPORTED_ERRORS = 8


class ProcedureLoadError(ValueError):
    """
    Erreur de lecture ou de validation d'un fichier de procédures.

    Le message est rédigé pour être affiché tel quel à l'utilisateur.
    """


def _format_validation_error(
    index: int,
    item: object,
    error: ValidationError,
) -> list[str]:
    """Transforme une erreur Pydantic en lignes lisibles."""

    procedure_id = (
        item.get("id") if isinstance(item, dict) else None
    )
    label = f"Procédure n°{index + 1}"
    if procedure_id:
        label += f" (id « {procedure_id} »)"

    lines = []
    for detail in error.errors():
        location = " > ".join(str(part) for part in detail["loc"])
        location = location or "(objet entier)"
        lines.append(f"{label} — champ « {location} » : {detail['msg']}")

    return lines


def load_procedures_from_json(
    file_path: str | Path,
) -> list[Procedure]:
    """
    Charge des procédures depuis un fichier JSON
    et les valide avec le modèle Pydantic Procedure.

    Lève :
        FileNotFoundError : le fichier n'existe pas.
        ProcedureLoadError : JSON invalide, mauvais format, encodage
            incorrect ou procédure non conforme au modèle. Le message
            indique la ligne ou le champ en cause.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {path}")

    try:
        with path.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
    except json.JSONDecodeError as error:
        raise ProcedureLoadError(
            f"JSON invalide dans « {path.name} » : {error.msg} "
            f"(ligne {error.lineno}, colonne {error.colno})."
        ) from error
    except UnicodeDecodeError as error:
        raise ProcedureLoadError(
            f"Encodage illisible dans « {path.name} » : "
            "le fichier doit être enregistré en UTF-8."
        ) from error

    if not isinstance(data, list):
        raise ProcedureLoadError(
            f"« {path.name} » doit contenir une liste de procédures "
            f"(un tableau JSON), pas un objet de type "
            f"{type(data).__name__}."
        )

    procedures: list[Procedure] = []
    problems: list[str] = []

    for index, item in enumerate(data):
        try:
            procedures.append(Procedure.model_validate(item))
        except ValidationError as error:
            problems.extend(_format_validation_error(index, item, error))

    if problems:
        shown = problems[:MAX_REPORTED_ERRORS]
        hidden = len(problems) - len(shown)

        message = (
            f"« {path.name} » contient {len(problems)} erreur(s) "
            "de validation :\n- " + "\n- ".join(shown)
        )
        if hidden > 0:
            message += f"\n- … et {hidden} autre(s)."

        raise ProcedureLoadError(message)

    return procedures
