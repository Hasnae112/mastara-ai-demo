"""Assemblage et publication explicite d'un candidat contrôlé."""
from contextlib import contextmanager
from datetime import date
import json
import os
from pathlib import Path
import re
from shutil import copy2
from tempfile import NamedTemporaryFile

from .schema import Catalog, Sources, Source
from .importer import load
from .normalizer import key
from .validator import Record, validate_procedure

DATA = Path(__file__).resolve().parents[2] / "data"
FILES = ("procedures.json", "sources.json", "metadata.json", "extraction_report.json")


def export_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as stream:
        stream.write(raw)
        temp = Path(stream.name)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def detect_duplicates(record, procs, details):
    pid = record.procedure_id
    for code, p in procs.items():
        if code != pid and (key(p.name) == key(record.name_fr or record.name_ar) or
                            (record.source_url and str(p.source_url) == record.source_url)):
            return code
    return next((k for k, x in details.items() if k != pid and x.fingerprint == record.fingerprint), None)


def relations(details):
    edges = []
    for src in details.values():
        if src.source != "idarati":
            continue
        for target in details.values():
            if target.source != "idarati" or src is target:
                continue
            evidence = None
            if ("conformité" in key(src.name_fr) and key(target.name_fr) == "permis de construire"
                    and "permis de construire" in key(src.description or "")):
                kind, evidence = "controle_conformite", "Description • conformité au permis de construire"
            if ("passeport" in key(src.name_fr) and "extrait d’acte de naissance" in key(target.name_fr)
                    and all("résidant à l’étranger" in key(x.name_fr) for x in (src, target))):
                for d in src.documents:
                    if "extrait d’acte de naissance ou" in key(d.name):
                        kind, evidence = "alternative", d.evidence
            if evidence:
                edges.append(dict(procedure_id=src.procedure_id, related_procedure_id=target.procedure_id,
                                  type=kind, evidence=evidence, source_url=src.source_url, status="draft"))
    return edges


def as_m1(record):
    """Projection M1 de brouillon. Lire les liaisons dans records pour M3."""
    try:
        from shared.models import Procedure
    except ModuleNotFoundError as exc:
        if exc.name != "shared":
            raise
        from shared2.models import Procedure
    source = dict(filename=record.source_url or record.reference, excerpt=record.method)
    docs, conditions = [], []
    for d in record.documents:
        if d.review or d.mandatory is None:
            continue
        evidence = dict(filename=source["filename"], excerpt=d.evidence)
        docs.append(dict(id=d.document_id, name=d.name, mandatory=d.mandatory,
                         validity_days=d.validity_days, source=evidence))
        if d.condition:
            conditions.append(dict(**d.condition.model_dump(), source=evidence,
                                   explanation=f"{d.document_id} • {d.original_condition}"))
    days = re.fullmatch(r"(\d+) jours?", record.delay or "")
    return Procedure(id=record.procedure_id, name=record.name_fr or record.name_ar,
                     description=record.project().description, organism=record.administration,
                     processing_days=int(days[1]) if days else None, status="draft",
                     required_documents=docs, conditions=conditions, source=source)


@contextmanager
def lock(folder):
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / ".import.lock"
    with path.open("x") as f:
        f.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def snapshot(main):
    return {f: (main/f).read_bytes() for f in FILES if (main/f).exists()}


def publish_files(main, stage, original):
    if snapshot(main) != original:
        raise RuntimeError("Catalogue modifié pendant la préparation")
    done = []
    try:
        for name in reversed(FILES):
            dest = main/name
            if dest.exists() and dest.read_bytes() != original.get(name):
                raise RuntimeError(f"Modification concurrente de {name}")
            export_json(dest, json.loads((stage/name).read_bytes()))
            done.append(name)
        load(main)
    except Exception:
        for name in done:
            if name in original:
                export_json(main/name, json.loads(original[name]))
            else:
                (main/name).unlink(missing_ok=True)
        raise


def update_catalog(records, errors=(), *, publish=False, root=DATA):
    main, work = root/"m3_catalog", root/"idarati_processed"
    stage, backup = work/"candidate", work/"baseline"
    errors = list(errors)
    with lock(work):
        original = snapshot(main)
        cat, src = load(main)
        if not backup.exists():
            backup.mkdir()
            for f in FILES[:2]:
                copy2(main/f, backup/f)
        load(backup)
        procs = {p.procedure_id:p for p in cat.procedures}
        sources = {s.procedure_id:s for s in src.sources}
        details = {}
        if "metadata.json" in original:
            for row in json.loads(original["metadata.json"])["records"]:
                r = Record.model_validate_json(json.dumps(row))
                details[r.procedure_id] = r
        actions = []
        for record in records:
            item = validate_procedure(record)
            pid = item.procedure_id
            duplicate = detect_duplicates(item, procs, details)
            if duplicate or (pid in procs and pid not in details):
                actions.append({"id":pid, "action":"duplicate", "existing":duplicate or pid})
                continue
            if pid in details:
                old = details[pid]
                if old.project() != procs[pid]:
                    errors.append(dict(input=pid, error="Modification manuelle à préserver"))
                    continue
                if old == item:
                    actions.append({"id":pid, "action":"unchanged"})
                    continue
            actions.append({"id":pid, "action":"update" if pid in details else "insert"})
            details[pid] = item
            procs[pid] = item.project()
            sources[pid] = Source(procedure_id=pid, source=item.source, source_url=item.source_url,
                reference=item.reference + " • " + item.method, consulted_on=item.retrieved,
                missing=[k for k,v in item.model_dump().items() if v is None], review=item.review)
        candidate = Catalog(procedures=list(procs.values()))
        provenance = Sources(sources=list(sources.values()))
        provenance.check(candidate)
        edges = relations(details)
        metadata = dict(records=[d.model_dump(mode="json") for d in details.values()], relations=edges,
                        m1=[as_m1(d).model_dump(mode="json") for d in details.values()])
        docs = [doc for r in details.values() for doc in r.documents]
        report = dict(date=date.today().isoformat(), actions=actions, errors=errors,
            catalog_size=len(procs), extracted=len(details), idarati=sum(d.source=="idarati" for d in details.values()),
            document_lines=len(docs), rules=sum(bool(d.condition) for d in docs),
            review_lines=sum(d.review for d in docs), relations=len(edges),
            projected_documents=sum(len(procs[k].documents) for k in details))
        for f, obj in zip(FILES, [candidate.model_dump(mode="json"), provenance.model_dump(mode="json"), metadata, report]):
            export_json(stage/f, obj)
        load(stage)
        if publish and not errors and any(a["action"] in ("insert", "update") for a in actions):
            publish_files(main, stage, original)
            report["published"] = True
        else:
            report["published"] = False
        export_json(work/"last_run.json", report)
        return report
