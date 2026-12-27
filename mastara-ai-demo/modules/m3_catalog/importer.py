"""Import de deux fichiers JSON, sans modification du catalogue en place."""
import argparse
import json
from pathlib import Path

from .schema import Catalog, Procedure, Sources


def _distinct(pairs):
    obj = {}
    for name, value in pairs:
        if name in obj:
            raise ValueError(f"Clé JSON répétée : {name}")
        obj[name] = value
    return obj


def _read(path, model):
    raw = path.read_text(encoding="utf-8-sig")
    json.loads(raw, object_pairs_hook=_distinct)
    return model.model_validate_json(raw)


def load(folder):
    folder = Path(folder)
    catalog = _read(folder / "procedures.json", Catalog)
    sources = _read(folder / "sources.json", Sources)
    sources.check(catalog)
    return catalog, sources


def export(folder, catalog, sources):
    folder = Path(folder)
    catalog = Catalog.model_validate_json(catalog.model_dump_json())
    sources = Sources.model_validate_json(sources.model_dump_json())
    sources.check(catalog)
    folder.mkdir(parents=True, exist_ok=False)
    for name, data in (("procedures", catalog), ("sources", sources)):
        (folder / f"{name}.json").write_text(data.model_dump_json(indent=2) + "\n", "utf8")


def adapt_m1(raw, questions, rules, *, consulted_on, reviewed_conditions):
    """Transcription manuelle contrôlée. Ne jamais inférer un lien par position."""
    try:
        from shared.models import Procedure as M1
    except ModuleNotFoundError as exc:
        if exc.name != "shared":
            raise
        from shared2.models import Procedure as M1

    m = M1.model_validate(raw, strict=True)
    if reviewed_conditions != [c.model_dump() for c in m.conditions]:
        raise ValueError("Revoir toutes les conditions M1 avant conversion")
    if m.prerequisites:
        raise ValueError("Prérequis hors contrat M3 à examiner")
    if set(rules) != {d.id for d in m.required_documents}:
        raise ValueError("Associer explicitement chaque pièce à une règle ou à null")
    docs = []
    for d in m.required_documents:
        if "mandatory" not in d.model_fields_set:
            raise ValueError(f"Obligation non précisée pour {d.id}")
        docs.append(dict(document_id=d.id, name=d.name, mandatory=d.mandatory,
                         condition=rules[d.id], validity_days=d.validity_days))
    origin = dict(procedure_id=m.id, source="m1", source_url=None)
    proc = Procedure(**origin, name=m.name, description=m.description or "",
                     administration=m.organism or "", status="draft",
                     questions=questions, documents=docs)
    from .schema import Source
    provenance = Source(**origin, consulted_on=consulted_on,
                        reference=m.source.model_dump_json(exclude_none=True),
                        missing=[d.document_id + " : validité" for d in proc.documents if d.validity_days is None],
                        review=[c.model_dump_json(exclude_none=True) for c in m.conditions]
                        + [d.source.model_dump_json() for d in m.required_documents if d.source])
    return proc, provenance


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", default="data/m3_catalog")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    try:
        catalog, sources = load(args.folder)
        if args.export:
            export(args.export, catalog, sources)
        print(f"{len(catalog.procedures)} fiches draft cohérentes")
    except (ValueError, OSError) as error:
        parser.error(str(error))
