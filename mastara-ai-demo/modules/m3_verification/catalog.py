"""Chargement des procédures : catalogue, sorties M1, puis démonstration.

Les fichiers sont relus à chaque chargement : déposer le catalogue suffit, sans
redémarrer l'application. Un fichier ou une procédure invalide est signalé et ignoré.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from .adapters import adapt_procedure, find_procedures
from .models import IDARATI_METADATA_WARNING, M3Procedure, UnconfirmedGroup, UnconfirmedItem
from .settings import DATA, links_only
from .textutils import squash

# 26 fiches, dont 20 relevées sur Idarati.ma (droits : docs/DROITS_ET_SOURCES.md).
FULL_CATALOG_PATH = DATA / "catalog_complet" / "procedures_v2.json"
# Variante sans contenu repris : intitulés de l'équipe et liens vers les fiches officielles.
LINKS_CATALOG_PATH = DATA / "catalog_liens" / "procedures.json"
M1_PATH = DATA / "processed" / "procedures.json"
DEMO_PATH = DATA / "demo" / "procedures.json"

SOURCE_LABELS = {
    "demo": "Données de démonstration",
    "salma_pdf": "Document PDF fourni par M1",
    "m1": "Extraction du module M1",
    "idarati": "Idarati.ma",
    "official": "Source officielle",
    "reference": "Lien vers la fiche officielle",
}


@dataclass
class Catalog:
    procedures: list[M3Procedure] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    path: Optional[Path] = None  # fichier de catalogue externe réellement utilisé

    def get(self, key: str) -> Optional[M3Procedure]:
        return next((p for p in self.procedures if procedure_key(p) == key), None)

    @property
    def has_external(self) -> bool:
        return any(p.origin != "demo" for p in self.procedures)

    @property
    def references_only(self) -> bool:
        """Catalogue de liens : aucune liste de pièces réelle, seulement des liens."""
        return self.has_external and all(p.reference_only for p in self.procedures
                                         if p.origin != "demo")


def procedure_key(procedure: M3Procedure) -> str:
    """Clé unique : M1 et le catalogue peuvent tous deux utiliser « PROC_001 »."""
    return f"{procedure.origin}:{procedure.procedure_id}"


def source_label(procedure: M3Procedure) -> str:
    return SOURCE_LABELS.get(procedure.source, procedure.source)


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _load(path: Path, origin: str, catalog: Catalog) -> None:
    try:
        items = find_procedures(_read_json(path))
    except (OSError, ValueError) as exc:
        catalog.messages.append(f"{path.name} ({origin}) illisible : {type(exc).__name__}.")
        return
    if not items:
        catalog.messages.append(f"{path.name} ({origin}) ne contient aucune procédure.")
    seen = {procedure_key(p) for p in catalog.procedures}
    for item in items:
        name = item.get("procedure_id") or item.get("id") or item.get("name")
        try:
            procedure = adapt_procedure(item, origin)
        except (ValidationError, KeyError, TypeError, ValueError) as exc:
            catalog.messages.append(
                f"Procédure « {name} » ({origin}) ignorée : format invalide "
                f"({type(exc).__name__}).")
            continue
        if procedure_key(procedure) in seen:
            catalog.messages.append(f"Procédure « {name} » ({origin}) ignorée : doublon.")
            continue
        seen.add(procedure_key(procedure))
        catalog.procedures.append(procedure)


def _rows(path: Path, key: str) -> list[dict]:
    """Lignes d'un fichier annexe du catalogue ; vide s'il manque ou s'il est invalide."""
    try:
        return [row for row in _read_json(path)[key] if isinstance(row, dict)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _records(path: Path, key: str) -> dict[str, dict]:
    return {str(row.get("procedure_id")): row for row in _rows(path, key)}


def _whole(text: str) -> str:
    """Renseignement coupé : garde les phrases entières et signale l'abréviation."""
    if not text.endswith("…"):
        return text
    sentences = text.rsplit(". ", 1)
    kept = sentences[0] + "." if len(sentences) > 1 else readable_title(text.split(" : ")[0] + "…")
    return f"{kept} (abrégé)"


def _clean(value: object) -> Optional[str]:
    """Retire les puces et séparateurs laissés par la collecte, sans changer les mots."""
    parts = [_whole(p.strip(" *-")) for p in re.split(r"\s\|\s|\n", str(value or ""))]
    text = " ; ".join(dict.fromkeys(p for p in parts if p))
    return re.sub(r"^([01]) jours$", r"\1 jour", text) or None


# Début d'une proposition restée inachevée à la fin d'un énoncé coupé. On la retire en entier :
# « copie…, délivrée depuis 6 mois… » ne doit pas devenir « délivrée depuis 6 mois ».
_UNFINISHED = re.compile(
    r"(?:,?\s+(?:délivrée?s?|datant|relati(?:f|ve)s?|concernant|mentionnant|indiquant|présentant"
    r"|conférant|reconnaissant|constatant|conformément|et qu['’]il)\b|,\s)(?:(?!,\s).)*$", re.I)
# Mots qui ne peuvent pas terminer un intitulé.
_DANGLING = re.compile(
    r"(?:[\s,;(]+(?:de|du|des|d['’]une?|d['’]|la|le|les|l['’]|à|au|aux|et|ou|ni|en|sur|par|une?|son|sa"
    r"|ses|qui|dont|antérieurs?|le cas échéant|délivrée?s?))+[\s,;(]*$", re.I)


def readable_title(text: str, keep_clauses: bool = False) -> str:
    """Intitulé propre. L'énoncé disponible est conservé à part quand il en dit plus.

    `keep_clauses` ne retire que les mots de liaison pendants, pas la dernière proposition.
    """
    title = re.sub(r"\s+", " ", text.replace(", ou ;", " ou")).strip(" *;:.").rstrip("…")
    if text.rstrip(" ;.").endswith("…"):
        if title.count("(") > title.count(")"):
            title = title[:title.rindex("(")]
        else:
            shorter = _UNFINISHED.sub("", title)
            title = shorter if len(shorter) >= 15 and not keep_clauses else title
        title = _DANGLING.sub("", title)
    return title.strip(" *;:.,")


def _line(record: dict) -> Optional[int]:
    match = re.search(r"ligne (\d+)", str(record.get("evidence") or ""))
    return int(match.group(1)) if match else None


def _unconfirmed_groups(records: list[dict], procedure: M3Procedure,
                        reasons: dict[int, str], pending_rows: list[dict] | None = None
                        ) -> list[UnconfirmedGroup]:
    """Pièces ambiguës de `metadata.json`, rangées sous leur intertitre d'origine.

    Une ligne sans puce suivie de lignes à puce (« En cas de changement d'adresse : » puis
    « * Attestation… ») est un intertitre. S'il est aussi la condition d'une pièce projetée
    dans le catalogue, le groupe hérite de cette condition.
    """
    known = {d.document_id: d for d in procedure.documents}
    conditions = {squash(r.get("original_condition")).strip(" :"): known[r["document_id"]].condition
                  for r in records if r.get("document_id") in known and r.get("original_condition")}
    groups = [UnconfirmedGroup()]
    for index, record in enumerate(records):
        name, full = str(record.get("name") or ""), str(record.get("original_condition") or "")
        if record.get("document_id") in known or not name.strip(" *"):
            continue
        if squash(full)[:25] != squash(name)[:25] or len(full) < len(name):
            full = name  # la condition d'origine n'est pas toujours l'énoncé de la pièce
        following = str(records[index + 1].get("name") or "") if index + 1 < len(records) else ""
        if name.rstrip().endswith(":") or (not name.startswith("*") and following.startswith("*")):
            groups.append(UnconfirmedGroup(
                context=readable_title(full), condition=conditions.get(squash(full).strip(" :"))))
            continue
        if not name.startswith("*") and groups[-1].context:
            groups.append(UnconfirmedGroup())
        title, text = readable_title(full), full.strip(" *;")
        if any(title == item.name for item in groups[-1].items):
            continue
        if pending_rows is not None:
            pending_rows.append(record)
        groups[-1].items.append(UnconfirmedItem(
            name=title, abridged=text.endswith("…"), reason=reasons.get(_line(record)),
            detail=text if len(text) > len(title) + 2 else None))
    return [g for g in groups if g.items]


def _metadata_documents(record: dict) -> list[dict] | None:
    rows = record.get("documents")
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("name"), str)
        or not isinstance(row.get("document_id"), (str, type(None)))
        or not isinstance(row.get("original_condition"), (str, type(None)))
        for row in rows
    ):
        return None
    return rows


def _attach_references(path: Path, procedures: list[M3Procedure], messages: list[str]) -> None:
    """Complète avec `sources.json` et `metadata.json`, s'ils sont fournis à côté.

    La collecte retire de `procedures.json` les pièces dont l'énoncé est ambigu. Les ignorer
    ferait croire à un dossier complet : elles sont reprises comme « à confirmer ».
    """
    suffix = path.stem.removeprefix("procedures")  # procedures_v2 -> sources_v2, metadata_v2
    sources = _records(path.with_name(f"sources{suffix}.json"), "sources")
    metadata = path.with_name(f"metadata{suffix}.json")
    details = _records(metadata, "records")
    affected = 0
    reviews: dict[str, dict[int, str]] = {}
    for item in _rows(path.with_name(f"review{suffix}.json"), "initial_review"):
        if item.get("decision") != "structuree" and item.get("line") and item.get("reason"):
            reviews.setdefault(str(item.get("procedure_id")), {})[item["line"]] = re.sub(
                r"\s*Ne pas [^.]*\.", "", item["reason"])  # consigne interne, pas une explication
    for procedure in procedures:
        if procedure.origin != "catalog":
            continue
        source = sources.get(procedure.procedure_id, {})
        if not procedure.source_detail and source.get("reference"):
            # « Idarati • … • Chrome / Playwright, … » : le nom du portail est déjà affiché et
            # la méthode de collecte n'intéresse pas le citoyen.
            parts = [x for x in source["reference"].split(" • ")
                     if x != "Idarati" and "Playwright" not in x]
            procedure.source_detail = ", ".join(parts) or None
        record = details.get(procedure.procedure_id, {})
        for name in ("name_ar", "category", "beneficiaries", "fees", "delay", "deposit"):
            if getattr(procedure, name) is None:
                setattr(procedure, name, _clean(record.get(name)))
        procedure.consulted_on = record.get("retrieved") or source.get("consulted_on")
        if procedure.source != "demo":
            names = {"deposit": "Lieu de dépôt", "service": "Service"}
            procedure.notes = [re.sub(r"^(deposit|service)(?= :)", lambda m: names[m[1]], n)
                               for n in [*source.get("missing", []), *source.get("review", [])]
                               if " " in n and not n.startswith("Pièce ")]
        documents = _metadata_documents(record)
        if procedure.source == "idarati":
            procedure.idarati_metadata_available = documents is not None
            if documents is None:
                procedure.warnings.append(IDARATI_METADATA_WARNING)
                affected += 1
        if documents is not None:
            procedure.unconfirmed_groups = _unconfirmed_groups(
                documents, procedure, reviews.get(procedure.procedure_id, {}))
            procedure.unconfirmed = list(dict.fromkeys(
                item.name for group in procedure.unconfirmed_groups for item in group.items))
        for document in procedure.documents:
            if document.name.endswith("…"):
                document.name = readable_title(document.name, keep_clauses=True)
                document.abridged = True
    if affected:
        messages.append(f"{metadata.name}, {affected} fiche(s) concernée(s). {IDARATI_METADATA_WARNING}")


def _version(path: Path) -> int:
    match = re.fullmatch(r"procedures(?:_v(\d+))?", path.stem)
    return int(match.group(1) or 1) if match else 0


def catalog_paths() -> list[Path]:
    """Catalogues disponibles, du plus récent au plus ancien (v3, v2, puis initial)."""
    override = os.environ.get("MASTARA_M3_CATALOG")
    if override:
        return [p for p in [Path(override)] if p.is_file()]
    full = [] if links_only() else [FULL_CATALOG_PATH.parent]
    for folder in [*full, LINKS_CATALOG_PATH.parent]:
        found = [p for p in folder.glob("procedures*.json") if _version(p)]
        if found:
            return sorted(found, key=_version, reverse=True)
    return []


def load_demo() -> Catalog:
    catalog = Catalog()
    _load(DEMO_PATH, "demo", catalog)
    return catalog


def load_catalog(*, include_m1: bool = True, include_demo: bool = True,
                 reviews: dict | None = None) -> Catalog:
    catalog = Catalog()
    for path in catalog_paths():
        _load(path, "catalog", catalog)
        if catalog.has_external:
            catalog.path = path
            _attach_references(path, catalog.procedures, catalog.messages)
            break  # sinon fichier en cours d'écriture ou abîmé : version précédente
    from backend.accounts import decisions
    if reviews is None:
        reviews = decisions()
    for item in catalog.procedures:
        if item.procedure_id in reviews and not item.reference_only:
            item.status = reviews[item.procedure_id]["status"]
    if include_m1:
        from backend.contracts import StorageError
        from modules.m1_extraction.catalog import catalog_path, recover_pending

        path = catalog_path() if os.getenv("MASTARA_DATA_DIR") else M1_PATH
        try:
            recover_pending()
        except StorageError as error:
            catalog.messages.append(str(error))
        else:
            if path.is_file():
                _load(path, "m1", catalog)
    if include_demo:
        _load(DEMO_PATH, "demo", catalog)
    return catalog
