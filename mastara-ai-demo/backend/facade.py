"""Seuls les appels de cette façade sont destinés à l'interface."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from backend import accounts, analysis
from backend.contracts import (
    CatalogAnalysis, Draft, EngineStatus, ExtractionError, ExtractionResult,
    HistoryRow, PendingProcedure, ProcedureData, ProcedureRecord, Published, ReviewLine,
    ReviewStatus, Role, SampleInfo, StorageError, User, ValidationReport,
)
from modules.m1_extraction import catalog as m1
from modules.m1_extraction.review import apply_edits as apply_m1_edits
from modules.m1_extraction.service import process_pdf
from modules.m1_extraction.status import ollama_status, tesseract_status
from modules.m1_extraction.validator import validate_procedures as validate_m1
from modules.m3_verification.catalog import Catalog
from backend import central, official
from modules.m3_verification.models import M3Procedure, VerificationResult


def register(email: str, password: str, name: str) -> None:
    accounts.register(email, password, name)


def login(email: str, password: str) -> str:
    return accounts.login(email, password)


def require(token: str, role: Role | None = None, *, renew: bool = True) -> User:
    return accounts.require(token, role, renew=renew)


def logout(token: str) -> None:
    accounts.logout(token)


def load_catalog(token: str) -> Catalog:
    """Catalogue central. L'administrateur voit les 20 fiches, le citoyen les seules fiches validées."""
    role = require(token)["role"]
    found = official.catalog()
    if role != "admin":
        found.procedures = [p for p in found.procedures if p.status == "validated"]
    return found


def pending_procedures(token: str) -> list[PendingProcedure]:
    """Démarches connues mais pas encore validées : intitulé et lien officiel, sans liste de pièces."""
    require(token)
    return [{"procedure_id": p.procedure_id, "title": p.name, "name_ar": p.name_ar,
             "administration": p.administration, "url": p.source_url}
            for p in official.catalog().procedures if p.status == "draft"]


def correction(token: str, procedure_id: str) -> dict:
    """{revision, changes, original, current} : de quoi remplir le formulaire de correction."""
    return central.correction(token, procedure_id)


def correct(token: str, procedure_id: str, changes: dict, *, note: str, reference: str,
            expected_revision: str) -> M3Procedure:
    """Corrige une fiche sans toucher à l'original. Elle redevient un brouillon."""
    return central.correct(token, procedure_id, changes, note=note, reference=reference,
                           expected_revision=expected_revision)


def validate_ready(token: str, note: str) -> list[str]:
    """Valide les brouillons que rien ne bloque ; renvoie leurs identifiants."""
    return central.validate_ready(token, note)


def journal(token: str, procedure_id: str | None = None) -> list[dict]:
    """Trace des corrections, décisions et prérequis attestés."""
    return central.journal(token, procedure_id)


def official_record(token: str, procedure_id: str) -> dict:
    """Preuve d'origine. Un citoyen ne l'obtient que pour une fiche publiée."""
    role, details = require(token)["role"], official.snapshot()[1]
    if role != "admin" and details[procedure_id][0].status != "validated":
        raise KeyError(procedure_id)
    return official.record(procedure_id, details)


def official_m1(token: str, procedure_id: str) -> ProcedureData:
    require(token, "admin")
    return official.as_m1(procedure_id)


def save_result(token: str, result: VerificationResult) -> None:
    require(token, "citizen")
    item = official.catalog().get("catalog:" + result.procedure_id)
    if (not item or item.status != "validated" or result.contains_fictional_documents or item.name != result.procedure_name
            or item.source_url != result.procedure_source_url):
        raise ValueError("Seuls les bilans établis sur une fiche validée sont enregistrables.")
    accounts.save_result(token, result)


def history(token: str) -> list[HistoryRow]:
    rows = accounts.history(token)
    if not rows:
        return []
    names = {p.name for p in official.catalog().procedures}
    return [row for row in rows if row["procedure"] in names]


def clear_history(token: str) -> None:
    accounts.clear_history(token)


def m1_status(token: str) -> EngineStatus:
    require(token, "admin")
    llm, llm_message = ollama_status()
    ocr, ocr_message = tesseract_status()
    return {"llm": {"ok": llm, "message": llm_message},
            "ocr": {"ok": ocr, "message": ocr_message}}


def extract_pdf(token: str, filename: str, content: bytes) -> ExtractionResult:
    require(token, "admin")
    try:
        return process_pdf(content, filename)
    except (ExtractionError, StorageError):
        raise
    except Exception as error:
        raise ExtractionError("Extraction impossible.") from error


def validate_procedures(token: str, procedures: list[ProcedureData]) -> ValidationReport:
    require(token, "admin")
    if not isinstance(procedures, list):
        raise ValueError("Une liste de procédures est attendue.")
    return validate_m1(procedures)


def list_drafts(token: str) -> list[Draft]:
    require(token, "admin")
    return m1.list_drafts()


def list_published(token: str) -> list[Published]:
    require(token, "admin")
    return m1.list_published()


def add_drafts(token: str, procedures: list[ProcedureData]) -> list[Draft]:
    require(token, "admin")
    return m1.add_drafts(procedures)


def apply_edits(token: str, procedure: ProcedureData, edits: dict) -> ProcedureData:
    """Prépare les corrections M1 en mémoire avant leur éventuelle publication."""
    require(token, "admin")
    if not isinstance(procedure, dict) or not isinstance(edits, dict):
        raise ValueError("La procédure et les corrections doivent être des objets JSON.")
    if "documents" in edits:
        documents = edits["documents"]
        original = procedure.get("required_documents", [])
        if (not isinstance(documents, list) or not isinstance(original, list)
                or any(not isinstance(row, dict) or not isinstance(row.get("id"), (str, type(None)))
                       for row in [*documents, *original])):
            raise ValueError("Les pièces doivent être des objets avec des identifiants textuels.")
    result = apply_m1_edits(procedure, edits)
    if "prerequisites" in edits:
        prerequisites = edits["prerequisites"]
        if not isinstance(prerequisites, list) or not all(
            isinstance(value, str) and value.strip() for value in prerequisites
        ):
            raise ValueError("Les prérequis doivent être une liste d’identifiants non vides.")
        result["prerequisites"] = list(prerequisites)
    return result


def publish(token: str, procedure: ProcedureData, *, draft_id: str | None = None,
            expected_revision: str | None = None) -> Published:
    require(token, "admin")
    return m1.publish(procedure, draft_id=draft_id, expected_revision=expected_revision)


def update_published(token: str, procedure_id: str, procedure: ProcedureData, *,
                     expected_revision: str) -> Published:
    require(token, "admin")
    return m1.update_published(procedure_id, procedure, expected_revision=expected_revision)


def unpublish(token: str, procedure_id: str, *, expected_revision: str) -> Draft:
    require(token, "admin")
    return m1.unpublish(procedure_id, expected_revision=expected_revision)


def remove_procedure(token: str, procedure_id: str, *, expected_revision: str) -> bool:
    require(token, "admin")
    return m1.remove_versioned(procedure_id, expected_revision=expected_revision)


def inspect_catalog(token: str, validated_only: bool = False) -> CatalogAnalysis:
    require(token, "admin")
    return analysis._analyze_catalog(validated_only)


def list_samples(token: str) -> list[SampleInfo]:
    require(token, "admin")
    return []


def inspect_sample(token: str, key: str) -> CatalogAnalysis:
    require(token, "admin")
    raise KeyError(key)


def record_link(token: str, dependent: str, prerequisite: str, *,
                reference: str, excerpt: str, withdraw: bool = False) -> None:
    analysis.record_link(token, dependent, prerequisite, reference, excerpt, withdraw=withdraw)


def _annex(path: Path | None, prefix: str, key: str) -> list[dict]:
    if path is None:
        raise StorageError("Catalogue principal indisponible.")
    annex = path.with_name(prefix + path.name.removeprefix("procedures"))
    try:
        rows = json.loads(annex.read_text(encoding="utf-8-sig"))[key]
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise StorageError(f"{annex.name} : annexe indisponible ou illisible.") from error
    return rows


def procedure_record(token: str, procedure_id: str) -> ProcedureRecord:
    require(token, "admin")
    catalog = official.catalog()
    item = catalog.get("catalog:" + procedure_id)
    if item is None:
        raise KeyError(procedure_id)
    messages = []
    values = {}
    for prefix, key in (("metadata", "records"), ("sources", "sources")):
        try:
            rows = _annex(catalog.path, prefix, key)
        except StorageError as error:
            messages.append(str(error))
            rows = []
        values[prefix] = next((row for row in rows if row.get("procedure_id") == procedure_id), {})
    details, sources = values["metadata"], values["sources"]
    return {
        "procedure_id": procedure_id, "laws": details.get("laws"),
        "fingerprint": details.get("fingerprint"), "open_data": details.get("open_data"),
        "source_url": str(item.source_url) if item.source_url else None,
        "references": {**sources, **{key: details[key] for key in ("reference", "method", "retrieved")
                                     if key in details}},
        "messages": messages,
    }


def _review_line(item: M3Procedure, decision: dict, source: dict, position: int) -> ReviewLine:
    canonical = json.dumps(
        {"procedure": item.procedure_id, "source": source, "decision": decision},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    revision = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "procedure_id": item.procedure_id, "line_id": f"{revision}:{position}",
        "source_revision": revision, "line": decision.get("line"),
        "text": source.get("original_condition") or source.get("name") or "",
        "decision": decision["decision"], "reason": decision.get("reason"),
        "url": decision.get("url") or (str(item.source_url) if item.source_url else None),
    }


def list_review_lines(token: str, procedure_id: str | None = None) -> list[ReviewLine]:
    require(token, "admin")
    catalog, details = official.snapshot()
    if not details and catalog.messages:
        raise StorageError(" ".join(catalog.messages))
    # Une annexe corrompue doit rester visible, même après une revue complémentaire.
    _annex(catalog.path, "review", "initial_review")
    lines = []
    for key in ([procedure_id] if procedure_id is not None else details):
        item = details[key][0]
        record = official.record(key, details)
        for doc in record["documents"]:
            if doc["status"] == "heading":
                continue
            decision = {"line": doc["line"], "reason": doc["reason"],
                        "decision": "structuree" if doc["status"] == "structured" else "validation_humaine"}
            source = {**doc, "name": doc["text"], "fingerprint": record["fingerprint"]}
            lines.append(_review_line(item, decision, source, doc["line"]))
    return lines


def blockers_of(item: M3Procedure) -> list[str]:
    """Points bloquants d'une fiche déjà chargée, selon la même règle que `review`."""
    return central.blockers(item)


def review_blockers(token: str, procedure_id: str) -> list[str]:
    return accounts.review_blockers(token, procedure_id)


def review(token: str, procedure_id: str, status: ReviewStatus, note: str) -> M3Procedure:
    return accounts.review(token, procedure_id, status, note)
