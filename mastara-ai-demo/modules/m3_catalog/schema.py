from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

from .normalizer import unique

Text = Annotated[str, StringConstraints(min_length=1)]
Id = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Question(Strict):
    id: Id
    label: Text
    options: list[Text] = Field(min_length=2)


class Condition(Strict):
    field: Id
    operator: Literal["eq"]
    value: Text


class Document(Strict):
    document_id: Id
    name: Text
    mandatory: bool
    condition: Condition | None
    validity_days: int | None = Field(gt=0)


class Origin(Strict):
    procedure_id: Id
    source: Literal["demo", "salma_pdf", "m1", "idarati", "official", "local"]
    source_url: HttpUrl | None

    @model_validator(mode="after")
    def check_origin(self):
        url = self.source_url
        if self.source == "demo" and url:
            raise ValueError("Une simulation ne cite pas de site officiel")
        if self.source in ("idarati", "official") and not url:
            raise ValueError("URL source obligatoire")
        if self.source == "idarati" and url.host not in ("idarati.ma", "www.idarati.ma"):
            raise ValueError("Domaine Idarati incorrect")
        return self


class Source(Origin):
    reference: Text
    consulted_on: date | None
    missing: list[Text]
    review: list[Text]

    @model_validator(mode="after")
    def check_date(self):
        if self.source != "demo" and not self.consulted_on:
            raise ValueError("Date de consultation requise")
        if self.consulted_on and self.consulted_on > date.today():
            raise ValueError("Date de consultation future")
        return self


class Procedure(Origin):
    name: Text
    description: str
    administration: str
    status: Literal["draft"]
    questions: list[Question]
    documents: list[Document]

    @model_validator(mode="after")
    def check_rules(self):
        unique(q.id for q in self.questions)
        unique(d.document_id for d in self.documents)
        unique(d.name for d in self.documents)
        options = {q.id: q.options for q in self.questions}
        for values in options.values():
            unique(values)
        for doc in self.documents:
            c = doc.condition
            if c and c.value not in options.get(c.field, []):
                raise ValueError(f"Question ou option inconnue pour {doc.document_id}")
        return self


class Catalog(Strict):
    procedures: list[Procedure] = Field(min_length=1)

    @model_validator(mode="after")
    def check_ids(self):
        unique(p.procedure_id for p in self.procedures)
        unique(p.name for p in self.procedures)
        return self


class Sources(Strict):
    sources: list[Source]

    def check(self, catalog):
        unique(s.procedure_id for s in self.sources)
        def links(items):
            return {i.procedure_id: (i.source, i.source_url) for i in items}
        if links(self.sources) != links(catalog.procedures):
            raise ValueError("Provenances et catalogue désynchronisés")
