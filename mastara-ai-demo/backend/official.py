"""Catalogue opérationnel Idarati. Le socle et ses annexes restent en lecture seule."""
from collections import defaultdict
from pathlib import Path
import json

from modules.m3_catalog.idarati_connector import check_url
from hashlib import sha256
from modules.m3_verification.adapters import to_shared_procedure
from modules.m3_verification.catalog import (
    Catalog, _line, _records, _unconfirmed_groups, load_catalog,
)
from modules.m3_verification.classifier import resolve_type
from modules.m3_verification.models import M3Document, M3Question, UnconfirmedGroup, UnconfirmedItem
from shared.models import Source

EXTRA = Path(__file__).resolve().parents[1] / "data/idarati_complements"


def _read(name):
    return json.loads((EXTRA / name).read_text("utf-8-sig"))


def _merge(item, record, patch, proof):
    """Valider en mémoire avant d'appliquer une revue de lignes à une version précise."""
    if patch.get("source_fingerprint") != proof["fingerprint"]:
        raise ValueError("empreinte du complément différente")
    valid = {int(n) for n in proof["lines"]}
    resolved = set(patch.get("resolved_lines", []))
    pending = patch.get("to_confirm", [])
    if not resolved <= valid or any(r["line"] not in valid for r in pending):
        raise ValueError("ligne officielle absente")
    result = item.model_copy(deep=True)
    if patch.get("source_url") != proof["url"]:
        raise ValueError("adresse du complément différente")
    result.name_ar = patch.get("name_ar") or item.name_ar
    result.notes = list(dict.fromkeys([*item.notes, *patch.get("source_notes", [])]))
    questions = {q.id: q for q in result.questions}
    for obj in patch.get("questions", []):
        q = M3Question.model_validate(obj)
        questions[q.id] = q
    result.questions = list(questions.values())
    docs = {d.document_id: d for d in result.documents}
    for obj in patch.get("documents", []):
        if obj["line"] not in valid or proof["lines"][str(obj["line"])]["heading"]:
            raise ValueError("pièce sans ligne justificative")
        doc = M3Document.model_validate(obj)
        if doc.condition and doc.condition.field not in questions:
            raise ValueError("question de rattachement absente")
        doc.doc_type = resolve_type(doc.document_id, doc.name)
        if obj.get("replaces"):
            docs.pop(obj["replaces"], None)
        docs[doc.document_id] = doc
    result.documents = list(docs.values())
    replaced = resolved | {r["line"] for r in pending}
    covered = {line for d in result.documents for line in _references(d.document_id, record, patch)}
    expected = {int(n) for n, source in proof["lines"].items() if not source["heading"]}
    if covered | {r["line"] for r in pending} != expected:
        raise ValueError("lignes justificatives non couvertes")
    keep = [r for r in record["documents"] if _line(r) not in replaced]
    groups = _unconfirmed_groups(keep, result, {})
    for obj in pending:
        groups.append(UnconfirmedGroup(context=obj.get("context"), condition=obj.get("condition"),
                      items=[UnconfirmedItem(name=obj["name"], reason=obj["reason"])]))
    result.unconfirmed_groups = groups
    result.unconfirmed = list(dict.fromkeys(d.name for g in groups for d in g.items))
    return result


def snapshot(reviews=None, stored=None):
    """Fiches en vigueur : socle, compléments, corrections puis statuts.

    `stored` : (corrections, décisions) déjà lues. `reviews` fourni : lecture sans base de données.
    """
    from backend import central
    if stored is None:
        stored = central.load() if reviews is None else ({}, {})
    corrections, decisions = stored
    cat = load_catalog(include_m1=False, include_demo=False, reviews={})
    if not cat.path:
        return Catalog(messages=cat.messages + ["Catalogue Idarati indisponible."]), {}
    suffix = cat.path.name.removeprefix("procedures")
    originals = _records(cat.path, "procedures")
    records = _records(cat.path.with_name("metadata" + suffix), "records")
    sources = _records(cat.path.with_name("sources" + suffix), "sources")
    try:
        proofs = _read("provenance.json")
    except (OSError, ValueError):
        return Catalog(messages=["Preuves Idarati absentes ou illisibles."]), {}
    patches = {}
    if (EXTRA / "pieces.json").exists():
        try:
            changes = _read("pieces.json")
            if changes["version"] != 1 or not isinstance(changes["procedures"], dict):
                raise ValueError
            patches = changes["procedures"]
        except (OSError, KeyError, TypeError, ValueError):
            cat.messages.append("Compléments de pièces illisibles. Socle seul utilisé.")
    verified = []
    details = {}
    for p in cat.procedures:
        if p.source != "idarati" or p.origin != "catalog":
            continue
        key = p.procedure_id
        r, source, proof = records.get(key, {}), sources.get(key, {}), proofs.get(key, {})
        try:
            url = check_url(p.source_url or "")
            payload = json.dumps([originals[key], source, r], sort_keys=True, ensure_ascii=False).encode()
            if sha256(payload).hexdigest() != proof["catalog_hash"]:
                raise ValueError
            if not (key == "IDR_" + url.split("/")[-1] and p.idarati_metadata_available
                    and url == r["source_url"] == source["source_url"] == proof["url"]
                    and proof["fingerprint"] == r["fingerprint"]
                    and p.name == r["name_fr"] and p.administration == r["administration"]):
                raise ValueError
        except (KeyError, ValueError, TypeError):
            cat.messages.append(f"{key} écartée. Source ou version non confirmée.")
            continue
        patch = patches.get(key, {})
        if patch:
            try:
                p = _merge(p, r, patch, proof)
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                cat.messages.append(f"{key} · complément ignoré ({exc}).")
                patch = {}
        p.consulted_on = proof["checked"][:10]
        original = p
        try:
            p = central.corrected(p, corrections.get(key), proof["fingerprint"])
        except (ValueError, KeyError) as exc:
            cat.messages.append(f"{key} · correction ignorée ({exc}).")
        p.status = central.status(p, decisions.get(key))
        verified.append(p)
        details[key] = (p, r, proof, patch, original)
    cat.procedures = verified
    if not verified or len(verified) != len(proofs):
        cat.messages.append(f"{len(verified)} fiches Idarati utilisables sur {len(proofs)} contrôlées.")
    return cat, details


def catalog(reviews=None):
    return snapshot(reviews)[0]


def _lines(record, patch):
    mapping = {_d["document_id"]: _line(_d) for _d in record["documents"]}
    mapping.update({d["document_id"]: d["line"] for d in patch.get("documents", [])})
    return mapping


def _references(doc_id, record, patch):
    first = _lines(record, patch)[doc_id]
    # CNIE : les quatre motifs répètent la photo et trois répètent l'attestation.
    # Association relue pour cette empreinte uniquement, avant déduplication.
    if record["fingerprint"] == "867b8f3b1f4a27014350f0e9dc1ddff47a83628ad9531c927b025e2bbaa5c209":
        return {"photo_identite": [3, 7, 12, 15],
                "attestation_immatriculation": [2, 11, 14]}.get(doc_id, [first])
    return [first]


def record(key, details=None):
    p, r, proof, patch, _ = (snapshot()[1] if details is None else details)[key]
    by_line = defaultdict(list)
    for doc in p.documents:
        for n in _references(doc.document_id, r, patch):
            by_line[n].append(doc)
    pending = {d["line"]: d for d in patch.get("to_confirm", [])}
    originals = {_line(d): d for d in r["documents"]}
    documents = []
    for number, evidence in proof["lines"].items():
        n = int(number)
        docs = by_line[n]
        status = ("heading" if evidence["heading"] else
                  "confirm" if n in pending or not docs else "structured")
        text = pending.get(n, {}).get("name") or " / ".join(d.name for d in docs)
        documents.append(dict(line=n, text=text or originals.get(n, {}).get("name"),
                              document_ids=[d.document_id for d in docs],
                              condition=originals.get(n, {}).get("original_condition"),
                              reason=pending.get(n, {}).get("reason"), status=status,
                              sha256=evidence["sha256"]))
    fields = ("name_ar", "category", "beneficiaries", "fees", "delay", "deposit", "administration")
    return dict(procedure_id=key, url=p.source_url, title=p.name, name_ar=p.name_ar,
                administration=p.administration, delay=p.delay, fees=p.fees,
                checked=proof["checked"], fingerprint=r["fingerprint"], verified=True, notes=p.notes,
                missing=[f for f in fields if not getattr(p, f)], documents=documents)


def as_m1(key):
    p, r, proof, patch, _ = snapshot()[1][key]
    proc = to_shared_procedure(p)
    proc.source = Source(filename=p.source_url, excerpt="Documents requis")
    conditions = iter(proc.conditions)
    for doc, raw in zip(proc.required_documents, p.documents, strict=True):
        numbers = ", ".join(str(n) for n in _references(doc.id, r, patch))
        doc.source = Source(filename=p.source_url, excerpt=f"Documents requis, ligne(s) {numbers}")
        if raw.condition:
            next(conditions).source = doc.source
    return proc.model_dump(mode="json")
