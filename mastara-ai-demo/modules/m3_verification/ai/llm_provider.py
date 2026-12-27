"""Accès aux modèles locaux servis par Ollama, sur cette machine uniquement.

Garanties vérifiées par le code : adresse de bouclage obligatoire, modèles « cloud »
refusés, aucun proxy, aucune clé. Si Ollama est absent, tout renvoie None et le reste de
l'application continue sans IA générative.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

import requests

from ..settings import is_cloud, setting

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3:1.7b"
DEFAULT_EMBEDDING = "embeddinggemma-2:270m"
_STATUS_SECONDS = 8
_CONTEXT = 4096


def max_seconds() -> float:
    """Délai maximal d'une explication du modèle ; au-delà, la réponse de la fiche reste seule."""
    try:
        return min(120.0, max(3.0, float(setting("MASTARA_LLM_DELAI", "20"))))
    except ValueError:
        return 20.0


@dataclass
class Status:
    chat: bool = False         # assistant génératif utilisable
    embedding: bool = False    # recherche par le sens utilisable
    reason: str = ""


class LocalLLM:
    def __init__(self, url: Optional[str] = None, model: Optional[str] = None,
                 embedding_model: Optional[str] = None) -> None:
        self.url = (url or setting("MASTARA_OLLAMA_URL", DEFAULT_URL)).rstrip("/")
        self.model = model or setting("MASTARA_LLM_MODEL", DEFAULT_MODEL)
        self.embedding_model = embedding_model or setting("MASTARA_EMBED_MODEL", DEFAULT_EMBEDDING)
        self._session = requests.Session()
        self._session.trust_env = False  # ignore tout proxy : le trafic reste sur la machine
        self._status: tuple[float, Status] = (0.0, Status())
        self.last_seconds = 0.0
        self.timed_out = False
        self._warmed = False

    # ------------------------------------------------------------------------- état

    def _refusal(self) -> str:
        if is_cloud():
            return ("L'explication par modèle génératif existe seulement dans la version installée "
                    "localement.")
        if setting("MASTARA_LLM", "1").lower() in ("0", "non", "false"):
            return "L'assistant génératif est désactivé."
        if urlparse(self.url).hostname not in ("127.0.0.1", "localhost", "::1"):
            return "Adresse refusée : seul un modèle installé sur cette machine est autorisé."
        if "cloud" in f"{self.model} {self.embedding_model}".lower():
            return "Modèle refusé : les modèles « cloud » d'Ollama ne sont pas autorisés."
        return ""

    def status(self, refresh: bool = False) -> Status:
        stamp, known = self._status
        if not refresh and time.monotonic() - stamp < _STATUS_SECONDS and stamp:
            return known
        reason = self._refusal()
        state = Status(reason=reason)
        if not reason:
            try:
                reply = self._session.get(f"{self.url}/api/tags", timeout=1.5)
                reply.raise_for_status()
                names = {m["name"] for m in reply.json().get("models", [])}
                names |= {n.removesuffix(":latest") for n in names}
                state.chat, state.embedding = self.model in names, self.embedding_model in names
                if not state.chat:
                    state.reason = f"Le modèle local « {self.model} » n'est pas installé."
            except (requests.RequestException, ValueError, KeyError, TypeError):
                state.reason = "Ollama n'est pas démarré sur cette machine."
        self._status = (time.monotonic(), state)
        return state

    def warm_up(self) -> None:
        """Charge les modèles en arrière-plan, pour que la première réponse soit plus rapide."""
        if self._warmed or not self.status().chat:
            return
        self._warmed = True
        for path, model in (("chat", self.model), ("embed", self.embedding_model)):
            threading.Thread(target=self._load, args=(path, model), daemon=True).start()

    def _load(self, path: str, model: str) -> None:
        body = {"messages": []} if path == "chat" else {"input": "a"}
        try:
            # Même contexte que les vraies demandes, sinon Ollama rechargerait le modèle
            options = {"options": {"num_ctx": _CONTEXT}} if path == "chat" else {}
            requests.post(f"{self.url}/api/{path}", timeout=(3, 120), proxies={"http": None, "https": None},
                          json={"model": model, "keep_alive": "15m", **body, **options})
        except requests.RequestException:
            self._warmed = False

    # ----------------------------------------------------------------------- génération

    def _payload(self, messages: list[dict], max_tokens: int, temperature: float,
                 stream: bool) -> dict[str, Any]:
        return {"model": self.model, "messages": messages, "stream": stream, "think": False,
                "keep_alive": "15m",
                "options": {"num_ctx": _CONTEXT, "num_predict": max_tokens, "temperature": temperature,
                            "repeat_penalty": 1.1, "seed": 7}}

    def chat(self, messages: list[dict], max_tokens: int = 220, temperature: float = .2,
             schema: Optional[dict] = None, timeout: float = 120) -> Optional[str]:
        if not self.status().chat:
            return None
        payload = self._payload(messages, max_tokens, temperature, False)
        if schema:
            payload["format"] = schema
        start = time.perf_counter()
        try:
            reply = self._session.post(f"{self.url}/api/chat", json=payload, timeout=(3, timeout))
            reply.raise_for_status()
            text = reply.json()["message"]["content"]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return None
        finally:
            self.last_seconds = time.perf_counter() - start
        return _clean(text) or None

    def stream(self, messages: list[dict], max_tokens: int = 220, temperature: float = .2,
               timeout: Optional[float] = None) -> Iterator[str]:
        """Morceaux de réponse au fil de l'eau ; s'arrête sans erreur si Ollama tombe.

        `timeout` limite l'attente du premier mot et la durée totale ; `timed_out` le signale.
        """
        timeout = timeout or max_seconds()
        self.timed_out = False
        if not self.status().chat:
            return
        start = time.perf_counter()
        try:
            with self._session.post(f"{self.url}/api/chat", stream=True, timeout=(3, timeout),
                                    json=self._payload(messages, max_tokens, temperature, True)) as r:
                r.raise_for_status()
                for line in r.iter_lines(chunk_size=1):
                    if time.perf_counter() - start > timeout:
                        self.timed_out = True
                        return
                    if line:
                        piece = json.loads(line).get("message", {}).get("content", "")
                        if piece:
                            yield piece
        except requests.Timeout:
            self.timed_out = True
        except (requests.RequestException, ValueError, AttributeError):
            return
        finally:
            self.last_seconds = time.perf_counter() - start

    def chat_json(self, messages: list[dict], schema: dict, max_tokens: int = 200,
                  timeout: float = 120) -> Optional[dict]:
        """Réponse contrainte par un schéma ; None si elle n'est pas un objet JSON."""
        text = self.chat(messages, max_tokens, 0, schema, timeout)
        try:
            value = json.loads(text or "")
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    # ------------------------------------------------------------------------ similarité

    def embed(self, texts: list[str], timeout: float = 120) -> Optional[list[list[float]]]:
        if not texts or not self.status().embedding:
            return None
        try:
            reply = self._session.post(
                f"{self.url}/api/embed", timeout=(3, timeout),
                json={"model": self.embedding_model, "input": texts, "keep_alive": "15m"})
            reply.raise_for_status()
            vectors = reply.json()["embeddings"]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return None
        return vectors if len(vectors) == len(texts) else None


def _clean(text: str) -> str:
    """Retire un éventuel raisonnement et la mise en forme Markdown."""
    import re
    text = re.sub(r"<think>.*?(?:</think>|$)", "", text, flags=re.S)
    return re.sub(r"\*\*|__|^#+\s*", "", text, flags=re.M).strip()


@lru_cache(maxsize=1)
def local_llm() -> LocalLLM:
    """Client partagé : il ne contient aucune donnée citoyenne, seulement la connexion."""
    return LocalLLM()


def display_name(model: str) -> str:
    return {"qwen3:1.7b": "Qwen3 1.7B", "lfm3:1.7b": "LFM3 1.7B",
            "embeddinggemma-2:270m": "EmbeddingGemma 2 270M"}.get(model, model)
