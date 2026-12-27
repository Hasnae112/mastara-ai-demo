"""Modèles internes du module M3.

`shared/models.py` (commun à l'équipe) n'est jamais modifié : `adapters.py` fait le
pont. `VerificationResult` respecte l'exemple 6.3 du cahier des charges
(procedure_id, completeness, documents, recommendations) et y ajoute des détails.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal["valid", "missing", "expired", "unverifiable", "inconsistent"]

STATUS_LABELS: dict[str, str] = {
    "valid": "Conforme",
    "missing": "Manquant",
    "expired": "Expiré",
    "unverifiable": "À vérifier",
    "inconsistent": "Incohérent",
}

DISCLAIMER = (
    "Ce rapport constitue une aide à la préparation de votre dossier et ne remplace "
    "pas la décision de l'administration compétente."
)


class Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore")


class M3Condition(Lenient):
    field: str = Field(min_length=1)
    operator: str = "eq"
    value: Any = None
    explanation: Optional[str] = None


class M3Question(Lenient):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    options: list[str] = Field(default_factory=list)
    option_labels: dict[str, str] = Field(default_factory=dict)
    help: Optional[str] = None
    show_if: Optional[M3Condition] = None

    @field_validator("options", mode="before")
    @classmethod
    def _options(cls, value):
        names = {True: "oui", False: "non"}
        return [names[v] if isinstance(v, bool) else str(v) for v in value or []]


class M3Document(Lenient):
    document_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    mandatory: bool = True
    condition: Optional[M3Condition] = None
    validity_days: Optional[int] = Field(default=None, gt=0)
    # Extension M3 : "same_year" = l'acte doit dater de l'année de référence.
    date_rule: Optional[Literal["same_year"]] = None
    issuing_authority: Optional[str] = None
    help: Optional[str] = None
    abridged: bool = False  # l'énoncé du catalogue est coupé
    doc_type: str = ""  # type reconnu par le classificateur, déduit par l'adaptateur


class M3Notice(Lenient):
    message: str
    condition: Optional[M3Condition] = None
    blocking: bool = False  # True : situation non couverte par la source


class UnconfirmedItem(Lenient):
    """Pièce citée par la source, trop ambiguë pour être contrôlée."""
    name: str                      # intitulé lisible, sans coupure
    detail: Optional[str] = None   # texte le plus complet dont on dispose, s'il en dit plus
    reason: Optional[str] = None   # pourquoi elle reste à confirmer
    abridged: bool = False         # l'énoncé du catalogue est coupé


class UnconfirmedGroup(Lenient):
    context: Optional[str] = None  # « En cas de changement d'adresse »
    condition: Optional[M3Condition] = None
    items: list[UnconfirmedItem] = Field(default_factory=list)


IDARATI_METADATA_WARNING = (
    "Annexe Idarati des pièces indisponible ou illisible. "
    "La liste des pièces doit être confirmée auprès de l’administration."
)


class M3Procedure(Lenient):
    procedure_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = ""
    administration: str = ""
    source: str = "demo"
    source_url: Optional[str] = None
    source_detail: Optional[str] = None
    status: str = "draft"
    questions: list[M3Question] = Field(default_factory=list)
    documents: list[M3Document] = Field(default_factory=list)
    notices: list[M3Notice] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    idarati_metadata_available: bool = False
    # Pièces citées par la source mais trop ambiguës pour être contrôlées.
    unconfirmed: list[str] = Field(default_factory=list)
    unconfirmed_groups: list[UnconfirmedGroup] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # réserves relevées sur la source
    origin: str = "demo"  # catalog | m1 | demo
    reference_only: bool = False  # simple lien : aucune pièce reproduite, rien à vérifier
    # Renseignements de la source, affichés tels quels ; None = non communiqué.
    name_ar: Optional[str] = None
    category: Optional[str] = None
    beneficiaries: Optional[str] = None
    fees: Optional[str] = None
    delay: Optional[str] = None
    deposit: Optional[str] = None
    consulted_on: Optional[str] = None

    @field_validator("description", "administration", mode="before")
    @classmethod
    def _none_to_empty(cls, value):
        return value or ""

    @property
    def is_demo(self) -> bool:
        return self.source == "demo"


class CitizenProfile(Lenient):
    last_name: str = ""
    first_name: str = ""
    id_number: str = ""
    answers: dict[str, Any] = Field(default_factory=dict)

    @property
    def full_name(self) -> str:
        return f"{self.last_name} {self.first_name}".strip()


class UploadedDocument(BaseModel):
    filename: str
    content: bytes
    # document_id choisi par l'utilisateur ; "autre" = hors dossier ; None = automatique
    assigned_to: Optional[str] = None
    corrections: dict[str, str] = Field(default_factory=dict)  # saisies par le citoyen
    proposals: dict[str, str] = Field(default_factory=dict)    # proposées par l'IA locale
    confirmed: bool = False  # relu par le citoyen : ne rend jamais la pièce « conforme »


class ExtractedFields(BaseModel):
    person_name: Optional[str] = None
    id_number: Optional[str] = None
    birth_date: Optional[date] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    address: Optional[str] = None
    authority: Optional[str] = None
    # Origine d'une valeur : absente = lue par les règles, sinon « ia » ou « declare ».
    origins: dict[str, str] = Field(default_factory=dict)


class FieldValue(BaseModel):
    """Information extraite, avec sa preuve dans le document."""
    name: str
    label: str
    value: str
    origin: Literal["lecture", "ia", "declare"] = "lecture"
    page: Optional[int] = None
    excerpt: Optional[str] = None


class ExpirationAlert(BaseModel):
    document_name: str
    filename: str
    level: Literal["expired", "imminent", "soon", "valid", "unknown", "not_applicable"]
    message: str
    expiry_date: Optional[date] = None
    days_left: Optional[int] = None
    confirmed: bool = True  # False : date corrigée par le citoyen ou proposée par l'IA


class CrossCheck(BaseModel):
    """Comparaison d'une information entre deux documents."""
    field: str
    left: str
    right: str
    left_value: str
    right_value: str
    outcome: Literal["concordant", "variation", "accepted", "different", "incomparable"]
    message: str


class Explanation(BaseModel):
    expected: str
    detected: str
    status: str
    information: Optional[str] = None
    rule: str = ""
    reason: str = ""
    action: str = ""
    reference: str = ""
    reference_url: Optional[str] = None


class Classification(BaseModel):
    doc_type: Optional[str] = None
    label: str = "Type non reconnu"
    confidence: Literal["élevée", "moyenne", "aucune"] = "aucune"
    evidence: list[str] = Field(default_factory=list)
    scores: dict[str, int] = Field(default_factory=dict)
    # Type proposé par similarité de sens : une suggestion, jamais une preuve.
    semantic_type: Optional[str] = None
    semantic_label: Optional[str] = None


class Check(BaseModel):
    name: str
    outcome: Literal["ok", "ko", "unknown", "na"]
    detail: str


class DocumentResult(BaseModel):
    document_id: str
    status: Status
    name: str
    mandatory: bool
    filename: Optional[str] = None
    reason: str = ""
    checks: list[Check] = Field(default_factory=list)
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    recommendation: Optional[str] = None
    fields: list[FieldValue] = Field(default_factory=list)
    explanation: Optional[Explanation] = None
    alert: Optional[ExpirationAlert] = None
    human_check: bool = False  # aucun contrôle automatique ne peut conclure : une personne doit vérifier
    confirmed: bool = False    # vérifiée par le citoyen, sans contrôle automatique


class FileResult(BaseModel):
    filename: str
    detected_type: str
    confidence: str
    recognition: Literal["reconnu", "a_verifier", "non_reconnu"] = "non_reconnu"
    assigned_to: Optional[str] = None
    readable: bool = True
    duplicate_of: Optional[str] = None
    note: Optional[str] = None


class PendingDocument(BaseModel):
    document_id: str
    name: str
    question: str


class VerificationResult(BaseModel):
    # Contrat de l'équipe (cahier des charges, 6.3)
    procedure_id: str
    completeness: int = Field(ge=0, le=100)
    documents: list[DocumentResult]
    recommendations: list[str]

    # Détails propres à M3
    procedure_name: str = ""
    administration: str = ""
    procedure_source: str = ""
    procedure_source_url: Optional[str] = None
    procedure_status: str = "draft"
    reference_date: date
    ready: bool = False
    computable: bool = True
    completeness_note: Optional[str] = None
    mandatory_total: int = 0
    mandatory_valid: int = 0
    not_applicable: list[str] = Field(default_factory=list)
    unconfirmed: list[str] = Field(default_factory=list)
    unconfirmed_groups: list[UnconfirmedGroup] = Field(default_factory=list)
    to_clarify: list[PendingDocument] = Field(default_factory=list)
    files: list[FileResult] = Field(default_factory=list)
    alerts: list[ExpirationAlert] = Field(default_factory=list)
    cross_checks: list[CrossCheck] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    contains_fictional_documents: bool = False
    disclaimer: str = DISCLAIMER

    @property
    def summary(self) -> str:
        if not self.mandatory_total:
            return "Aucune pièce obligatoire déterminée."
        valid, total = self.mandatory_valid, self.mandatory_total
        many, some = "s" if valid > 1 else "", "s" if total > 1 else ""
        return (f"{valid} pièce{many} obligatoire{many} conforme{many} sur "
                f"{total} applicable{some}.")

    @property
    def confirmed_count(self) -> int:
        """Pièces obligatoires vérifiées par le citoyen ; elles ne comptent pas dans le taux."""
        return sum(d.confirmed and d.mandatory for d in self.documents)

    def count(self, status: str) -> int:
        """Nombre de pièces obligatoires applicables au statut donné."""
        return sum(d.status == status and d.mandatory for d in self.documents)
