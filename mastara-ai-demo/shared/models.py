from enum import Enum
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


# Configuration commune à tous les modèles
class BaseDataModel(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )


# --------------------------------------------------
# 1. SOURCE DOCUMENTAIRE
# --------------------------------------------------

class Source(BaseDataModel):
    filename: str
    pages: list[int] = Field(default_factory=list)
    excerpt: str | None = None


# --------------------------------------------------
# 2. CONDITIONS D'UNE PROCEDURE
# --------------------------------------------------

class Condition(BaseDataModel):
    field: str
    operator: str
    value: Any = None
    text: str = Field(validation_alias=AliasChoices("text", "explanation"))
    source: Source | None = None


# --------------------------------------------------
# 3. STATUTS ET TYPES
# --------------------------------------------------

class ProcedureStatus(str, Enum):
    DRAFT = "draft"
    VALIDATED = "validated"


class DocumentStatus(str, Enum):
    VALID = "valid"
    MISSING = "missing"
    EXPIRED = "expired"
    UNVERIFIABLE = "unverifiable"
    INCONSISTENT = "inconsistent"


class AnomalyType(str, Enum):
    CIRCULAR_DEPENDENCY = "circular_dependency"
    VALIDITY_CONFLICT = "validity_conflict"
    DEADLINE_CONFLICT = "deadline_conflict"
    CONDITION_CONFLICT = "condition_conflict"


class AnomalySeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AnomalyStatus(str, Enum):
    OPEN = "open"
    RESOLVED = "resolved"


# --------------------------------------------------
# 4. DOCUMENTS EXIGES PAR UNE PROCEDURE
# --------------------------------------------------

class RequiredDocument(BaseDataModel):
    id: str
    name: str
    mandatory: bool = True

    # Anciennete maximale autorisee au depot
    validity_days: int | None = Field(default=None, ge=0)

    # Procedure qui delivre le document, si applicable
    issued_by_procedure_id: str | None = None

    # Organisme qui delivre le document
    issuing_authority: str | None = None

    source: Source | None = None


# --------------------------------------------------
# 5. PROCEDURE ADMINISTRATIVE
# --------------------------------------------------

class Procedure(BaseDataModel):
    id: str
    name: str
    description: str | None = None
    organism: str | None = None

    # IDs des procedures a realiser avant celle-ci
    prerequisites: list[str] = Field(default_factory=list)

    required_documents: list[RequiredDocument] = Field(
        default_factory=list
    )

    conditions: list[Condition] = Field(
        default_factory=list
    )

    # Duree estimee de traitement
    processing_days: int | None = Field(default=None, ge=0)

    # Delai maximal reglementaire
    deadline_days: int | None = Field(default=None, ge=0)

    status: ProcedureStatus = ProcedureStatus.DRAFT

    source: Source | None = None


# --------------------------------------------------
# 6. ANOMALIES DETECTEES PAR M2
# --------------------------------------------------

class Anomaly(BaseDataModel):
    id: str
    type: AnomalyType
    severity: AnomalySeverity

    procedure_ids: list[str] = Field(
        default_factory=list
    )

    description: str
    evidence: list[str] = Field(
        default_factory=list
    )

    source: Source | None = None

    status: AnomalyStatus = AnomalyStatus.OPEN


# --------------------------------------------------
# 7. VERIFICATION D'UNE PIECE PAR M3
# --------------------------------------------------

class DocumentCheck(BaseDataModel):
    # Identifiant commun du type de document
    document_id: str | None = None

    filename: str | None = None
    detected_type: str | None = None

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1
    )

    extracted_fields: dict[str, Any] = Field(
        default_factory=dict
    )

    mandatory: bool = True
    status: DocumentStatus


# --------------------------------------------------
# 8. RESULTAT GLOBAL DE VERIFICATION
# --------------------------------------------------

class VerificationResult(BaseDataModel):
    dossier_id: str

    # Procedure verifiee (exemple 6.3 du cahier des charges)
    procedure_id: str | None = None
    contract_version: str = "1.0"

    completeness: float = Field(
        ge=0,
        le=100
    )

    documents: list[DocumentCheck] = Field(
        default_factory=list
    )

    unmatched_files: list[str] = Field(
        default_factory=list
    )

    recommendations: list[str] = Field(
        default_factory=list
    )
