"""Préparation isolée, à partir de la seule révision inspectée, sans publication."""
from hashlib import sha256
import json
from pathlib import Path

from .schema import Catalog, Sources
from .importer import export
from ..m3_ocr.text import normalize

BASE = Path(__file__).resolve().parents[2]/"data/m3_catalog"
FROZEN = {
    "procedures":"94c70bf09551d55be08c6e24a77d92144392e0c3674c6dc1facf5dffb1620630",
    "metadata":"9d17e24a6241755cf577e0291fcda12cc074bdd1c92da465c4f844ee627c345f",
    "sources":"3bd697b183dbf8ec959da8f6f891cd5ab4eb9b98299775b14fde1d41728df2c9",
    "review":"04a7cf5504c22b47ecba01a89640f2b07a350af696a88cbd8ab4509d715dc3dc",
}


def verify_snapshot(folder):
    inputs = {}
    for key, expected in FROZEN.items():
        raw = (folder/(key+"_v2.json")).read_bytes()
        if sha256(raw).hexdigest()!=expected:
            raise ValueError(f"{key} modifié depuis la revue. Comparer les versions avant toute reprise.")
        inputs[key] = raw
    return inputs


def profile_warnings(pid, answers):
    if pid=="PROC_001":
        profile, address = answers.get("profil"), answers.get("adresse_differente")
        if profile not in {"marocain_maroc_ou_etranger","etranger_residant_maroc"} or address not in {"oui","non","sans_cni"}:
            return ["profil_incomplet"]
        if (profile=="etranger_residant_maroc") != (address=="sans_cni"):
            return ["profil_adresse_a_revoir"]
        if answers.get("cession") not in {"oui","non"}:
            return ["cession_inconnue"]
    if pid=="IDR_89e0050f-6d4e-4027-97a9-882da35846a5" and answers.get("motif_cni") not in {"expiration","adresse"}:
        return ["motif_non_couvert"]
    return []


def duplicate_labels(proc):
    # Ne pas fusionner deux justificatifs simplement parce qu'ils sont synonymes.
    index, flags = {}, []
    for d in proc.documents:
        label = normalize(d.name)
        if label in index:
            flags.append([index[label],d.document_id])
        index[label]=d.document_id
    return flags


def candidate():
    inputs = verify_snapshot(BASE)
    catalog = Catalog.model_validate_json(inputs["procedures"])
    sources = Sources.model_validate_json(inputs["sources"])
    sources.check(catalog)
    form = next(p for p in catalog.procedures if p.procedure_id=="PROC_006")
    if form.source!="official" or not form.name.startswith("[Fictif] "):
        raise ValueError("Réexaminer le libellé")
    form.name = form.name.removeprefix("[Fictif] ")
    review = json.loads(inputs["review"])["initial_review"]
    records = {x["procedure_id"]:x for x in json.loads(inputs["metadata"])["records"]}
    pending = []
    for entry in review:
        if entry["decision"]!="validation_humaine":
            continue
        row = records[entry["procedure_id"]]
        piece = next(d for d in row["documents"] if d["evidence"]==f"Documents requis, ligne {entry['line']}")
        if not piece["review"] or row["source_url"]!=entry["url"]:
            raise ValueError("Extrait désynchronisé")
        pending.append(dict(**entry, title=row["name_fr"], excerpt=piece["name"],
                            condition_excerpt=piece["original_condition"], enabled=False))
    manifest = dict(version="v2.1-candidate",status="draft",parent_sha256=FROZEN,
        change="PROC_006 • retrait du préfixe fictif incohérent, sans changement de règle.",
        review=pending,possible_duplicates={p.procedure_id:dups for p in catalog.procedures if (dups:=duplicate_labels(p))},
        alternatives=[dict(procedure_id=p.procedure_id, field=q.id,
            branches={d.condition.value:d.document_id for d in p.documents if d.condition and d.condition.field==q.id})
            for p in catalog.procedures for q in p.questions if q.id in {"preuve_residence","bien_immatricule"}])
    return catalog,sources,manifest


if __name__=="__main__":
    target = BASE.parent/"m3_candidate_v2_1"
    cat, src, info = candidate()
    export(target,cat,src)
    info["candidate_sha256"] = sha256((target/"procedures.json").read_bytes()).hexdigest()
    (target/"manifest.json").write_text(json.dumps(info,ensure_ascii=False,indent=2)+"\n","utf8")
