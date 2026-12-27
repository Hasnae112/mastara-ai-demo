"""Seul accès de l'interface au backend : `backend.facade`, avec le jeton de la session.

Les erreurs du backend deviennent `ServiceError`, affichable telle quelle. `PermissionError` n'est
pas convertie : `ui.app` l'intercepte et redemande une connexion.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import streamlit as st

from backend import facade
from backend.contracts import CatalogAnalysis, ConflictError, Draft, ExtractionError, Published
from modules.m3_verification import presentation as show
from modules.m3_verification.catalog import Catalog
from modules.m3_verification.models import M3Procedure, VerificationResult

ROOT = Path(__file__).resolve().parents[1]


class ServiceError(RuntimeError):
    """Échec d'un service ; le message et les détails sont affichables tels quels."""

    def __init__(self, message: str, details: Optional[list[str]] = None):
        super().__init__(message)
        self.details = details or []


def token() -> str:
    return st.session_state.get("token") or ""


def _call(function: Callable, *args: Any, **kwargs: Any) -> Any:
    try:
        return function(token(), *args, **kwargs)
    except PermissionError:
        raise
    except ConflictError as error:
        raise ServiceError("Cette fiche a changé depuis son ouverture. Rechargez-la avant de l'enregistrer.",
                           [str(error)]) from error
    except KeyError as error:
        raise ServiceError(f"Élément introuvable : {error.args[0] if error.args else ''}") from error
    except (ValueError, ExtractionError, OSError) as error:
        details = getattr(error, "errors", None)
        details = [str(d) for d in details] if isinstance(details, list) else []
        raise ServiceError("La procédure est refusée." if details else str(error), details) from error


def protected(produce: Callable) -> Callable:
    """Fichier créé au clic, après contrôle du jeton : une page restée ouverte ne suffit pas."""
    key = token()

    def serve():
        facade.require(key, renew=False)
        return produce()
    return serve


# ------------------------------------------------------------------ catalogue (lecture)

def catalog() -> Catalog:
    found = _call(facade.load_catalog)
    st.session_state.m3_official = [p.procedure_id for p in found.procedures if p.source == "idarati"]
    return found


def real_procedures(source: Catalog) -> list[M3Procedure]:
    """Fiches officielles d'Idarati.ma, seules comptées dans les indicateurs."""
    return [p for p in source.procedures if show.kind(p) == "idarati"]


def record(procedure_id: str) -> dict:
    return _call(facade.procedure_record, procedure_id)


def official_record(procedure_id: str) -> dict:
    """Preuve d'origine d'une fiche Idarati : empreinte, date de contrôle, état de chaque ligne."""
    return _call(facade.official_record, procedure_id)


def official_m1(procedure_id: str) -> dict:
    """La même fiche au format de M1, avec la source de chaque pièce."""
    return _call(facade.official_m1, procedure_id)


def review_lines(procedure_id: Optional[str] = None) -> list[dict]:
    return _call(facade.list_review_lines, procedure_id)


def to_decide(lines: list[dict]) -> list[dict]:
    return [line for line in lines if line["decision"] != "structuree"]


def blockers_of(procedure: M3Procedure) -> list[str]:
    return facade.blockers_of(procedure)


def validate_ready(note: str) -> list[str]:
    return _call(facade.validate_ready, note)


def correction(procedure_id: str) -> dict:
    return _call(facade.correction, procedure_id)


def correct(procedure_id: str, changes: dict, note: str, reference: str, revision: str) -> M3Procedure:
    return _call(facade.correct, procedure_id, changes, note=note, reference=reference, expected_revision=revision)


def journal(procedure_id: Optional[str] = None) -> list[dict]:
    """Corrections, décisions et prérequis attestés, avec leur auteur."""
    return _call(facade.journal, procedure_id)


def pending_procedures() -> list[dict]:
    """Démarches pas encore validées : intitulé et lien officiel seulement."""
    return _call(facade.pending_procedures)


def review(procedure_id: str, status: str, note: str) -> M3Procedure:
    return _call(facade.review, procedure_id, status, note)


QUALITY_FIELDS = {
    "administration": "Administration", "description": "Description", "name_ar": "Intitulé arabe",
    "fees": "Frais", "delay": "Délai", "deposit": "Lieu de dépôt", "beneficiaries": "Bénéficiaires",
    "category": "Catégorie", "source_url": "Lien vers la source", "consulted_on": "Date de consultation"}


def filled_fields(procedure: M3Procedure) -> dict[str, bool]:
    return {name: bool(getattr(procedure, name)) for name in QUALITY_FIELDS}


def quality(procedure: M3Procedure) -> int:
    """Part des dix renseignements attendus qui figurent dans la fiche."""
    filled = filled_fields(procedure)
    return round(100 * sum(filled.values()) / len(filled))


# ------------------------------------------------------------------ historique du citoyen

def save_result(result: VerificationResult) -> None:
    _call(facade.save_result, result)


def history() -> list[dict]:
    return _call(facade.history)


def clear_history() -> None:
    _call(facade.clear_history)


# ------------------------------------------------------------------ M1

def m1_status(refresh: bool = False) -> dict:
    """État d'Ollama et de Tesseract, gardé dans la session : le contrôle prend quelques secondes."""
    if refresh or "ui_m1_status" not in st.session_state:
        status = _call(facade.m1_status)
        st.session_state.ui_m1_status = {
            name: {**part, "message": part["message"].replace("`", "")} for name, part in status.items()}
    return st.session_state.ui_m1_status


def extract_pdf(filename: str, content: bytes) -> dict:
    return _call(facade.extract_pdf, filename, content)


def validate(procedures: list[dict]) -> dict:
    return _call(facade.validate_procedures, procedures)


def drafts() -> list[Draft]:
    return _call(facade.list_drafts)


def published() -> list[Published]:
    return _call(facade.list_published)


def add_drafts(procedures: list[dict]) -> list[Draft]:
    return _call(facade.add_drafts, procedures)


def edited(procedure: dict, edits: dict) -> dict:
    return _call(facade.apply_edits, procedure, edits)


def publish(procedure: dict, edits: dict, draft: Optional[Draft] = None) -> Published:
    known = {"draft_id": draft["draft_id"], "expected_revision": draft["revision"]} if draft else {}
    return _call(facade.publish, edited(procedure, edits), **known)


def update(item: Published, edits: dict) -> Published:
    return _call(facade.update_published, item["procedure"]["id"], edited(item["procedure"], edits),
                 expected_revision=item["revision"])


def unpublish(item: Published) -> Draft:
    return _call(facade.unpublish, item["procedure"]["id"], expected_revision=item["revision"])


def remove(item: Published) -> bool:
    return _call(facade.remove_procedure, item["procedure"]["id"], expected_revision=item["revision"])


def parse_procedures(raw: bytes) -> list[dict]:
    """Lit un JSON de procédures : une liste, ou un objet avec la clé « procedures »."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as error:
        raise ServiceError("Ce fichier n'est pas un JSON lisible (UTF-8 attendu).") from error
    if isinstance(data, dict):
        data = data.get("procedures")
    if not isinstance(data, list) or not data or not all(isinstance(i, dict) for i in data):
        raise ServiceError("Le fichier doit contenir une liste non vide de procédures.")
    return data


def _editable_document(row: dict) -> bool:
    days = row.get("validity_days")
    return (isinstance(row.get("name") or "", str) and isinstance(row.get("id") or "", str)
            and isinstance(row.get("mandatory", True), bool)
            and (days is None or (isinstance(days, int) and not isinstance(days, bool) and 0 < days <= 36500)))


def structure_problems(procedure: dict) -> list[str]:
    """Défauts qui empêcheraient d'ouvrir la procédure dans le formulaire."""
    problems = []
    for name, label in (("required_documents", "Pièces"), ("conditions", "Conditions")):
        rows = procedure.get(name, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            problems.append(f"{label} : une liste d'objets est attendue.")
            continue
        if any(not isinstance(r.get("source") or {}, dict) for r in rows):
            problems.append(f"{label} : une source est mal formée.")
        if name == "required_documents" and not all(map(_editable_document, rows)):
            problems.append("Pièces : nom en texte, « mandatory » vrai ou faux et « validity_days » en jours "
                            "entiers sont attendus.")
    prerequisites = procedure.get("prerequisites", [])
    if not isinstance(prerequisites, list) or not all(isinstance(p, str) for p in prerequisites):
        problems.append("Prérequis : une liste d'identifiants est attendue.")
    if not isinstance(procedure.get("source") or {}, dict):
        problems.append("Source : un objet est attendu.")
    for name in ("name", "organism", "description"):
        if not isinstance(procedure.get(name) or "", str):
            problems.append(f"Champ « {name} » : un texte est attendu.")
    for name in ("processing_days", "deadline_days"):
        value = procedure.get(name)
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 3650):
            problems.append(f"Champ « {name} » : un nombre de jours est attendu.")
    return problems


def document_references() -> list[dict]:
    """Référentiel commun des pièces (shared/pieces_reference.json)."""
    try:
        data = json.loads((ROOT / "shared" / "pieces_reference.json").read_text("utf-8-sig"))
    except (OSError, ValueError):
        return []
    return [r for r in data.get("documents", []) if isinstance(r, dict) and r.get("id")]


# ------------------------------------------------------------------ M2

NO_ORGANISM = "Administration non précisée"


@dataclass
class Analysis:
    """Résultat de M2 prêt à afficher. Aucune valeur n'est recalculée ici."""
    nodes: list[dict]          # {id, name, status, organism}
    edges: list[list[str]]     # [prérequis, procédure qui en dépend]
    anomalies: list[dict]
    unresolved: list[list[str]]
    excluded: list[list[str]]
    links: list[dict]          # rapprochements relevés, sans valeur de prérequis
    proofs: list[dict]         # prérequis attestés : référence et extrait
    messages: list[str]
    partial: bool
    controls: list[dict]       # {controle, effectue, compares, detail}

    @property
    def coverage(self) -> str:
        """« 1 contrôle possible sur 5 » : un zéro ne vaut que pour ce qui a été contrôlé."""
        done = sum(c["effectue"] for c in self.controls)
        return f"{done} contrôle(s) possible(s) sur {len(self.controls)}"

    @property
    def can_find_loops(self) -> bool:
        return bool(self.edges or self.unresolved)

    @property
    def cycles(self) -> list[dict]:
        return [a for a in self.anomalies if a["type"] == "circular_dependency"]


def _display(analysis: CatalogAnalysis) -> Analysis:
    result, graph = analysis.result, analysis.result.graph
    return Analysis(
        nodes=[{"id": key, "name": data["name"], "status": data["status"],
                "organism": data["procedure"].organism or NO_ORGANISM} for key, data in graph.nodes(data=True)],
        edges=[[a, b] for a, b in graph.edges()],
        anomalies=[a.model_dump(mode="json") for a in result.anomalies],
        unresolved=[list(p) for p in result.unresolved_prerequisites],
        excluded=[list(p) for p in result.excluded_prerequisites],
        links=analysis.summary.get("rapprochements", []), proofs=analysis.summary.get("justificatifs", []),
        messages=list(analysis.messages), partial=analysis.partial,
        controls=analysis.summary.get("controles", []))


def analyze(validated_only: bool = False) -> Analysis:
    """Analyse M2 des fiches officielles."""
    return _display(_call(facade.inspect_catalog, validated_only))


def record_link(dependent: str, prerequisite: str, reference: str = "", excerpt: str = "",
                withdraw: bool = False) -> None:
    _call(facade.record_link, dependent, prerequisite, reference=reference, excerpt=excerpt,
          withdraw=withdraw)
