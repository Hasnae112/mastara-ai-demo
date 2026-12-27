"""Mesure la recherche et la classification avec le vrai modèle EmbeddingGemma 2.

    python tests/m3_ai_eval/evaluer_recherche.py
Les chiffres annoncés viennent du jeu réservé, jamais utilisé pour les réglages.
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

from questions import (INDIRECT, OFF_TOPIC, QUESTIONS, RESERVE, RESERVE_2, TEXTS,  # noqa: E402
                       TEXTS_RESERVE)  # noqa: E402

from modules.m3_verification.ai.chatbot import Conversation, respond  # noqa: E402
from modules.m3_verification.ai.document_classifier import add_semantic_opinion, ranking  # noqa: E402
from modules.m3_verification.ai.llm_provider import LocalLLM  # noqa: E402
from modules.m3_verification.ai.rag_service import catalog_index  # noqa: E402
from modules.m3_verification.catalog import load_catalog  # noqa: E402
from modules.m3_verification.classifier import classify  # noqa: E402
from modules.m3_verification.extractor import PdfText  # noqa: E402


class Rules(LocalLLM):
    """Même application, sans aucun modèle."""
    def status(self, refresh=False):
        from modules.m3_verification.ai.llm_provider import Status
        return Status()


def outcome(question, llm, index):
    """Sujet retenu par l'assistant (proposé ou soumis à confirmation)."""
    talk = Conversation()
    reply = respond(question, talk, index, llm)
    if reply.kind == "not_found" and talk.need.subject is None:
        return None
    if talk.guess or talk.need.subject:
        return talk.guess or talk.need.subject
    entry = index.get(reply.suggestions[0].key) if reply.suggestions else None
    return entry.subjects[0] if entry and entry.subjects else "?"


def main() -> None:
    catalog, report = load_catalog(), {}
    for mode, llm in (("règles seules", Rules()), ("règles + EmbeddingGemma 2", LocalLLM())):
        index = catalog_index(catalog, llm)
        index._llm = llm
        for name, rows in (("réglage", [*QUESTIONS, *INDIRECT, *((a, b, None) for a, b in OFF_TOPIC)]),
                           ("réservé 1", RESERVE), ("réservé 2", RESERVE_2)):
            errors, times, right, invented = [], [], 0, 0
            for language, question, expected in rows:
                start = time.perf_counter()
                found = outcome(question, llm, index)
                times.append(time.perf_counter() - start)
                right += found == expected
                invented += expected is None and found is not None
                if found != expected:
                    errors.append([language, question, expected, found])
            report[f"{mode}, {name}"] = {
                "justes": right, "total": len(rows), "hors_catalogue_acceptes": invented,
                "mediane_ms": round(statistics.median(times) * 1000), "erreurs": errors}
            print(mode, name, f"{right}/{len(rows)}", "inventées:", invented, errors)
    llm, rules, ai, wrong, rows = LocalLLM(), 0, 0, 0, []
    for text, expected in [*TEXTS, *TEXTS_RESERVE]:
        found = classify(PdfText(text=text), [])
        both = add_semantic_opinion(found, text, [], llm)
        guess = both.doc_type or both.semantic_type or (
            both.semantic_label if both.semantic_label else None)
        rules += found.doc_type == expected
        ai += guess == expected
        wrong += guess is not None and guess != expected
        rows.append([text[:50], expected, found.doc_type, guess])
        print(expected, "| règles:", found.doc_type, "| avec IA:", guess,
              [(round(s, 3), k) for s, k, _ in ranking(text, [], llm)[:3]])
    report["classification"] = {"regles": rules, "avec_ia": ai, "fausses": wrong, "total": len(TEXTS) + len(TEXTS_RESERVE),
                                "detail": rows}
    print(report["classification"] | {"detail": "..."})
    (Path(__file__).parent / "resultats_recherche.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
