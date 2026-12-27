"""Import incrémental de fiches locales autorisées, sans navigation."""
import argparse
from datetime import date
from hashlib import sha256
import re
from pathlib import Path

import fitz
from .catalog_manager import DATA, update_catalog, export_json
from .idarati_extractor import extract_procedure, html_text, clean
from .validator import Record, validate_procedure

VERSION = "local-1"


def pdf_text(path):
    with fitz.open(path) as pdf:
        if pdf.needs_pass or len(pdf) > 50:
            raise ValueError("PDF protégé ou supérieur à 50 pages")
        pages = [p.get_text() for p in pdf]
        if not pages or any(not t.strip() for t in pages):
            raise ValueError("Page sans texte, OCR nécessaire")
        return "\n".join(pages)


def salma_form(text, path, root):
    """Reconnaître uniquement le modèle bilingue déjà transcrit et relu."""
    from .importer import load
    from .validator import Piece
    from .idarati_extractor import digest
    lines = [clean(s) for s in text.splitlines() if re.search("[a-zA-Z]", s)]
    part = " ".join(lines).split("Pièces à joindre")[-1].split("Modèle AAP009B")[0]
    parts = re.split(r"(?=Une copie de la CNI|ou une copie de la carte de séjour|Un certificat de résidence|Une copie du contrat de vente)",part)
    evidence = [x.strip() for x in parts if re.match("Une copie|ou une copie|Un certificat", x)]
    if len(evidence) != 4 or not all(x in part for x in ["marocains résidant", "étrangers résidant au Maroc",
            "différente de celle figurant sur la CNI", "ayant cédé le bien", "en cours d’année"]):
        raise ValueError("Variante du modèle AAP009B à relire")
    baseline = root/"idarati_processed/baseline"
    cat, _ = load(baseline if baseline.exists() else root/"m3_catalog")
    p = next(p for p in cat.procedures if p.procedure_id == "PROC_001")
    docs = [Piece(**d.model_dump(), evidence=s, original_condition=s,
                  form="copie" if "copie" in s else None) for d,s in zip(p.documents,evidence,strict=True)]
    return validate_procedure(Record(procedure_id=p.procedure_id,name_fr=p.name,source="salma_pdf",
        retrieved=date.today(),reference=path.name+" • page 1",method="PyMuPDF / modèle AAP009B-16I",
        fingerprint=digest(text),documents=docs,questions=p.questions,review=["Modèle préexistant, ne pas remplacer."]))


def read_file(path, root=DATA):
    if path.stat().st_size > 12_000_000:
        raise ValueError("Fichier supérieur à 12 Mo")
    if path.suffix.lower() == ".pdf":
        text = pdf_text(path)
        if "AAP009B-16I" in text:
            return salma_form(text, path, root)
        method = "PyMuPDF"
    else:
        raw = path.read_bytes()
        try:
            raw = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
        text, method = html_text(raw), "BeautifulSoup"
    return extract_procedure(text, reference=path.name, method=method)


def import_folder(folder, *, publish=False, root=DATA, refresh=False):
    if not folder.is_dir():
        raise NotADirectoryError(folder)
    records, errors, cached = [], [], 0
    cache = root/"idarati_processed/local"
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.is_symlink() or path.suffix.lower() not in {".html",".htm",".pdf"}:
            continue
        try:
            if path.stat().st_size > 12_000_000:
                raise ValueError("Fichier supérieur à 12 Mo")
            token = sha256(VERSION.encode()+path.suffix.lower().encode()+path.read_bytes()).hexdigest()
            dest = cache / (token+".json")
            if dest.exists() and not refresh:
                item = validate_procedure(Record.model_validate_json(dest.read_bytes()))
                cached += 1
            else:
                item = read_file(path, root)
                export_json(dest, item.model_dump(mode="json"))
            if any(r.fingerprint == item.fingerprint for r in records):
                continue
            if any(r.procedure_id == item.procedure_id for r in records):
                raise ValueError("Deux versions du même titre dans le lot")
            records.append(item)
        except Exception as exc:
            errors.append({"input":path.name,"error":str(exc)[:400]})
    report = update_catalog(records, errors, publish=publish, root=root)
    report["cache_hits"] = cached
    export_json(root/"idarati_processed/local_report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=DATA/"idarati_raw")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    report = import_folder(args.folder, publish=args.publish, refresh=args.refresh)
    print(report)
    raise SystemExit(int(bool(report["errors"])))
