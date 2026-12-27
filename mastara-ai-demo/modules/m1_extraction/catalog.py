"""Stockage des procédures de M1 : brouillons d'extraction et catalogue validé.

- Brouillons : `data/m1_drafts/extractions.json` (tout ce que le LLM a extrait).
- Catalogue validé : `data/processed/procedures.json`. C'est le fichier que lisent
  M3 (`modules/m3_verification/catalog.py`) et M2 (page « Graphe et anomalies »).

Le dossier de données peut être changé avec la variable d'environnement
`MASTARA_DATA_DIR` (utile pour les tests).
"""

import json
import os
import re
import tempfile
from functools import wraps
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from filelock import FileLock, Timeout

from backend.contracts import ConflictError, Draft, PublicationError, Published, StorageError
from modules.m1_extraction.validator import validate_procedure

_STORAGE = "_mastara_storage"


def data_dir() -> Path:
    override = os.environ.get("MASTARA_DATA_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2] / "data"


def drafts_path() -> Path:
    return data_dir() / "m1_drafts" / "extractions.json"


def catalog_path() -> Path:
    return data_dir() / "processed" / "procedures.json"


def _read_rows(path: Path, messages: list[str] | None = None) -> list[dict]:
    """Un fichier illisible doit être réparé avant toute nouvelle publication."""

    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        if messages is not None:
            messages.append(f"Lecture impossible de {path.name}.")
            return []
        raise StorageError(f"Lecture impossible de {path.name}. Publication suspendue.") from exc

    if not isinstance(data, list):
        if messages is not None:
            messages.append(f"Structure invalide dans {path.name}.")
            return []
        raise StorageError(f"Structure invalide dans {path.name}. Publication suspendue.")
    rows = []
    for index, row in enumerate(data, 1):
        if isinstance(row, dict):
            rows.append(row)
        elif messages is not None:
            messages.append(f"{path.name}, ligne {index} ignorée : objet JSON attendu.")
        else:
            raise StorageError(f"Structure invalide dans {path.name}. Publication suspendue.")
    return rows


def _procedure(row: dict) -> dict:
    return {key: value for key, value in row.items() if key != _STORAGE}


def read_list(path: Path) -> list[dict]:
    return [_procedure(row) for row in _read_rows(path)]


def write_list(path: Path, items: list[dict]) -> None:
    """Écrit la liste de façon atomique (pas de fichier à moitié écrit)."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(items, file, ensure_ascii=False, indent=2, default=str)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_name, path)

    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)


def _dump(procedure) -> dict:
    if hasattr(procedure, "model_dump"):
        return procedure.model_dump(mode="json")

    return dict(procedure)


def _source_filename(procedure: dict) -> str | None:
    source = procedure.get("source")
    return source.get("filename") if isinstance(source, dict) else None


def serialized(func):
    @wraps(func)
    def locked(*args, **kwargs):
        try:
            data_dir().mkdir(parents=True, exist_ok=True)
            with FileLock(str(data_dir() / "m1.lock"), timeout=10):
                _recover()
                return func(*args, **kwargs)
        except (OSError, Timeout) as error:
            raise StorageError("Stockage M1 indisponible.") from error
    return locked


def _journal_path() -> Path:
    return drafts_path().parent / "transaction.json"


def _recover() -> None:
    path = _journal_path()
    if not path.exists():
        return
    updates = _read_rows(path)
    paths = {"published": catalog_path(), "drafts": drafts_path(), "retired": _retired_path()}
    if len(updates) != 1 or not updates[0] or not updates[0].keys() <= paths.keys() or any(
        not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows)
        for rows in updates[0].values()
    ):
        raise StorageError("Journal M1 illisible.")
    for key, rows in updates[0].items():
        target = paths[key]
        write_list(target, [_procedure(row) for row in rows])
        if key != "retired":
            write_list(_revision_path(target), rows)
    path.unlink()


def _transition(**updates: list[dict]) -> None:
    write_list(_journal_path(), [updates])
    _recover()


def recover_pending() -> None:
    if _journal_path().exists():
        _finish_pending()


@serialized
def _finish_pending() -> None:
    """Le décorateur rejoue l'écriture avant de rendre la main."""


def _versioned(row: dict, index: int, collection: str) -> dict:
    if _STORAGE in row:
        meta = row[_STORAGE]
        if not isinstance(meta, dict) or not isinstance(meta.get("revision"), str):
            raise StorageError("Révision M1 illisible.")
        return row
    payload = json.dumps(row, sort_keys=True, ensure_ascii=False)
    revision = uuid5(NAMESPACE_URL, f"{collection}:{index}:{payload}").hex
    meta = {"revision": revision}
    if collection == "draft":
        meta["draft_id"] = revision
    return {**row, _STORAGE: meta}


def _versioned_rows(path: Path, collection: str) -> list[dict]:
    raw = _read_rows(path)
    previous = _read_rows(_revision_path(path))
    if [_procedure(row) for row in previous] == raw:
        raw = previous
    return [_versioned(row, index, collection) for index, row in enumerate(raw)]


def _revision_path(path: Path) -> Path:
    return path.with_suffix(".revisions.json")


def _retired_path() -> Path:
    return data_dir() / "processed" / "retired_ids.json"


def _retired_ids() -> list[dict]:
    return _read_rows(_retired_path())


def _new_draft(procedure: dict, reserved_id: str | None = None) -> dict:
    return {**_procedure(procedure), "status": "draft", _STORAGE: {
        "revision": uuid4().hex, "draft_id": uuid4().hex, "reserved_id": reserved_id,
    }}


def _as_published(row: dict) -> Published:
    return {"revision": row[_STORAGE]["revision"], "procedure": _procedure(row)}


def _as_draft(row: dict) -> Draft:
    return {**_as_published(row), "draft_id": row[_STORAGE]["draft_id"]}


@serialized
def list_drafts() -> list[Draft]:
    return [_as_draft(row) for row in _versioned_rows(drafts_path(), "draft")]


@serialized
def list_published() -> list[Published]:
    return [_as_published(row) for row in _versioned_rows(catalog_path(), "published")]


@serialized
def read_published(messages: list[str]) -> list[dict]:
    return [_procedure(row) for row in _read_rows(catalog_path(), messages)]


@serialized
def add_drafts(procedures: list[dict]) -> list[Draft]:
    if not isinstance(procedures, list) or not all(isinstance(p, dict) for p in procedures):
        raise ValueError("Une liste de procédures JSON est attendue.")
    drafts = _versioned_rows(drafts_path(), "draft")
    added = [_new_draft(p) for p in procedures]
    if added:
        _transition(drafts=drafts + added)
    return [_as_draft(row) for row in added]


@serialized
def save_drafts(procedures: list, filename: str) -> str:
    """Enregistre les extractions d'un PDF ; remplace les anciennes extractions du même fichier."""

    path = drafts_path()

    kept = [
        item for item in _versioned_rows(path, "draft")
        if _source_filename(item) != filename or item[_STORAGE].get("reserved_id")
    ]

    kept.extend(_new_draft(_dump(procedure)) for procedure in procedures)
    _transition(drafts=kept)

    return str(path)


def load_catalog() -> list[dict]:
    """Procédures validées du catalogue commun."""

    try:
        return read_list(catalog_path())
    except ValueError:
        return []  # compatibilité de lecture. Les écritures utilisent le lecteur strict.


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(text).casefold()).strip("_")
    return slug[:30] or "doc"


def _unique_id(wanted: str, taken: set[str], filename: str | None) -> str:
    """M1 numérote les procédures par fichier (PROC_001 existe dans chaque PDF)."""

    if wanted not in taken:
        return wanted

    base = f"{wanted}_{_slug(Path(filename).stem)}" if filename else wanted
    candidate, number = base, 2

    while candidate in taken:
        candidate = f"{base}_{number}"
        number += 1

    return candidate


def _socle_ids() -> set[str]:
    from modules.m3_verification.catalog import catalog_paths, find_procedures

    taken = set()
    # Une version antérieure peut servir de repli au chargeur M3.
    for path in catalog_paths():
        try:
            rows = find_procedures(json.loads(path.read_text("utf-8-sig")))
        except (OSError, ValueError):
            continue
        taken.update(row["procedure_id"] for row in rows if isinstance(row.get("procedure_id"), str))
    return taken


def _reserved_ids(drafts: list[dict]) -> set[str]:
    return {row[_STORAGE]["reserved_id"] for row in drafts if row[_STORAGE].get("reserved_id")}


def _validated(procedure: dict, procedure_id: str | None = None) -> dict:
    if not isinstance(procedure, dict):
        raise PublicationError(["La procédure doit être un objet JSON."])
    stored = {**_procedure(procedure), "status": "validated"}
    if procedure_id is not None:
        stored["id"] = procedure_id
    report = validate_procedure(stored)
    if not report["valid"]:
        raise PublicationError(report["errors"])
    return {**stored, _STORAGE: {"revision": uuid4().hex}}


def _check_revision(row: dict, expected_revision: str | None) -> None:
    if row[_STORAGE]["revision"] != expected_revision:
        raise ConflictError("La procédure a changé. Rechargez-la avant de continuer.")


def _published_index(rows: list[dict], procedure_id: str) -> int | None:
    matches = [index for index, row in enumerate(rows) if row.get("id") == procedure_id]
    if len(matches) > 1:
        raise StorageError(f"Identifiant M1 dupliqué : {procedure_id}.")
    return matches[0] if matches else None


@serialized
def publish(procedure: dict, *, draft_id: str | None = None,
            expected_revision: str | None = None) -> Published:
    if (draft_id is None) != (expected_revision is None):
        raise ValueError("Un brouillon et sa révision sont nécessaires ensemble.")
    published = _versioned_rows(catalog_path(), "published")
    drafts = _versioned_rows(drafts_path(), "draft")
    reserved = None
    if draft_id is not None:
        index = next((i for i, row in enumerate(drafts) if row[_STORAGE]["draft_id"] == draft_id), None)
        if index is None:
            raise KeyError(draft_id)
        _check_revision(drafts[index], expected_revision)
        reserved = drafts.pop(index)[_STORAGE].get("reserved_id")
    taken = _socle_ids() | {row.get("id") for row in published} | _reserved_ids(drafts)
    taken.update(row["id"] for row in _retired_ids())
    if reserved and reserved in taken:
        raise ConflictError("L'identifiant réservé est déjà utilisé.")
    stored = _validated(procedure, reserved)
    stored["id"] = _unique_id(stored["id"], taken, _source_filename(stored))
    published.append(stored)
    if draft_id is None:
        _transition(published=published)
    else:
        _transition(published=published, drafts=drafts)
    return _as_published(stored)


@serialized
def update_published(procedure_id: str, procedure: dict, *, expected_revision: str) -> Published:
    rows = _versioned_rows(catalog_path(), "published")
    index = _published_index(rows, procedure_id)
    if index is None:
        raise KeyError(procedure_id)
    _check_revision(rows[index], expected_revision)
    rows[index] = _validated(procedure, procedure_id)
    _transition(published=rows)
    return _as_published(rows[index])


@serialized
def unpublish(procedure_id: str, *, expected_revision: str) -> Draft:
    rows = _versioned_rows(catalog_path(), "published")
    index = _published_index(rows, procedure_id)
    if index is None:
        raise KeyError(procedure_id)
    _check_revision(rows[index], expected_revision)
    draft = _new_draft(rows.pop(index), reserved_id=procedure_id)
    _transition(published=rows, drafts=[*_versioned_rows(drafts_path(), "draft"), draft])
    return _as_draft(draft)


@serialized
def remove_versioned(procedure_id: str, *, expected_revision: str) -> bool:
    rows = _versioned_rows(catalog_path(), "published")
    index = _published_index(rows, procedure_id)
    if index is None:
        return False
    _check_revision(rows[index], expected_revision)
    rows.pop(index)
    _transition(published=rows, retired=[*_retired_ids(), {"id": procedure_id}])
    return True


@serialized
def publish_procedure(procedure: dict) -> dict:
    """Valide une procédure revue par l'administrateur et l'ajoute au catalogue.

    - refuse la procédure si la validation de M1 signale des erreurs ;
    - passe le statut à `validated` ;
    - garantit un identifiant unique (M2 refuse les doublons) ;
    - remplace la version précédente de la même procédure (même fichier, même nom).

    Retourne la procédure telle qu'elle est enregistrée.
    """

    report = validate_procedure(procedure)

    if not report["valid"]:
        raise PublicationError(report["errors"])

    stored = _validated(procedure)

    filename = _source_filename(stored)
    catalog = _versioned_rows(catalog_path(), "published")

    # Même procédure ré-extraite : on remplace l'ancienne version.
    replaced = [
        item for item in catalog
        if _source_filename(item) == filename
        and item.get("name") == stored.get("name")
    ]
    previous_id = replaced[0].get("id") if replaced else None

    catalog = [item for item in catalog if item not in replaced]

    taken = {str(item.get("id")) for item in catalog}

    taken.update(_socle_ids())
    taken.update(_reserved_ids(_versioned_rows(drafts_path(), "draft")))
    taken.update(row["id"] for row in _retired_ids())
    if previous_id and previous_id not in taken:
        stored["id"] = previous_id
    else:
        stored["id"] = _unique_id(str(stored["id"]), taken, filename)

    catalog.append(stored)
    _transition(published=catalog)

    return _procedure(stored)


@serialized
def remove_procedure(procedure_id: str) -> bool:
    """Retire une procédure du catalogue validé. Retourne True si elle existait."""

    catalog = _versioned_rows(catalog_path(), "published")
    remaining = [item for item in catalog if item.get("id") != procedure_id]

    if len(remaining) == len(catalog):
        return False

    _transition(published=remaining, retired=[*_retired_ids(), {"id": procedure_id}])
    return True
