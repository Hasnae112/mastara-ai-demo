"""Vecteurs des textes publics (catalogue, phrases types), gardés sur le disque.

Le premier calcul prend du temps sur processeur ; les suivants relisent ce fichier. Seuls des
textes publics passent ici : ni les questions ni les documents des citoyens.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Optional

from ..settings import DATA, setting
from .llm_provider import LocalLLM

_lock = threading.Lock()
_memory: dict[str, list[float]] = {}
_loaded: set[Path] = set()


def _file() -> Path:
    return Path(setting("MASTARA_M3_INDEX", str(DATA / "ai_index"))) / "vecteurs.json"


def _load(path: Path) -> None:
    if path not in _loaded:
        _loaded.add(path)
        try:
            _memory.update(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            pass  # absent ou abîmé : il sera recalculé


def _key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\n{text}".encode()).hexdigest()[:24]


def embed_public(llm: LocalLLM, texts: list[str], wait: bool = True) -> Optional[list[list[float]]]:
    """Vecteurs de textes PUBLICS ; seuls les textes nouveaux ou modifiés sont calculés.

    `wait=False` : s'il reste beaucoup à calculer, le calcul part en arrière-plan et la
    recherche répond tout de suite avec les règles.
    """
    if not llm.status().embedding:
        return None
    if not wait:
        if _lock.locked():
            return None
        _load(_file())
        if sum(_key(llm.embedding_model, t) not in _memory for t in texts) > 3:
            threading.Thread(target=embed_public, args=(llm, texts), daemon=True).start()
            return None
    path, keys = _file(), [_key(llm.embedding_model, t) for t in texts]
    with _lock:
        _load(path)
        absent = {k: t for k, t in zip(keys, texts) if k not in _memory}
        if absent:
            vectors = llm.embed(list(absent.values()))
            if vectors is None:
                return None
            _memory.update({k: [round(x, 5) for x in v] for k, v in zip(absent, vectors)})
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                draft = path.with_suffix(f".{os.getpid()}.tmp")
                draft.write_text(json.dumps(_memory), encoding="utf-8")
                draft.replace(path)
            except OSError:
                pass  # dossier en lecture seule : les vecteurs restent en mémoire
        return [_memory[k] for k in keys]
