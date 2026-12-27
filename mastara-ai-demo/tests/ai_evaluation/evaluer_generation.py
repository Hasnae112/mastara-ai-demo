"""Compare les modèles génératifs RÉELS, un par un (mémoire limitée).

    python tests/m3_ai_eval/evaluer_generation.py lfm3:1.7b
Écrit un fichier JSON à côté du script. Toutes les données sont fictives.
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

os.environ["MASTARA_LLM_DELAI"] = "60"  # mesure le temps réel, sans coupure

import requests  # noqa: E402
from questions import INDIRECT, RESERVE  # noqa: E402

from modules.m3_verification.ai.chatbot import Conversation, respond, stream, understand_with_llm  # noqa: E402
from modules.m3_verification.ai.intelligent_extractor import extract_with_llm  # noqa: E402
from modules.m3_verification.ai.llm_provider import LocalLLM  # noqa: E402
from modules.m3_verification.ai.rag_service import catalog_index  # noqa: E402
from modules.m3_verification.catalog import load_catalog  # noqa: E402
from modules.m3_verification.models import ExtractedFields  # noqa: E402

DIALOGUES = [  # (langue, échanges menant à une fiche)
    ("fr", ["Je souhaite faire un passeport pour mon fils.", "10 ans", "En France"]),
    ("fr", ["Quels sont les documents nécessaires pour construire ?"]),
    ("fr", ["J'habite en France et je souhaite renouveler ma CIN."]),
    ("darija", ["Bghit ndir passeport l weldi, 3mro 14 3am, f franca"]),
    ("darija", ["dda3 liya livret de famille"]),
    ("ar", ["أريد الحصول على رخصة البناء"]),
    ("ar", ["أحتاج إلى جواز سفر لابنتي، عمرها 8 سنوات، في فرنسا"]),
    ("ar", ["ضاع مني الدفتر العائلي"]),
]
DOCUMENTS = [  # textes sans étiquettes habituelles, pour que les règles échouent
    ("Royaume du Maroc. Commune de Fès. Nous soussignés certifions que Madame Sara El Amrani, née à Fès le "
     "12/03/1990, demeure au 14 rue des Orangers, Fès. Fait à Fès le 02/12/2026.",
     {"person_name": "Sara El Amrani", "birth_date": "12/03/1990", "issue_date": "02/12/2026",
      "address": "14 rue des Orangers", "authority": "Commune de Fès"}),
    ("Document d'identité fictif. Titulaire Karim Bennani. Validité jusqu'au 30/06/2031. Identifiant ZZ123456.",
     {"person_name": "Karim Bennani", "expiry_date": "30/06/2031", "id_number": "ZZ123456"}),
    ("Préfecture fictive de Rabat. Le présent titre, remis le 05 01 2026, concerne Youssef Alaoui.",
     {"person_name": "Youssef Alaoui", "authority": "Préfecture fictive de Rabat"}),
]


def main(model: str) -> None:
    llm = LocalLLM(model=model)
    if not llm.status().chat:
        sys.exit(llm.status().reason)
    index, report = catalog_index(load_catalog(), llm), {"modele": model}
    start = time.perf_counter()
    llm.chat([{"role": "user", "content": "Bonjour"}], max_tokens=5)
    report["chargement_s"] = round(time.perf_counter() - start, 1)
    running = requests.get(f"{llm.url}/api/ps", timeout=5).json()["models"]
    report["memoire_mo"] = {m["name"]: round(m["size"] / 2**20) for m in running}

    rows, times = [], []
    for language, question, expected in INDIRECT[::3] + RESERVE[::3]:
        found = understand_with_llm(question, llm)
        times.append(llm.last_seconds)
        rows.append([language, question, expected, found, found == expected])
    report["comprehension"] = {"justes": sum(r[-1] for r in rows), "total": len(rows),
                               "mediane_s": round(statistics.median(times), 1), "detail": rows}
    print("compréhension", report["comprehension"]["justes"], "/", len(rows))

    answers = []
    for language, messages in DIALOGUES:
        talk = Conversation()
        for message in messages:
            reply = respond(message, talk, index, llm)
        first, begin = None, time.perf_counter()
        pieces = []
        for piece in stream(reply, llm):
            first = first or time.perf_counter() - begin
            pieces.append(piece)
        answers.append({"langue": language, "question": messages[0], "genre": reply.kind,
                        "acceptee": reply.generated, "rejet": reply.note,
                        "premier_mot_s": round(first or 0, 1), "total_s": round(reply.seconds, 1),
                        "texte": "".join(pieces)})
        print(json.dumps(answers[-1], ensure_ascii=False))
    report["redaction"] = {"acceptees": sum(a["acceptee"] for a in answers), "total": len(answers),
                           "detail": answers}

    good = wrong = expected_total = 0
    start = time.perf_counter()
    for text, truth in DOCUMENTS:
        found = extract_with_llm([text], ExtractedFields(), llm)
        expected_total += len(truth)
        for name, value in found.items():
            right = name in truth and truth[name].lower() in value.lower()
            good, wrong = good + right, wrong + (not right)
        print("extraction", found)
    report["extraction"] = {"justes": good, "fausses": wrong, "attendues": expected_total,
                            "moyenne_s": round((time.perf_counter() - start) / len(DOCUMENTS), 1)}
    # Libère la mémoire avant le modèle suivant
    requests.post(f"{llm.url}/api/generate", json={"model": model, "keep_alive": 0}, timeout=20)
    target = Path(__file__).parent / f"resultats_{model.replace(':', '_')}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in report.items() if k not in ("comprehension", "redaction")})


if __name__ == "__main__":
    main(sys.argv[1])
