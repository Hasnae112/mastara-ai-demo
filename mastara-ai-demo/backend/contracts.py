"""Types échangés entre la façade et l'interface."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, TypeAlias, TypedDict

if TYPE_CHECKING:
    from networkx import DiGraph
    from modules.m2_analyse.analyzer import AnalysisResult

Role = Literal["admin", "citizen"]
ReviewStatus = Literal["draft", "validated", "rejected"]
ProcedureData: TypeAlias = dict[str, Any]


class PublicationError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


class ExtractionError(Exception):
    def __init__(self, message: str, status_code: int = 500):
        self.status_code = status_code
        super().__init__(message)


class ConflictError(ValueError):
    """La version attendue a changé depuis la lecture."""


class StorageError(ValueError):
    """Le stockage est indisponible ou son contenu empêche l'opération."""


class User(TypedDict):
    id: int
    email: str
    name: str
    role: Role
    expires_at: float


class HistoryRow(TypedDict):
    created: str
    procedure: str
    score: int | None
    summary: str


class Published(TypedDict):
    revision: str
    procedure: ProcedureData


class Draft(Published):
    draft_id: str


class EngineHealth(TypedDict):
    ok: bool
    message: str


class EngineStatus(TypedDict):
    llm: EngineHealth
    ocr: EngineHealth


class ValidationResult(TypedDict):
    valid: bool
    errors: list[str]
    warnings: list[str]


class ValidationReport(TypedDict):
    total: int
    valid: int
    invalid: int
    results: list[ValidationResult]


class ExtractionResult(TypedDict):
    success: bool
    filename: str
    pages_processed: int
    pages_ocr: int
    character_count: int
    extraction_method: str
    page_methods: Any
    extraction: dict[str, Any]
    validation: ValidationReport
    saved_to: str | None


class SampleInfo(TypedDict):
    key: str
    label: str


class PendingProcedure(TypedDict):
    procedure_id: str
    title: str
    name_ar: str | None
    administration: str
    url: str


class ProcedureRecord(TypedDict):
    procedure_id: str
    laws: Any
    fingerprint: str | None
    open_data: Any
    source_url: str | None
    references: dict[str, Any]
    messages: list[str]


class ReviewLine(TypedDict):
    procedure_id: str
    line_id: str
    source_revision: str
    line: int | None
    text: str
    decision: str
    reason: str | None
    url: str | None


@dataclass
class CatalogAnalysis:
    result: AnalysisResult
    summary: dict[str, Any]
    relations: DiGraph
    messages: list[str]
    partial: bool
    fictional: bool
