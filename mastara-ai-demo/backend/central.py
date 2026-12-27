"""Catalogue central : corrections tracées, décisions et publication des fiches Idarati.

Les fichiers d'origine ne changent jamais. Une correction est enregistrée à part avec sa référence,
sa justification et son auteur ; elle s'applique à la lecture. Une validation vaut pour un contenu
précis : si la fiche change, elle redevient un brouillon.
"""
from __future__ import annotations

import json
from hashlib import sha256
from uuid import uuid4

from backend.accounts import database, require
from backend.contracts import ConflictError
from modules.m3_verification.classifier import resolve_type
from modules.m3_verification.models import M3Procedure

FIELDS = {"name_ar": 400, "description": 1000, "administration": 300, "beneficiaries": 300, "fees": 600,
          "delay": 100, "deposit": 600, "category": 100}
STATUSES = ("draft", "validated", "rejected")


# ------------------------------------------------------------------ lecture

def basis(item: M3Procedure) -> str:
    """Empreinte du contenu d'une fiche, sans son statut ni sa date de contrôle."""
    content = item.model_dump(mode="json", exclude={"status", "consulted_on"})
    return sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load(db=None) -> tuple[dict, dict]:
    """(corrections, décisions) par fiche."""
    if db is None:
        with database() as db:
            return load(db)
    corrections = {r["procedure"]: {**dict(r), "changes": json.loads(r["changes"])}
                   for r in db.execute("SELECT * FROM corrections")}
    decisions = {r["procedure"]: dict(r) for r in db.execute(
        "SELECT r.*, b.basis FROM reviews r LEFT JOIN review_basis b USING(procedure)")}
    return corrections, decisions


def corrected(item: M3Procedure, correction: dict | None, fingerprint: str) -> M3Procedure:
    """Fiche corrigée ; une correction écrite pour une autre version de la page est ignorée."""
    if not correction:
        return item
    if correction["fingerprint"] != fingerprint:
        raise ValueError("correction écrite pour une autre version de la page officielle")
    result, changes = item.model_copy(deep=True), correction["changes"]
    for name, value in changes.get("fields", {}).items():
        setattr(result, name, value if value or name not in ("description", "administration") else "")
    known = {d.document_id: d for d in result.documents}
    for key, values in changes.get("documents", {}).items():
        document = known[key]
        for name, value in values.items():
            setattr(document, name, value)
        document.doc_type = resolve_type(document.document_id, document.name)
    return result


def status(item: M3Procedure, decision: dict | None) -> str:
    """Statut en vigueur : une décision prise sur un autre contenu ne vaut plus."""
    if not decision or decision["status"] not in STATUSES or decision["basis"] != basis(item):
        return "draft"
    return decision["status"]


def blockers(item: M3Procedure) -> list[str]:
    """Ce qui empêche de valider une fiche."""
    found = ["Cette fiche est un simple lien."] if item.reference_only else []
    if item.unconfirmed:
        found.append(f"{len(item.unconfirmed)} ligne(s) restent à confirmer par l'administration.")
    if not item.documents:
        found.append("Aucune pièce n'est connue.")
    return found + list(item.warnings)


# ------------------------------------------------------------------ écriture

def _log(db, procedure: str, action: str, author: int, note: str = "", reference: str = "",
         detail: dict | None = None) -> None:
    db.execute("""INSERT INTO catalog_events(procedure,action,note,reference,detail,author)
        VALUES(?,?,?,?,?,?)""", (procedure, action, note, reference,
                                 json.dumps(detail or {}, ensure_ascii=False), author))


def _read(procedure_id: str) -> tuple[M3Procedure, M3Procedure, dict, tuple]:
    """(fiche en vigueur, fiche avant correction, preuve, état lu), sans verrouiller la base."""
    from backend import official
    stored = load()
    found = official.snapshot(stored=stored)[1].get(procedure_id)
    if found is None:
        raise ValueError("Fiche Idarati introuvable, ou source non vérifiée.")
    return found[0], found[4], found[2], _state(stored, procedure_id)


def _state(stored: tuple[dict, dict], procedure_id: str) -> tuple:
    return stored[0].get(procedure_id), stored[1].get(procedure_id)


def _unchanged(db, procedure_id: str, state: tuple) -> None:
    """Contrôle fait sous verrou : personne n'a modifié la fiche pendant sa lecture."""
    if _state(load(db), procedure_id) != state:
        raise ConflictError("La fiche a été modifiée entre-temps.")


def _text(value, label: str, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{label} : texte de {limit} caractères au plus attendu.")
    return value.strip() or None


def _clean(changes: dict, original: M3Procedure) -> dict:
    """Garde seulement ce qui diffère de la fiche d'origine."""
    if not isinstance(changes, dict) or not set(changes) <= {"fields", "documents"}:
        raise ValueError("Correction mal formée.")
    fields, documents = {}, {}
    for name, value in (changes.get("fields") or {}).items():
        if name not in FIELDS:
            raise ValueError(f"Le champ « {name} » ne se corrige pas.")
        value = _text(value, name, FIELDS[name])
        if name == "administration" and not value:
            raise ValueError("L'administration est obligatoire.")
        if (value or None) != (getattr(original, name) or None):
            fields[name] = value
    known = {d.document_id: d for d in original.documents}
    for key, values in (changes.get("documents") or {}).items():
        if key not in known or not isinstance(values, dict) or not set(values) <= {
                "name", "mandatory", "validity_days", "help"}:
            raise ValueError("Pièce inconnue ou correction mal formée.")
        kept = {}
        for name, value in values.items():
            if name == "name":
                value = _text(value, "Pièce", 300)
                if not value:
                    raise ValueError("Chaque pièce doit avoir un nom.")
            elif name == "help":
                value = _text(value, "Précision", 600)
            elif name == "mandatory" and not isinstance(value, bool):
                raise ValueError("Une pièce est obligatoire ou facultative.")
            elif name == "validity_days" and value is not None and (
                    isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= 36500):
                raise ValueError("Validité : nombre entier de jours attendu.")
            if value != getattr(known[key], name):
                kept[name] = value
        if kept:
            documents[key] = kept
    return {k: v for k, v in (("fields", fields), ("documents", documents)) if v}


def correction(token: str, procedure_id: str) -> dict:
    """Correction en vigueur et valeurs d'origine, pour le formulaire."""
    require(token, "admin")
    current, original, _, (stored, _) = _read(procedure_id)
    return {"revision": stored["revision"] if stored else "", "changes": stored["changes"] if stored else {},
            "original": original, "current": current}


def correct(token: str, procedure_id: str, changes: dict, *, note: str, reference: str,
            expected_revision: str) -> M3Procedure:
    author = require(token, "admin")["id"]
    if not note.strip() or not reference.strip():
        raise ValueError("Indiquez la justification et la référence vérifiée.")
    before, original, proof, state = _read(procedure_id)
    stored = state[0]
    if (stored["revision"] if stored else "") != expected_revision:
        raise ConflictError("La fiche a été corrigée entre-temps.")
    changes = _clean(changes, original)
    if changes == (stored["changes"] if stored else {}):
        raise ValueError("Aucune modification à enregistrer.")
    after = corrected(original, {"changes": changes, "fingerprint": proof["fingerprint"]}, proof["fingerprint"])
    after = after.model_copy(update={"status": "draft"})
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        _unchanged(db, procedure_id, state)
        if changes:
            db.execute("""INSERT OR REPLACE INTO corrections(procedure,changes,fingerprint,revision,author)
                VALUES(?,?,?,?,?)""", (procedure_id, json.dumps(changes, ensure_ascii=False),
                                       proof["fingerprint"], uuid4().hex, author))
        else:
            db.execute("DELETE FROM corrections WHERE procedure=?", (procedure_id,))
        # Une nouvelle décision est toujours nécessaire, même après un retour à l'original.
        db.execute("DELETE FROM reviews WHERE procedure=?", (procedure_id,))
        db.execute("DELETE FROM review_basis WHERE procedure=?", (procedure_id,))
        _log(db, procedure_id, "corrected" if changes else "restored", author, note.strip(), reference.strip(),
             {"changes": _difference(before, after), "unpublished": before.status == "validated"})
    return after


def _difference(before: M3Procedure, after: M3Procedure) -> list[list]:
    """[libellé, avant, après] pour le journal."""
    rows = [[name, getattr(before, name), getattr(after, name)] for name in FIELDS
            if getattr(before, name) != getattr(after, name)]
    for old, new in zip(before.documents, after.documents, strict=True):
        rows += [[f"{old.name} : {name}", getattr(old, name), getattr(new, name)]
                 for name in ("name", "mandatory", "validity_days", "help") if getattr(old, name) != getattr(new, name)]
    return rows


def decide(token: str, procedure_id: str, wanted: str, note: str) -> M3Procedure:
    """Valide (et publie), rejette ou remet en brouillon."""
    author = require(token, "admin")["id"]
    if wanted not in STATUSES or not note.strip():
        raise ValueError("Statut ou justification invalide.")
    item, _, _, state = _read(procedure_id)
    if wanted == "validated" and (found := blockers(item)):
        raise ValueError(" ".join(found))
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        _unchanged(db, procedure_id, state)
        _write(db, author, item, wanted, note.strip())
    return item.model_copy(update={"status": wanted})


def _write(db, author: int, item: M3Procedure, wanted: str, note: str) -> None:
    key = item.procedure_id
    db.execute("INSERT OR REPLACE INTO reviews(procedure,status,note,author) VALUES(?,?,?,?)",
               (key, wanted, note, author))
    db.execute("INSERT OR REPLACE INTO review_basis(procedure,basis) VALUES(?,?)", (key, basis(item)))
    _log(db, key, wanted, author, note, detail={"before": item.status})


def validate_ready(token: str, note: str) -> list[str]:
    """Valide en une fois les brouillons que rien ne bloque. Les fiches rejetées ne bougent pas.

    Les fiches sont lues et contrôlées avant de verrouiller la base : les citoyens continuent de
    travailler. Tout est enregistré, ou rien.
    """
    author = require(token, "admin")["id"]
    if not note.strip():
        raise ValueError("Statut ou justification invalide.")
    from backend import official
    stored = load()
    ready = [p for p in official.snapshot(stored=stored)[0].procedures if p.status == "draft" and not blockers(p)]
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if load(db) != stored:
            raise ConflictError("Le catalogue a été modifié entre-temps. Recommencez.")
        for item in ready:
            _write(db, author, item, "validated", note.strip())
    return [item.procedure_id for item in ready]


def journal(token: str, procedure_id: str | None = None, limit: int = 200) -> list[dict]:
    """Décisions, corrections et dépendances attestées, de la plus récente à la plus ancienne."""
    require(token, "admin")
    with database() as db:
        rows = [{**dict(r), "detail": json.loads(r["detail"])} for r in db.execute(
            """SELECT e.id,e.procedure,e.action,e.note,e.reference,e.detail,e.updated,u.name AS author
               FROM catalog_events e LEFT JOIN users u ON u.id=e.author
               WHERE ? IS NULL OR e.procedure=? ORDER BY e.id DESC LIMIT ?""",
            (procedure_id, procedure_id, limit))]
        rows += [{"id": r["id"], "procedure": r["dependent"], "action": "link_" + r["action"], "note": r["excerpt"],
                  "reference": r["reference"], "detail": {"prerequisite": r["prerequisite"]},
                  "updated": r["updated"], "author": r["name"]} for r in db.execute(
            """SELECT e.*,u.name FROM link_events e LEFT JOIN users u ON u.id=e.author
               WHERE ? IS NULL OR e.dependent=? OR e.prerequisite=? ORDER BY e.id DESC LIMIT ?""",
            (procedure_id, procedure_id, procedure_id, limit))]
    return sorted(rows, key=lambda r: r["updated"], reverse=True)[:limit]
