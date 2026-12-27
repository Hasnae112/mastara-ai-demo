from datetime import date
from typing import Literal
from .schema import Strict, Id, Text, Condition, Question, Procedure


class Piece(Strict):
    document_id: Id
    name: Text
    mandatory: bool | None = None
    copies: int | None = None
    form: str | None = None
    validity_days: int | None = None
    max_age: str | None = None
    original_condition: str | None = None
    condition: Condition | None = None
    review: bool = False
    evidence: Text
    issued_by_procedure_id: Id | None = None


class Record(Strict):
    procedure_id: Id
    source: Literal["idarati", "local", "salma_pdf"]
    source_url: str | None = None
    retrieved: date
    reference: Text
    method: Text
    fingerprint: Text
    status: Literal["draft"] = "draft"
    name_fr: str | None = None
    name_ar: str | None = None
    description: str | None = None
    category: str | None = None
    administration: str | None = None
    service: str | None = None
    beneficiaries: str | None = None
    fees: str | None = None
    delay: str | None = None
    eligibility: str | None = None
    prerequisites: str | None = None
    deposit: str | None = None
    submission: str | None = None
    laws: str | None = None
    open_data: str | None = None
    documents: list[Piece]
    questions: list[Question]
    review: list[str]

    def project(self):
        docs = [d.model_dump(include={"document_id", "name", "mandatory", "validity_days", "condition"})
                for d in self.documents if d.mandatory is not None and not d.review]
        note = "Brouillon partiel, contrôle humain requis. " if self.review else ""
        return Procedure(procedure_id=self.procedure_id, source=self.source,
                         source_url=self.source_url, name=self.name_fr or self.name_ar,
                         administration=self.administration or "", status="draft",
                         description=note + (self.description or ""),
                         questions=self.questions, documents=docs)


def validate_procedure(data):
    record = Record.model_validate_json(data.model_dump_json())
    record.project()
    return record
