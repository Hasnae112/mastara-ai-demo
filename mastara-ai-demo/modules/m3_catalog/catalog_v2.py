"""Construction isolée de la V2. Aucune publication sur le catalogue principal."""
import argparse
import json
import logging
from pathlib import Path

from .catalog_manager import as_m1, export_json, lock, relations
from .idarati_connector import BASE, WORK, PREFIX, EXAMPLES, import_procedures
from .public_facts import enrich_arabic
from .review_v2 import review_initial
from .schema import Catalog, Sources, Source, Question, Condition
from .validator import Record, validate_procedure
from .importer import load

OUT = BASE / "m3_catalog"
STAGE = WORK / "v2"
URLS = EXAMPLES + [PREFIX + uid for uid in [
    "9cf70954-8889-4c9f-b48d-31a47f535919",
    "17b234e8-e982-4219-a246-16fc8b0bfa26",
    "adb5d432-6351-42f6-89f8-0c697ea0b65d",
    "6d3690a5-b211-46b0-8af1-7edb75ccc21d",
    "89e0050f-6d4e-4027-97a9-882da35846a5",
    "4143378e-df93-430e-8c19-5cb1e7d1ab88",
    "55f99961-6330-4856-bcd2-6d08dbcc2ec7",
    "ba5934df-58aa-4f0b-9295-d18139710656",
    "91562c31-c93c-42cc-9594-9d9527694940",
    "bfd52dfd-339b-427d-8896-49516557c79c",
    "3e31d45d-d621-4345-8937-e6737b10bcfd",
    "00b893bd-4858-4996-b485-2fc6248132c5",
    "beb225c5-99b5-453b-a7ab-737748fd6d81",
    "8ca963e2-37b5-416c-8e87-38b9daf340ba",
    "55d8d5fd-5e81-4b97-bda6-0f1200d67b1a",
]]
# Empreintes des textes examinés. Tout changement bloque la réutilisation des règles.
SIGNATURES = """
e03334f8f46c 074985412c01 2e3b573b0f17 79360a3c233c 3482aaa08212
4d983bfb73a9 6d885fac2de7 49f0d7a55daf 4f90342740d3 867b8f3b1f4a
60f123b98196 0ec033139e2e c5ab434e5b0a 05b5874c77da 2592bb1173a0
8e7d3e201144 2bc4b32f0b64 20d859c92dc8 825d7dbbf42a cdb4d04c502d
""".split()


def branch(row, number, field, label, name, trigger, code, mandatory=True):
    doc = row.documents[number-1]
    doc.name, doc.document_id = name, code
    doc.mandatory, doc.review = mandatory, False
    doc.original_condition = trigger
    doc.condition = Condition(field=field, operator="eq", value="oui")
    row.questions.append(Question(id=field, label=label, options=["oui","non"]))
    row.review = [s for s in row.review if not s.startswith(f"Pièce {number} :")]


def defer(row, number, reason):
    d = row.documents[number-1]
    d.review, d.mandatory, d.condition = True, None, None
    row.review.append(f"Pièce {number} : {reason}")


def refine(row, i):
    if i in (5,6):
        defer(row, 5, "La remise du passeport précédent pour renouvellement est à clarifier dans un dossier de perte.")
    if i == 9:
        # Les en-têtes du portail introduisent plusieurs sous-listes.
        for j in range(1,15):
            defer(row, j, "Vérifier le motif et les justificatifs dans le bloc correspondant.")
        for n, value, name in [(4,"expiration","Ancienne carte nationale à remettre"),
                               (7,"adresse","Original de l’ancienne carte nationale à remettre")]:
            d = row.documents[n-1]
            d.name, d.document_id = name, "ancienne_cni_" + value
            d.review, d.mandatory = False, True
            d.condition = Condition(field="motif_cni", operator="eq", value=value)
            d.original_condition = row.documents[n-4].name if n==4 else row.documents[4].name
            row.review = [s for s in row.review if not s.startswith(f"Pièce {n} :")]
        row.questions = [Question(id="motif_cni",label="Quel est le motif unique du renouvellement ?",
                                  options=["expiration","adresse","autre_ou_multiple"])]
        row.review.append("Pour tout autre motif ou cumul, suspendre le score. En-têtes de groupes aux lignes 1, 5, 8 et 11.")
    if i == 11:
        branch(row,3,"deces_epoux","L’époux est-il décédé ?", "Certificat de décès de l’époux",
               "en cas de décès","certificat_deces_epoux")
        defer(row,6,"Fin de déclaration tronquée.")
    if i == 13:
        branch(row,4,"mariage_existant","Un acte de mariage existe-t-il ?", "Acte de mariage",
               "s’il existe","acte_mariage")
        defer(row,2,"Deux titres du défunt sur la même ligne, vérifier les formats.")
    if i in (16,17):
        branch(row,2,"mre","Êtes-vous Marocain résidant à l’étranger ?", "Acte de mariage civil",
               row.documents[1].name.split("civil ")[-1],"acte_mariage_civil")
    if i == 18:
        row.review.append("Mention inattendue d’un acte de décès dans la traduction, contrôler en arabe.")
    if i == 19:
        branch(row,6,"mineur","Le demandeur est-il mineur ?", "Certificat de scolarité",
               "pour les mineurs (facultatif)", "certificat_scolarite", mandatory=False)
        photo = row.documents[4]
        photo.name, photo.document_id = "Photo couleur 4 × 3 cm sur fond blanc ou bleu", "photo_identite"
        photo.review, photo.mandatory, photo.original_condition = False, True, None
        row.review = [s for s in row.review if not s.startswith("Pièce 5 :")]
    row.questions = [q for q in row.questions if any(d.condition and d.condition.field == q.id for d in row.documents)]


def linked(rows):
    edges = relations({r.procedure_id:r for r in rows})
    # Une relation de pièce n'implique pas que le demandeur doive refaire la démarche.
    for i,j,n,kind,needle in [
        (4,18,2,"alternative","copie intégrale"),
        (5,18,3,"alternative","copie intégrale"),
        (6,18,3,"alternative","copie intégrale"),
        (9,19,2,"selon_motif","immatriculation consulaire"),
        (11,18,4,"piece","copie intégrale"),
        (14,16,1,"document_existant","livret de famille"),
    ]:
        src, dst = rows[i], rows[j]
        doc = src.documents[n-1]
        if needle not in doc.name.casefold():
            raise ValueError("Relation sans preuve")
        edges.append(dict(procedure_id=src.procedure_id, related_procedure_id=dst.procedure_id,
                          type=kind, evidence=doc.evidence, source_url=src.source_url, status="draft"))
    return edges


def collect(refresh):
    originals = json.loads((OUT/"metadata.json").read_bytes())["records"]
    previous = {x["source_url"]:Record.model_validate_json(json.dumps(x)) for x in originals}
    rows, audit = [], []
    for start in range(0,20,5):
        urls = URLS[start:start+5]
        if start==0 and not refresh and not all((STAGE/"cache"/(u.split("/")[-1]+".json")).exists() for u in urls):
            batch = [previous[u].model_copy(deep=True) for u in urls]
        else:
            batch, errors = import_procedures(urls, refresh=refresh, offline=not refresh, work=STAGE)
            if errors:
                raise ValueError(errors)
        for i,item in enumerate(batch,start):
            if item.source_url != URLS[i] or not item.fingerprint.startswith(SIGNATURES[i]):
                raise ValueError(f"Fiche modifiée, relecture nécessaire : {URLS[i]}")
            if i < 5:
                if not item.name_ar:
                    enrich_arabic(item, WORK/"cache/mtnra.xlsx")
                audit.extend(review_initial(item, i, previous[item.source_url]))
            else:
                refine(item,i)
            rows.append(validate_procedure(item))
    if len(set(x.fingerprint for x in rows)) != 20 or len(audit)!=15:
        raise ValueError("Doublon ou audit incomplet")
    return rows, audit


def build(refresh=False):
    with lock(STAGE):
        old, provenance = load(OUT)
        rows, audit = collect(refresh)
        ids = {r.procedure_id for r in rows}
        fixed = [p for p in old.procedures if p.procedure_id not in ids]
        catalog = Catalog(procedures=fixed+[x.project() for x in rows])
        sources = Sources(sources=[s for s in provenance.sources if s.procedure_id not in ids]+[
            Source(procedure_id=x.procedure_id,source=x.source,source_url=x.source_url,
                   reference=x.reference+" • "+x.method, consulted_on=x.retrieved,
                   missing=[k for k,v in x.model_dump().items() if v is None],review=x.review)
            for x in rows])
        sources.check(catalog)
        edges = linked(rows)
        docs = [d for x in rows for d in x.project().documents]
        report = dict(total=len(catalog.procedures),idarati=len(rows),projected_documents=len(docs),
                      conditions=sum(d.condition is not None for d in docs),relations=len(edges),
                      initial_review=audit)
        extras = dict(records=[x.model_dump(mode="json") for x in rows],relations=edges,
                      m1=[as_m1(x).model_dump(mode="json") for x in rows])
        for name,obj in [("metadata",extras),("review",report),("sources",sources.model_dump(mode="json")),
                         ("procedures",catalog.model_dump(mode="json"))]:
            export_json(OUT/(name+"_v2.json"),obj)
        return {k:v for k,v in report.items() if k!="initial_review"}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh",action="store_true",help="Reconsulter les vingt fiches en quatre lots")
    args = parser.parse_args()
    try:
        print(build(args.refresh))
    except Exception as exc:
        export_json(STAGE/"error.json",dict(error=str(exc)))
        raise
