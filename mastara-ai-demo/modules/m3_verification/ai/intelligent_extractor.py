"""Extraction des informations, avec leur preuve et leur origine.

Trois origines, jamais confondues :
- `lecture` : valeur lue par les règles, seule capable de faire valider une pièce ;
- `ia`      : valeur proposée par le modèle local, présente mot pour mot dans le document ;
- `declare` : valeur corrigée par le citoyen.

Les deux dernières servent aux alertes et peuvent révéler un problème, mais une pièce dont
la conformité en dépend reste « non vérifiable ». Une information absente reste inconnue.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, ValidationError

from ..models import ExtractedFields, FieldValue
from ..textutils import fold, squash

FIELD_LABELS = {
    "person_name": "Nom et prénom", "birth_date": "Date de naissance",
    "id_number": "Numéro du document", "address": "Adresse",
    "issue_date": "Date de délivrance", "expiry_date": "Date d'expiration",
    "authority": "Administration émettrice",
}
DATE_FIELDS = ("birth_date", "issue_date", "expiry_date")


def show_value(value: Any) -> str:
    return value.strftime("%d/%m/%Y") if isinstance(value, date) else str(value)


def parse_date(text: str) -> Optional[date]:
    """Date unique contenue dans un texte (tous formats reconnus par l'extracteur)."""
    from ..extractor import find_dates
    dates = find_dates(text)
    return dates[0] if len(dates) == 1 else None


# --------------------------------------------------------------------------- preuves

def locate(value: Any, pages: list[str]) -> tuple[Optional[int], Optional[str]]:
    """Page et ligne où figure une valeur ; (None, None) si elle n'est pas dans le document."""
    from ..extractor import find_dates
    wanted = None if isinstance(value, date) else re.sub(r"\s", "", squash(str(value)))
    for number, text in enumerate(pages, 1):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for index, line in enumerate(lines):
            if isinstance(value, date):
                found = value in find_dates(line)
            else:
                found = bool(wanted) and wanted in re.sub(r"\s", "", squash(line))
            if found:
                excerpt = line if len(line) > 14 or not index else f"{lines[index - 1]} {line}"
                return number, " ".join(excerpt.split())[:160]
    # Nom et prénom peuvent être sur deux lignes
    if wanted and not isinstance(value, date):
        words = squash(str(value)).split()
        for number, text in enumerate(pages, 1):
            if len(words) > 1 and all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", squash(text))
                                      for w in words):
                lines = [line.strip() for line in text.splitlines()
                         if any(w in squash(line).split() for w in words)]
                return number, " / ".join(dict.fromkeys(lines))[:160]
    return None, None


def describe(fields: ExtractedFields, pages: list[str]) -> list[FieldValue]:
    output = []
    for name, label in FIELD_LABELS.items():
        value = getattr(fields, name)
        if value is None:
            continue
        origin = fields.origins.get(name, "lecture")
        page, excerpt = locate(value, pages) if origin != "declare" else (None, None)
        output.append(FieldValue(name=name, label=label, value=show_value(value), origin=origin,
                                 page=page, excerpt=excerpt))
    return output


# ------------------------------------------------------------------------ corrections

def apply_values(fields: ExtractedFields, values: dict[str, str], origin: str) -> ExtractedFields:
    """Applique des valeurs corrigées ou proposées ; "" signifie « la valeur lue est fausse »."""
    update: dict[str, Any] = {}
    origins = dict(fields.origins)
    for name, raw in values.items():
        if name not in FIELD_LABELS:
            continue
        raw = str(raw or "").strip()
        value: Any = raw or None
        if raw and name in DATE_FIELDS:
            value = parse_date(raw)
            if value is None:
                continue  # saisie incomprise : on garde la lecture
        elif raw and name == "id_number":
            value = re.sub(r"[^A-Z0-9]", "", fold(raw).upper()) or None
        if value == getattr(fields, name):
            continue
        update[name], origins[name] = value, origin
    return fields.model_copy(update={**update, "origins": origins}) if update else fields


# ----------------------------------------------------------------------- modèle local

class _Extraction(BaseModel):
    """Schéma imposé au modèle ; tout champ peut rester nul."""
    person_name: Optional[str] = None
    birth_date: Optional[str] = None
    id_number: Optional[str] = None
    address: Optional[str] = None
    issue_date: Optional[str] = None
    expiry_date: Optional[str] = None
    authority: Optional[str] = None


def extract_with_llm(pages: list[str], fields: ExtractedFields, llm) -> dict[str, str]:
    """Propose les champs que les règles n'ont pas lus. Rien n'est envoyé hors de la machine.

    Chaque valeur doit se retrouver dans le document : le modèle ne peut rien ajouter.
    """
    from .prompts import EXTRACT
    missing = [n for n in FIELD_LABELS if getattr(fields, n) is None]
    text = "\n".join(pages)[:3500]
    if not missing or not text.strip():
        return {}
    raw = llm.chat_json(
        [{"role": "system", "content": EXTRACT},
         {"role": "user", "content": f"<document>\n{text}\n</document>\nChamps à chercher : "
                                     + ", ".join(missing)}],
        _Extraction.model_json_schema(), max_tokens=260)
    try:
        proposal = _Extraction.model_validate(raw or {})
    except ValidationError:
        return {}
    output = {}
    for name in missing:
        value = (getattr(proposal, name) or "").strip()
        parsed = parse_date(value) if value and name in DATE_FIELDS else value
        if name == "id_number" and not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9/ -]{4,20}", value):
            continue  # un modèle a déjà proposé une adresse à la place d'un numéro
        if parsed and locate(parsed, pages)[0] is not None:
            output[name] = show_value(parsed)
    if output.get("address") == (output.get("authority") or fields.authority):
        output.pop("address", None)  # un modèle recopie parfois l'administration dans l'adresse
    return output
