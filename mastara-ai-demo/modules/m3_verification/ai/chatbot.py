"""Conversation guidée vers une procédure du catalogue.

Partage des rôles :
- Python suit l'état du dialogue, pose les questions utiles (âge, résidence) et écarte les
  fiches incompatibles ;
- le modèle local comprend les demandes que les règles ne reconnaissent pas, et rédige la
  présentation de la fiche trouvée ;
- sans modèle, les mêmes étapes fonctionnent avec des réponses construites.

La conversation vit dans la session du navigateur ; rien n'est journalisé ni enregistré.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterator, Literal, Optional

from pydantic import BaseModel, Field, ValidationError

from ..models import M3Procedure
from ..textutils import is_arabic, squash
from .llm_provider import LocalLLM
from .prompts import UNDERSTAND
from .rag_service import (NOT_AVAILABLE, Generated, asked_fact, fact_answer, generate,
                          template_answer)
from .retriever import (CONCEPT_LABELS, CONCEPTS, CatalogIndex, Entry, concepts_in, guess_subject,
                        guess_subject_light, modifiers_in)

Language = Literal["fr", "ar", "darija"]


class Need(BaseModel):
    """Ce que l'on sait du besoin ; None = non dit, jamais supposé."""
    subject: Optional[str] = None
    modifiers: set[str] = Field(default_factory=set)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    child: bool = False
    abroad: Optional[bool] = None
    motive: Optional[str] = None   # motif de renouvellement : expiration | adresse
    words: str = ""                # dernière demande utile, pour la recherche


@dataclass
class Suggestion:
    key: str
    name: str
    url: Optional[str]
    validated: bool
    primary: bool = False


@dataclass
class Reply:
    """Réponse construite par Python ; `stream` y ajoute l'explication du modèle (`intro`)."""
    text: str
    language: Language
    kind: Literal["question", "proposal", "fact", "not_found", "greeting"]
    suggestions: list[Suggestion] = field(default_factory=list)
    choices: list[str] = field(default_factory=list)
    generated: bool = False
    intro: str = ""             # explication rédigée par le modèle, une fois contrôlée
    note: Optional[str] = None  # raison pour laquelle elle a été écartée
    seconds: float = 0.0
    search_seconds: float = 0.0
    _procedure: Optional[M3Procedure] = None
    _question: str = ""


# ------------------------------------------------------------------------------ langue

_DARIJA = re.compile(
    r"\b(?:bghit\w*|bghina|ndir\w*|ndiro|dyal\w*|diali?|wach|chno\w*|chnou|achno|kifach|fin|fayn|3and\w*"
    r"|weld\w*|bent\w*|lwra9|wra9|lwara9|khass\w*|3la|hna|ana|mzyan|nkhrej|nkherrej|njedded|nsawb|nsewweb"
    r"|f franca|mgharba|daba|salam|labas|chokran|ch7al|chhal|kayn\w*|makayn\w*|ila|had|li)\b|\w*[379]\w*[a-z]")


def detect_language(text: str, previous: Language = "fr") -> Language:
    letters = [c for c in text if c.isalpha()]
    if letters and sum(map(is_arabic, letters)) > len(letters) / 2:
        return "ar"
    flat = squash(text)
    hits = len(_DARIJA.findall(flat))
    if hits >= 2 or (hits and len(flat.split()) <= 4 and re.search(r"[a-z]", flat)):
        return "darija"
    return previous if len(letters) < 3 or len(flat.split()) < 2 else "fr"


# --------------------------------------------------------------------------- compréhension

_ABROAD = re.compile(
    r"a l'?\s?etranger|\bfrance\b|\bfranca\b|\bfransa\b|espagne|\bspania\b|\bsbania\b|belgique|\bbeljika\b|italie"
    r"|\btalia\b|pays-?\s?bas|hollande|allemagne|\balmania\b|canada|etats-?\s?unis|suisse|angleterre|emirats|qatar"
    r"|\bkharij\b|\blkharij\b|\bmre\b|\bparis\b|madrid|bruxelles|لخارج|الخارج|فرنسا|اسبانيا|بلجيكا|ايطاليا"
    r"|هولندا|المانيا|كندا|امريكا")
_MOROCCO = re.compile(
    r"au maroc|\bf ?lmaghrib\b|\blmaghrib\b|\bmaroc\b|\brabat\b|casablanca|\bcasa\b|\bfes\b|marrakech|agadir"
    r"|tanger|oujda|meknes|المغرب|الرباط|البيضاء|فاس|مراكش|طنجه|اكادير")
_CHILD = re.compile(
    r"\bmon (?:fils|enfant|bebe)\b|\bma fille\b|\bmes enfants\b|\benfants?\b|\bmineure?s?\b|\bbebe\b|\bwe?ldi\b"
    r"|\bweld\b|\bwladi?\b|\bbe?nti\b|\bbent\b|\bdrari\b|ولدي|بنتي|ابني|ابنتي|طفل\w*|ولادي|اطفال\w*|قاصر")
_AGE = re.compile(r"\b(\d{1,2})\s*(?:ans?|annees?|3am|3amayn|snin|sana|سنه|سنوات|سنين|عام|اعوام)\b"
                  r"|(?:عمره|عمرها|عمري|3amro|3mro|3morha|3mri|age de|j'ai)\s*(\d{1,2})\b")
_MONTHS = re.compile(r"\b\d{1,2}\s*(?:mois|chhor|شهر|اشهر|شهور)\b|\bnouveau-?\s?ne\b|حديث الولاده")
_YES = re.compile(r"^(?:oui|ouais|ah|iyeh?|wakha|yes|ok|d'accord|نعم|ايه|اه|واخا)\b")
_NO = re.compile(r"^(?:non|nn|la|lla|no|لا)\b")
_GREETING = re.compile(r"^(?:bonjour|bonsoir|salut|salam\w*(?: 3?likoum)?|coucou|hello|السلام عليكم|سلام|مرحبا)"
                       r"[\s!.,؟?]*$")


def _read_age(flat: str, expected: bool) -> Optional[int]:
    match = _AGE.search(flat)
    if match:
        return int(match.group(1) or match.group(2))
    if _MONTHS.search(flat):
        return 0
    if expected and (number := re.search(r"\b(\d{1,2})\b", flat)):
        return int(number.group(1))
    return None


def update_need(need: Need, message: str, pending: Optional[str]) -> Need:
    """Complète le besoin avec ce qui est écrit dans le message (règles seules)."""
    flat = squash(message)
    update: dict[str, Any] = {}
    subjects = concepts_in(message)
    if subjects:
        if need.subject and subjects[0] != need.subject:  # nouvelle demande : on repart de zéro
            need = Need()
        update["subject"] = subjects[0]
    update["modifiers"] = need.modifiers | modifiers_in(message)
    age = _read_age(flat, pending == "age")
    if age is not None:
        update["age"] = age
    if _CHILD.search(flat):
        update["child"] = True
        # « un passeport pour mon fils » après une demande d'adulte : l'âge n'est plus le bon
        if age is None and need.age is not None and need.age >= 18:
            update["age"] = None
    if _MOROCCO.search(flat) and not _ABROAD.search(flat):
        update["abroad"] = False
    elif _ABROAD.search(flat):
        update["abroad"] = True
    elif pending == "residence" and _NO.search(flat):
        update["abroad"] = False
    if re.search(r"expir\w*|perime\w*|\bsala\w*|انتهت|صلاحيه|سالات", flat):
        update["motive"] = "expiration"
    elif re.search(r"chang\w* d'adresse|nouvelle adresse|demenag\w*|bddel\w* (?:l)?3onwan|العنوان", flat):
        update["motive"] = "adresse"
    if not pending or subjects:
        update["words"] = message[:400]
    return need.model_copy(update=update)


class _Understood(BaseModel):
    subject: Literal["passeport", "carte_identite", "acte_naissance", "livret_famille",
                     "certificat_residence", "construire", "demolir", "habiter", "deces",
                     "immatriculation_consulaire", "taxe", "inconnu"]


def understand_with_llm(message: str, llm: LocalLLM) -> Optional[str]:
    """Sujet d'une demande que les règles n'ont pas reconnue ; None si hors catalogue."""
    raw = llm.chat_json([{"role": "system", "content": UNDERSTAND},
                         {"role": "user", "content": message[:400]}],
                        _Understood.model_json_schema(), max_tokens=30, timeout=8)
    try:
        subject = _Understood.model_validate(raw or {}).subject
    except ValidationError:
        return None
    return subject if subject in CONCEPTS else None


# ------------------------------------------------------------------------------ textes

_TEXTS: dict[str, dict[Language, str]] = {
    "greeting": {
        "fr": "Bonjour. Dites-moi avec vos mots quelle démarche vous voulez faire, par exemple : « Je "
              "veux un passeport pour mon enfant ».",
        "ar": "مرحبا. اشرح لي بكلماتك المسطرة التي تريد القيام بها، مثلا: «أريد جواز سفر لابني».",
        "darija": "Salam. Goul liya chno bghit tdir, matalan: « bghit passeport l weldi »."},
    "confirm": {
        "fr": "Je ne suis pas sûr d'avoir compris. Votre demande concerne-t-elle : {subject} ?",
        "ar": "لست متأكدا من فهم طلبك. هل يتعلق بـ: {subject}؟",
        "darija": "Ma mt2ekkedch wach fhemt. Wach katgoul 3la : {subject} ?"},
    "rephrase": {
        "fr": "D'accord. Pouvez-vous reformuler avec le nom du document ou de la démarche ?",
        "ar": "حسنا. هل يمكنك إعادة الصياغة بذكر اسم الوثيقة أو المسطرة؟",
        "darija": "Wakha. 3awd goulha b smiyt lwra9a wla lmsstara."},
    "age_child": {
        "fr": "Quel âge a votre enfant ?", "ar": "كم عمر طفلك؟", "darija": "Ch7al f 3mer weldek wla bentek?"},
    "age": {
        "fr": "Pour qui est cette démarche ? Indiquez l'âge de la personne.",
        "ar": "لمن هذه المسطرة؟ حدد عمر الشخص المعني.",
        "darija": "Lmen had lmsstara? Goul liya ch7al f 3mro."},
    "residence": {
        "fr": "Résidez-vous au Maroc ou à l'étranger ?", "ar": "هل تقيم في المغرب أم في الخارج؟",
        "darija": "Wach sakn f lmaghrib wla f lkharij?"},
    "not_found": {
        "fr": "Je ne trouve pas de démarche correspondante dans notre catalogue actuel. Vous pouvez "
              "reformuler, ou consulter le catalogue et le site Idarati.ma.",
        "ar": "لا أجد مسطرة مطابقة في دليلنا الحالي. يمكنك إعادة صياغة طلبك أو تصفح الدليل وموقع Idarati.ma.",
        "darija": "Malqitch had lmsstara f catalogue dyalna. 3awd goulha b kelmat okhrin, wla chouf "
                  "lcatalogue w Idarati.ma."},
    "morocco_only": {
        "fr": "Notre catalogue contient cette démarche ({subject}) seulement pour les Marocains résidant "
              "à l'étranger. Je ne vous propose donc pas de fiche : consultez Idarati.ma ou "
              "l'administration compétente au Maroc.",
        "ar": "يتضمن دليلنا هذه المسطرة للمغاربة المقيمين بالخارج فقط. لذلك لا أقترح عليك بطاقة: يرجى الرجوع إلى "
              "Idarati.ma أو الإدارة المختصة بالمغرب.",
        "darija": "Had lmsstara ({subject}) kayna 3andna ghir l mgharba li saknin f lkharij. Chouf Idarati.ma "
                  "wla l2idara f lmaghrib."},
    "age_out": {
        "fr": "Notre catalogue ne contient pas cette démarche pour l'âge indiqué. Consultez Idarati.ma ou "
              "l'administration compétente.",
        "ar": "لا يتضمن دليلنا هذه المسطرة للعمر المذكور. يرجى الرجوع إلى Idarati.ma أو الإدارة المختصة.",
        "darija": "Had lmsstara makaynach 3andna l had l3mer. Chouf Idarati.ma wla l2idara."},
    "several": {
        "fr": "Plusieurs démarches peuvent correspondre. Choisissez celle qui vous concerne.",
        "ar": "قد تتطابق عدة مساطر مع طلبك. اختر التي تعنيك.",
        "darija": "Kaynin bezzaf d lmasatir li y9edro ynasbo. Khtar li ka tkhssek."},
}
_CHOICES: dict[str, dict[Language, list[str]]] = {
    "confirm": {"fr": ["Oui", "Non"], "ar": ["نعم", "لا"], "darija": ["Iyeh", "Lla"]},
    "residence": {"fr": ["Au Maroc", "À l'étranger"], "ar": ["في المغرب", "في الخارج"],
                  "darija": ["F lmaghrib", "F lkharij"]},
    "age": {"fr": ["Moins de 12 ans", "De 12 à 17 ans", "18 ans ou plus"],
            "ar": ["أقل من 12 سنة", "من 12 إلى 17 سنة", "18 سنة أو أكثر"],
            "darija": ["9el mn 12 3am", "Mn 12 l 17 3am", "18 3am wla kter"]},
}
_CHOICE_AGES = {0: 8, 1: 15, 2: 30}  # âge représentatif de chaque tranche proposée


_LABELS_AR = {
    "passeport": "جواز السفر", "carte_identite": "البطاقة الوطنية للتعريف", "acte_naissance": "رسم الولادة",
    "livret_famille": "الدفتر العائلي", "certificat_residence": "شهادة السكنى", "construire": "رخصة البناء",
    "demolir": "رخصة الهدم", "habiter": "رخصة السكن", "deces": "التصريح بالوفاة",
    "immatriculation_consulaire": "التسجيل القنصلي", "taxe": "رسم السكن"}


def subject_label(subject: Optional[str], language: Language) -> str:
    return (_LABELS_AR if language == "ar" else CONCEPT_LABELS).get(subject or "", "")


def say(key: str, language: Language, **values: str) -> str:
    return _TEXTS[key][language].format(**values)


# ---------------------------------------------------------------------------- dialogue

class Conversation(BaseModel):
    """État d'une conversation, gardé dans la session."""
    need: Need = Field(default_factory=Need)
    pending: Optional[str] = None       # question posée en attente de réponse
    language: Language = "fr"
    guess: Optional[str] = None         # sujet supposé par l'IA, à confirmer
    current: Optional[str] = None       # clé de la dernière procédure proposée


def _compatible(entry: Entry, need: Need) -> bool:
    if need.age is not None and entry.ages and not entry.ages[0] <= need.age <= entry.ages[1]:
        return False
    if need.age is None and need.child and entry.ages and entry.ages[0] >= 18:
        return False
    return not (need.abroad is False and entry.abroad)


def _suggestion(entry: Entry, primary: bool = False) -> Suggestion:
    from ..presentation import display_name
    p = entry.procedure
    return Suggestion(entry.key, display_name(p), p.source_url, p.status == "validated", primary)


def respond(message: str, talk: Conversation, index: CatalogIndex, llm: LocalLLM,
            include_fictional: bool = False) -> Reply:
    """Traite un message ; modifie `talk`. La rédaction par le modèle se fait dans `stream`."""
    message = message.strip()[:600]
    choice = next((i for options in _CHOICES["age"].values() for i, o in enumerate(options)
                   if o == message), None)
    if not choice and message not in [o for v in _CHOICES.values() for x in v.values() for o in x]:
        found = detect_language(message, talk.language)
        # « 9 snin », « Paris » : une réponse courte ne change pas la langue de l'échange
        if not (talk.pending and found == "fr" and len(message.split()) <= 4):
            talk.language = found
    language = talk.language
    if _GREETING.match(squash(message)):
        return Reply(say("greeting", language), language, "greeting")

    pending, talk.pending = talk.pending, None
    if pending == "subject" and talk.guess and not concepts_in(message):
        guess, talk.guess = talk.guess, None
        if _NO.match(squash(message)):
            talk.need = Need()
            return Reply(say("rephrase", language), language, "question")
        if _YES.match(squash(message)):
            talk.need.subject = guess
            message = talk.need.words  # la demande d'origine garde ses détails
    previous = talk.need
    talk.need = update_need(talk.need, message, pending)
    if choice is not None:
        talk.need.age = _CHOICE_AGES[choice]
    need = talk.need

    # Question factuelle sur la procédure déjà proposée : réponse recopiée de la fiche
    fact = asked_fact(message)
    current = index.get(talk.current or "")
    if current and current.procedure.reference_only:
        current = None
        talk.current = None
    if fact and current and need.subject == previous.subject:
        return Reply(fact_answer(current.procedure, fact, language), language, "fact",
                     [_suggestion(current, True)])
    if current and not pending and not concepts_in(message) and _same(need, previous):
        return _follow_up(message, talk, current, llm)

    if need.subject is None and not pending:
        guess = _subject_by_meaning(message, index, llm, include_fictional)
        if guess:  # une hypothèse de l'IA se confirme avant d'aller plus loin
            talk.pending, talk.guess = "subject", guess
            return Reply(say("confirm", language, subject=subject_label(guess, language)), language,
                         "question", choices=_CHOICES["confirm"][language])
    hits = index.search(need.words, [need.subject] if need.subject else [], need.modifiers,
                        include_fictional)
    if need.subject:  # ne garde que les fiches du bon sujet, s'il y en a
        hits = [h for h in hits if need.subject in h.entry.subjects[:1]] or \
               [h for h in hits if need.subject in h.entry.subjects]
    if not hits:
        talk.current = None
        return Reply(say("not_found", language), language, "not_found")

    fitting = [h for h in hits if _compatible(h.entry, need)]
    if not fitting:
        talk.current = None
        key = "morocco_only" if need.abroad is False and all(h.entry.abroad for h in hits) else "age_out"
        return Reply(say(key, language, subject=subject_label(need.subject, language)), language,
                     "not_found")
    # Cas particuliers (perte, duplicata) : en retrait tant que la personne n'en parle pas
    def special(hit) -> set[str]:
        return hit.entry.modifiers & {"perte", "duplicata"}
    plain = [h for h in fitting if not special(h) or special(h) & need.modifiers]
    fitting = plain or fitting
    if "perte" in need.modifiers:
        fitting = [h for h in fitting if "perte" in h.entry.modifiers] or fitting

    if need.age is None and len({h.entry.ages for h in fitting if h.entry.ages}) > 1:
        talk.pending = "age"
        return Reply(say("age_child" if need.child else "age", language), language, "question",
                     choices=_CHOICES["age"][language][:2 if need.child else 3])
    if need.abroad is None and fitting[0].entry.abroad:
        talk.pending = "residence"
        return Reply(say("residence", language), language, "question",
                     choices=_CHOICES["residence"][language])

    best = fitting[0]
    close = [h for h in fitting[1:4] if h.score >= best.score * .9]
    suggestions = [_suggestion(best.entry, True), *(_suggestion(h.entry) for h in close)]
    if close and not need.modifiers and len({h.entry.ages for h in fitting[:2]}) == 1 \
            and best.score - close[0].score < .06:
        talk.current = None
        suggestions[0].primary = False
        return Reply(say("several", language), language, "proposal", suggestions)
    if best.entry.procedure.reference_only and best.entry.procedure.status == "draft":
        talk.current = None
        return Reply({
            "fr": "Cette démarche attend la validation de l’administrateur. Consultez les pièces sur Idarati.ma. "
                  "La vérification du dossier sera disponible après publication.",
            "ar": "هذه المسطرة في انتظار مصادقة المسؤول. راجع الوثائق على Idarati.ma. سيتاح فحص الملف بعد النشر.",
            "darija": "Had lmasstara katsenna lmosada9a. Chouf lwra9 f Idarati.ma. T9der tverifi dossier mlli tncher."
        }[language], language, "proposal", suggestions)
    talk.current = best.entry.key
    if fact:
        return Reply(fact_answer(best.entry.procedure, fact, language), language, "fact", suggestions)
    return Reply(template_answer(best.entry.procedure, language), language, "proposal", suggestions,
                 _procedure=best.entry.procedure, _question=need.words or message)


_DOCUMENTS = re.compile(r"\bpieces?\b|documents?|papiers?|\b(?:l|li)?wra9\w*|الوثايق|الاوراق|وثايق")


def _same(a: Need, b: Need) -> bool:
    return all(getattr(a, f) == getattr(b, f) for f in ("subject", "modifiers", "age", "child", "abroad"))


def _follow_up(message: str, talk: Conversation, current: Entry, llm: LocalLLM) -> Reply:
    """Question libre après une proposition : fiche, nouveau sujet, ou information absente."""
    language = talk.language
    if _DOCUMENTS.search(squash(message)):
        return Reply(template_answer(current.procedure, language), language, "proposal",
                     [_suggestion(current, True)])
    guess = (guess_subject(message, llm) if llm.status().embedding
             else guess_subject_light(message))
    if guess and guess != talk.need.subject:
        talk.need, talk.pending, talk.guess = Need(words=message[:400]), "subject", guess
        return Reply(say("confirm", language, subject=subject_label(guess, language)), language,
                     "question", choices=_CHOICES["confirm"][language])
    return Reply(NOT_AVAILABLE[language], language, "fact", [_suggestion(current, True)])


def _subject_by_meaning(message: str, index: CatalogIndex, llm: LocalLLM,
                        include_fictional: bool) -> Optional[str]:
    """Règles muettes : mots du catalogue d'abord, puis sens de la phrase avec l'IA locale."""
    if index.search(message, include_fictional=include_fictional):
        return None
    if llm.status().embedding:
        return guess_subject(message, llm)
    return guess_subject_light(message) or understand_with_llm(message, llm)


def can_explain(reply: Reply, llm: LocalLLM) -> bool:
    """Pas d'explication en arabe : aucun des deux modèles évalués n'y est fiable (0 sur 3)."""
    return bool(reply.language != "ar" and reply._procedure and not reply._procedure.reference_only and not reply.intro and not reply.note and llm.status().chat)


def stream(reply: Reply, llm: LocalLLM) -> Iterator[str]:
    """Explication rédigée par le modèle local, contrôlée avant d'être conservée."""
    if reply._procedure is None or not llm.status().chat:
        return
    outcome = Generated()
    yield from generate(reply._question, reply._procedure, reply.language, llm, outcome)
    reply.seconds = outcome.seconds
    if outcome.accepted:
        reply.intro, reply.generated = outcome.text, True
    else:
        reply.note = outcome.problem or "réponse vide"


# ------------------------------------------------------------------- vers le questionnaire

def prefill(procedure: M3Procedure, need: Need) -> dict[str, str]:
    """Réponses du questionnaire déjà données dans la conversation, à faire confirmer."""
    answers: dict[str, str] = {}
    for question in procedure.questions:
        label, options = squash(question.label), {squash(o): o for o in question.options}
        value: Optional[bool] = None
        if "renouvellement ?" in label or label.startswith("est-ce un renouvellement"):
            value = True if "renouvellement" in need.modifiers else None
        elif "residant a l'etranger" in label:
            value = need.abroad
        elif "mineur" in label:
            value = need.age < 18 if need.age is not None else True if need.child else None
        elif need.motive and need.motive in options:
            answers[question.id] = options[need.motive]
        if value is not None and {"oui", "non"} <= options.keys():
            answers[question.id] = options["oui" if value else "non"]
    return answers
