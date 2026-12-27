"""RAG : la fiche trouvée est fournie au modèle local, et sa réponse est contrôlée.

Partage des rôles : le modèle explique pourquoi la démarche répond au besoin ; les pièces,
frais, délais et sources sont recopiés de la fiche par Python. L'explication est écartée si
elle avance un nombre, un lien ou une pièce, et la réponse reste complète sans elle.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Iterator, Optional

from ..catalog import Catalog, procedure_key
from ..models import M3Procedure
from ..presentation import condition_text, display_description, display_name
from ..textutils import fold, is_arabic, squash
from .llm_provider import LocalLLM, _clean
from .prompts import ANSWER, LANGUAGES, OPENING
from .retriever import CatalogIndex

_lock = threading.Lock()
_cache: dict[str, CatalogIndex] = {}

NOT_AVAILABLE = {
    "fr": "Cette information n'est pas disponible dans notre catalogue actuel. Veuillez consulter "
          "la source officielle.",
    "ar": "هذه المعلومة غير متوفرة في دليلنا الحالي. يرجى الرجوع إلى المصدر الرسمي.",
    "darija": "Had lma3louma makaynach f catalogue dyalna. Chouf lmasdar rasmi. (Cette information "
              "n'est pas disponible dans notre catalogue actuel. Veuillez consulter la source "
              "officielle.)",
}


def catalog_index(catalog: Catalog, llm: LocalLLM) -> CatalogIndex:
    """Index à jour : recalculé si le catalogue change. Il ne contient aucun document citoyen."""
    items = [(procedure_key(p), p) for p in catalog.procedures]
    stamp = CatalogIndex.fingerprint(items)
    with _lock:
        if stamp not in _cache:
            _cache.clear()
            _cache[stamp] = CatalogIndex(items, llm)
        return _cache[stamp]


# ------------------------------------------------------------------------- contexte

@dataclass
class Sheet:
    """Informations d'une fiche, séparées selon leur degré de certitude."""
    certain: list[str]
    conditional: list[tuple[str, str]]
    optional: list[str]
    uncertain: list[str]


def sheet(procedure: M3Procedure) -> Sheet:
    return Sheet(
        certain=[d.name for d in procedure.documents if d.mandatory and d.condition is None],
        conditional=[(d.name, condition_text(procedure, d)) for d in procedure.documents
                     if d.mandatory and d.condition],
        optional=[d.name for d in procedure.documents if not d.mandatory],
        uncertain=list(procedure.unconfirmed))


def build_context(procedure: M3Procedure) -> str:
    """Extrait de fiche envoyé au modèle : uniquement des données publiques du catalogue."""
    lines = [f"Démarche : {display_name(procedure)}"]
    if procedure.name_ar:
        lines.append(f"Nom arabe : {procedure.name_ar}")
    lines += [f"Description : {(display_description(procedure) or 'non précisée')[:400]}",
              f"Bénéficiaires : {(procedure.beneficiaries or 'non précisés')[:200]}"]
    # Les chevrons délimitent la donnée dans la consigne : la fiche ne peut pas les fermer.
    return "\n".join(lines).replace("<", "‹").replace(">", "›")


# ------------------------------------------------------------------- contrôle des réponses

# Pièces qu'un modèle invente volontiers ; chacune doit figurer dans la fiche pour être citée.
_DOCUMENT_WORDS = {
    "certificat médical": r"certificat medical|شهاده طبيه", "photo": r"\bphoto\w*|صور|الصوره",
    "acte de naissance": r"actes? de naissance|extrait de naissance|عقد الازدياد|رسم الولاده",
    "acte de mariage": r"actes? de mariage|عقد الزواج|رسم الزواج",
    "certificat de résidence": r"certificat de residence|justificatif de (?:domicile|residence)"
                               r"|شهاده السكني", "livret de famille": r"livret de famille|الدفتر العايلي",
    "timbre": r"\btimbres?\b|طابع|تنبر", "casier judiciaire": r"casier judiciaire|السجل العدلي",
    "relevé bancaire": r"releve bancaire|\brib\b|كشف الحساب", "procuration": r"procuration|وكاله",
    "certificat de scolarité": r"certificat de scolarite|شهاده مدرسيه",
    "passeport": r"ancien passeport|جواز السفر القديم", "visa": r"\bvisas?\b|تاشيره",
    "contrat de travail": r"contrat de travail|عقد العمل", "plan": r"\bplans?\b|تصميم|تصاميم",
    "facture": r"\bfactures?\b|فاتوره", "carte de séjour": r"carte de sejour|بطاقه الاقامه",
}


# Tournures par lesquelles un modèle se met à énumérer des pièces, des frais ou des délais
# Affirmations fréquentes chez les petits modèles et jamais vérifiables dans la fiche
_UNSUPPORTED = (r"sites? (?:officiel|web|internet)|en ligne|\bformulaire|\bguichet|dossier administratif"
                r"|\blois?\b|\bduplicata\b|\bvol\b|الموقع|عبر الانترنت|القانون")
_DEMANDS = (r"(?:fournir|apporter|joindre|presenter|preparer|munir)\b|pieces? (?:requises?|necessaires?"
            r"|obligatoires?)|documents? (?:requis|necessaires?|obligatoires?)|\bdirhams?\b|\bgratuit"
            r"|درهم|الوثايق (?:المطلوبه|اللازمه)|تقديم (?:الوثايق|نسخه)")


def _numbers(text: str) -> set[str]:
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+", fold(text))}


def _unknown_names(answer: str, source: str) -> bool:
    """Nom propre ou expression entre guillemets que ni la fiche ni la demande ne contiennent."""
    quoted = re.findall(r'[«"“]\s*([^»"”]{3,80}?)\s*[»"”]', answer)
    names = re.findall(r"(?<![.!?:«\"“\n])\s([A-ZÀ-Ý][\w’'-]{3,})", answer)
    return any(squash(w) not in source for w in quoted) or any(
        squash(w)[:6] not in source for w in names)


def problem_in(answer: str, context: str, question: str, language: str) -> Optional[str]:
    """Raison de rejeter une réponse du modèle, ou None si elle est fidèle à la fiche."""
    if not answer or len(answer) < 25:
        return "réponse vide"
    if len(answer) > 600:
        return "réponse trop longue"
    if _numbers(answer) - _numbers(f"{context} {question}"):
        return "nombre absent de la fiche"
    if re.search(r"https?://|www\.|\w+\.(?:ma|com|org|gov)\b", answer):
        return "lien non vérifié"
    flat, source = squash(answer), squash(f"{context} {question}")
    for name, pattern in _DOCUMENT_WORDS.items():
        if re.search(pattern, flat) and not re.search(pattern, source):
            return "pièce citée sans être dans la fiche"
    for found in re.findall(_UNSUPPORTED, flat):
        if found not in source:
            return "affirmation absente de la fiche"
    if re.search(r"\b(?:je|mon|ma|mes)\b|\bj'|\bانا\b", flat):
        return "réponse à la place de la personne"
    if _unknown_names(answer, source):
        return "mot ou nom absent de la fiche"
    if re.search(_DEMANDS, flat):
        return "liste de pièces, réservée à la fiche"
    arabic = sum(map(is_arabic, answer)) / max(1, sum(c.isalpha() for c in answer))
    if (language == "ar" and arabic < .5) or (language != "ar" and arabic > .4):
        return "langue inattendue"
    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\u0400-\u04ff]", answer):
        return "écriture inattendue"
    words = flat.split()
    if len(words) > 30 and len(set(words)) < len(words) * .35:
        return "répétitions"
    return None


def answer_messages(question: str, procedure: M3Procedure, language: str) -> list[dict]:
    demand = question[:400].replace("<", "‹").replace(">", "›")
    return [{"role": "system", "content": ANSWER},
            {"role": "user", "content": f"<fiche>\n{build_context(procedure)}\n</fiche>\n"
                                        f"<demande>{demand}</demande>\n"
                                        f"Réponds {LANGUAGES[language]}, en une seule phrase de 30 mots au maximum."},
            {"role": "assistant", "content": OPENING[language]}]


def _finished(text: str) -> str:
    """Coupe une dernière phrase inachevée (longueur limitée)."""
    if not text or text[-1] in ".!?؟…»":
        return text
    end = max(text.rfind(mark) for mark in ".!?؟")
    return text[:end + 1] if end > 0 else text


@dataclass
class Generated:
    text: str = ""
    accepted: bool = False
    problem: Optional[str] = None
    seconds: float = 0.0


def generate(question: str, procedure: M3Procedure, language: str, llm: LocalLLM,
             outcome: Generated) -> Iterator[str]:
    """Produit la réponse au fil de l'eau, puis remplit `outcome` avec le verdict du contrôle."""
    for piece in llm.stream(answer_messages(question, procedure, language), max_tokens=80):
        if not outcome.text:
            piece = f"{OPENING[language]} {piece.removeprefix(OPENING[language]).lstrip()}"
        outcome.text += piece
        yield piece
        if re.search(r"\w{3,}[.!؟]\s", outcome.text):  # une seule phrase
            break
    outcome.seconds = llm.last_seconds
    outcome.text = _finished(_clean(outcome.text).split("\n")[0].strip())
    if getattr(llm, "timed_out", False) and not outcome.text.endswith((".", "!", "?", "؟")):
        outcome.problem = "délai dépassé"  # aucune phrase terminée à temps
        return
    if len(outcome.text) < len(OPENING[language]) + 15:
        outcome.problem = "réponse vide"
        return
    outcome.problem = problem_in(outcome.text, build_context(procedure), question, language)
    outcome.accepted = outcome.problem is None


# --------------------------------------------------------------- réponse sans modèle

_REFERENCE = {
    "fr": "La démarche la plus proche de votre besoin est : « {name} ». Cette version ne reproduit pas la "
          "liste des pièces : consultez la fiche officielle.",
    "ar": "المسطرة الأقرب إلى طلبك هي: «\u2068{name}\u2069». لا تعرض هذه النسخة قائمة الوثائق: يرجى الرجوع "
          "إلى البطاقة الرسمية.",
    "darija": "Lmsstara li mnasba hiya : « {name} ». Had version ma fihach lista d lwra9 : chouf lfiche "
              "rasmiya."}


def template_answer(procedure: M3Procedure, language: str) -> str:
    """Réponse exacte, construite par Python à partir de la fiche."""
    if procedure.reference_only:
        return _REFERENCE[language].format(name=display_name(procedure))
    content, name = sheet(procedure), display_name(procedure)
    certain = " ; ".join(content.certain)
    if language == "ar":
        # Isolats Unicode : les noms français gardent leur sens de lecture dans la phrase arabe
        text = f"المسطرة الأقرب إلى طلبك في دليلنا هي: «\u2068{procedure.name_ar or name}\u2069»."
        if content.certain:
            text += "\nالوثائق المؤكدة:" + "".join(f"\n- \u2068{n}\u2069" for n in content.certain) + "\n"
        else:
            text += " لا يذكر الدليل وثائق مؤكدة للجميع."
        if content.conditional:
            text += f" عدد الوثائق التي تتوقف على وضعيتك: {len(content.conditional)}."
        if content.uncertain:
            text += f" عدد الوثائق التي تحتاج إلى تأكيد لدى الإدارة: {len(content.uncertain)}."
        return text
    start = ("Lmsstara li mnasba f catalogue dyalna hiya" if language == "darija"
             else "La démarche la plus proche de votre besoin dans notre catalogue est")
    text = f"{start} : « {name} »."
    text += f" Pièces certaines : {certain}." if certain else (
        " Le catalogue n'indique aucune pièce certaine pour tout le monde.")
    if content.conditional:
        n = len(content.conditional)
        text += f" {n} pièce{'s dépendent' if n > 1 else ' dépend'} de votre situation."
    if content.uncertain:
        n = len(content.uncertain)
        text += f" {n} autre{'s restent' if n > 1 else ' reste'} à confirmer auprès de l'administration."
    return text


_FACTS = {
    "fees": (r"\bfrais\b|\bprix\b|combien (?:ca )?cout\w*|\bcout\w*|\btarif\w*|\bpayer\b|ch7al|chhal|taman"
             r"|\bthaman|ثمن|الثمن|كم ثمن|الرسوم|المبلغ|شحال",
             {"fr": "Frais indiqués par la source", "ar": "الرسوم حسب المصدر",
              "darija": "Taman 3la 7sab lmasdar"}),
    "delay": (r"\bdelai\w*|combien de temps|\bduree\b|quand (?:est ce|sera)|chhal d lwa9t|ch7al d lwe9t"
              r"|\bmoudda\b|\blwe?9t\b|المده|الاجل|كم من الوقت|الوقت",
              {"fr": "Délai indiqué par la source", "ar": "الأجل حسب المصدر",
               "darija": "Lmoudda 3la 7sab lmasdar"}),
    "deposit": (r"\bou (?:dois|faut|deposer|aller|est)|\bguichet\b|\badresse du\b|quelle administration"
                r"|\bfin n\w+|\bfin\b|\bfayn\b|اين|فين|مكان الايداع",
                {"fr": "Lieu de dépôt indiqué par la source", "ar": "مكان الإيداع حسب المصدر",
                 "darija": "Fin tdfe3 ldossier 3la 7sab lmasdar"}),
}


def asked_fact(question: str) -> Optional[str]:
    flat = squash(question)
    order = ("delay", "fees", "deposit")  # « combien de temps » avant « combien »
    return next((f for f in order if re.search(_FACTS[f][0], flat)), None)


def fact_answer(procedure: M3Procedure, fact: str, language: str) -> str:
    """Frais, délai, lieu : recopiés de la fiche, jamais rédigés par le modèle."""
    value = getattr(procedure, fact)
    return f"{_FACTS[fact][1][language]} : {value}." if value else NOT_AVAILABLE[language]
