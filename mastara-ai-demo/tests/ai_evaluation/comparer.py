"""Tableau comparatif des modèles, d'après les fichiers de résultats RÉELS.

Les réponses enregistrées sont rejugées avec le contrôle actuel de l'application.
"""
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
sys.stdout.reconfigure(encoding="utf-8")

from evaluer_generation import DIALOGUES  # noqa: E402

from modules.m3_verification.ai.chatbot import Conversation, respond  # noqa: E402
from modules.m3_verification.ai.llm_provider import LocalLLM, Status  # noqa: E402
from modules.m3_verification.ai.rag_service import build_context, catalog_index, problem_in  # noqa: E402
from modules.m3_verification.catalog import load_catalog  # noqa: E402

llm = LocalLLM()
llm.status = lambda refresh=False: Status()
index = catalog_index(load_catalog(), llm)
for path in sorted(HERE.glob("resultats_*_1.7b.json")):
    data, verdicts = json.loads(path.read_text(encoding="utf-8")), []
    for (language, messages), answer in zip(DIALOGUES, data["redaction"]["detail"]):
        talk = Conversation()
        for message in messages:
            reply = respond(message, talk, index, llm)
        problem = problem_in(answer["texte"], build_context(reply._procedure), reply._question, language)
        verdicts.append((language, problem))
    rows = data["redaction"]["detail"]
    print(f"\n{data['modele']} | mémoire {data['memoire_mo']} | chargement {data['chargement_s']} s")
    print("compréhension", data["comprehension"]["justes"], "/", data["comprehension"]["total"],
          "médiane", data["comprehension"]["mediane_s"], "s",
          {l: [sum(r[4] for r in data["comprehension"]["detail"] if r[0] == l),
               sum(r[0] == l for r in data["comprehension"]["detail"])] for l in ("fr", "darija", "ar")})
    print("rédaction : premier mot", statistics.median(a["premier_mot_s"] for a in rows), "s, total",
          statistics.median(a["total_s"] for a in rows), "s, max", max(a["total_s"] for a in rows), "s")
    print("gardées", sum(p is None for _, p in verdicts), "/", len(verdicts), verdicts)
    print("extraction", data["extraction"])
