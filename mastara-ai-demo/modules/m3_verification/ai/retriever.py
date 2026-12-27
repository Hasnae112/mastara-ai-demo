"""Recherche hybride dans le catalogue : mots, concepts trilingues et similarité de sens.

- lexicale : BM25 sur les textes normalisés (accents, hamzas, chiffres arabes) ;
- conceptuelle : un petit lexique relie français, arabe et darija (« 3a9d l'izdiad »,
  « عقد الازدياد », « acte de naissance ») ;
- sémantique : vecteurs du modèle local EmbeddingGemma 2, si Ollama est disponible.

Les deux premières fonctionnent toujours, hors connexion et sans modèle.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Optional

from ..models import M3Procedure
from ..presentation import kind
from ..textutils import squash
from .vector_store import embed_public

# Motifs appliqués à un texte passé par squash() : minuscules, sans accents ni hamzas,
# « ة » -> « ه », « ى » -> « ي ».
CONCEPTS: dict[str, str] = {
    "passeport": r"passe?port\w*|pass?por\w*|bass?bor\w*|jawaz|جواز",
    "carte_identite": r"\bcnie?\b|\bcin\b|carte (?:d'identite |)nationale|carte d'identite|lakart|\bla ?carte\b"
                      r"|carta\b|\bbita9a\b|\bbitaqa\b|البطاقه|بطاقتي|بطاقه التعريف|لاكارط|\bكارط",
    "acte_naissance": r"(?:acte|extrait|copie|certificat)s? (?:d'acte |integrale )?(?:de l'acte )?(?:de )?"
                      r"naissance|[3a]a?[9q]d\s*l?'?\s*[ai]?zdi[ay]+d|i?zdiy?ad|nais?sance"
                      r"|عقد الازدياد|الازدياد|رسم الولاده|الولاده",
    "livret_famille": r"livret\w* de famille|carnet de famille|livret|daftar|kounnach|kounach|kon+ach|7ala lmadania"
                      r"|دفتر|الدفتر العايلي|كناش|الحاله المدنيه",
    "certificat_residence": r"(?:certificat|attestation) de residence|chahadat? (?:a?s)?soukna|soukna|sokna"
                            r"|شهاده السكني|السكني",
    "construire": r"constru\w+|batir|\bbni\w*\b|\bne?bni\b|\blbni\b|\bbina2?\b|رخصه البناء|البناء|نبني|بناء",
    "demolir": r"demol\w+|\bhdem\b|\bnhdem\b|\bhadm\b|هدم|الهدم|نهدم",
    "habiter": r"permis d'habiter|habiter|conformite|rokhsat? (?:a?s)?sakan|رخصه السكن|شهاده المطابقه",
    "deces": r"\bdeces\b|defunt\w*|\bmort\b|decede\w*|\bmout\b|\bwafat?\b|\bmat\b|\bt(?:o|wa|a)ff[ao]\b|وفاه|الوفاه|متوفي|مات",
    "immatriculation_consulaire": r"immatriculation consulaire|carte consulaire|inscription (?:au )?consul"
                                  r"|التسجيل القنصلي|البطاقه القنصليه",
    "taxe": r"\btaxes?\b|imposition|\bimpots?\b|\bdariba\b|\bdrib\w*\b|ضريبه|الضريبه|رسم السكن",
}
MODIFIERS: dict[str, str] = {
    "perte": r"perte|perdu\w*|vole\w*|\bvol\b|\bdda3\w*|\bda3\w*|\btlef\w*|\bmcha liya\b|\bsr9\w*"
             r"|ضاع\w*|ضيع\w*|فقدان|سرق\w*|تلف\w*",
    "renouvellement": r"renouvel\w*|\btajdid\b|jedd?e?d\w*|njedd?\w*|تجديد|نجدد|جدد",
    "integrale": r"integrale|kamla|النسخه الكامله|كامله",
    "extrait": r"extrait|moujaz|موجز\w*",
    "duplicata": r"duplicata|nad?ir|نظير",
    "mise_a_jour": r"mise a jour|mettre a jour|corriger|modifier|t7yin|ta7yin|تحيين",
    "copie_conforme": r"copie conforme|conforme a l'original|طبق الاصل",
}
_CONCEPT = {name: re.compile(pattern) for name, pattern in CONCEPTS.items()}
_MODIFIER = {name: re.compile(pattern) for name, pattern in MODIFIERS.items()}
CONCEPT_LABELS = {
    "passeport": "passeport", "carte_identite": "carte nationale d'identité",
    "acte_naissance": "acte de naissance", "livret_famille": "livret de famille",
    "certificat_residence": "certificat de résidence", "construire": "permis de construire",
    "demolir": "permis de démolition", "habiter": "permis d'habiter", "deces": "déclaration de décès",
    "immatriculation_consulaire": "immatriculation consulaire", "taxe": "taxe d'habitation"}

# Phrases types comparées à la demande quand aucun mot du lexique n'est reconnu. « hors »
# regroupe des demandes étrangères au catalogue : sans elles, la démarche la moins éloignée
# serait toujours proposée (« permis de conduire » donnerait « permis d'habiter »).
EXAMPLES: dict[str, list[str]] = {
    "passeport": ["obtenir un passeport", "document pour voyager à l'étranger", "passer la frontière",
                  "refaire mon passeport perdu", "passeport bach nsafer", "جواز سفر",
                  "وثيقة للسفر خارج البلاد"],
    "carte_identite": ["carte nationale d'identité", "renouveler ma CIN expirée", "la carte nationale",
                       "njedded lacarte dyali", "البطاقة الوطنية للتعريف", "تجديد لاكارط"],
    "acte_naissance": ["acte de naissance", "déclarer un nouveau-né", "nous avons eu un bébé", "tzad 3andna weld", "copie intégrale de naissance",
                       "3a9d lizdiad", "رسم الولادة", "تسجيل مولود جديد"],
    "livret_famille": ["livret de famille", "carnet de famille après le mariage", "ktab l3a2ila",
                       "الدفتر العائلي", "كناش الحالة المدنية"],
    "certificat_residence": ["certificat de résidence", "prouver où j'habite", "chahadat sokna",
                             "شهادة السكنى", "إثبات محل السكن"],
    "construire": ["permis de construire", "bâtir une maison ou agrandir un logement", "nebni dar",
                   "رخصة البناء", "بناء منزل أو إضافة طابق"],
    "demolir": ["permis de démolir", "détruire une construction", "nhdem dar", "رخصة الهدم", "nhayed dar 9dima",
                "هدم بناية"],
    "habiter": ["permis d'habiter", "occuper un logement neuf après les travaux",
                "noskon f dar jdida salat lbni", "emménager dans la maison terminée", "رخصة السكن", "شهادة المطابقة بعد انتهاء البناء"],
    "deces": ["acte de décès", "déclarer la mort d'un proche", "ma mère est décédée", "jedd dyali mat", "chi wa7d mat f l3a2ila",
              "رسم الوفاة", "التصريح بوفاة قريب"],
    "immatriculation_consulaire": ["immatriculation consulaire", "m'inscrire au consulat du Maroc",
                                   "carte consulaire", "ntsejjel f l9onsoliya", "التسجيل القنصلي",
                                   "التسجيل في القنصلية"],
    "taxe": ["payer une taxe", "déclaration fiscale locale", "nkhelles tariba", "أداء ضريبة",
             "الرسوم الجبائية"],
    "hors": ["permis de conduire", "acheter ou vendre une voiture", "recette de cuisine",
             "la météo de demain", "le résultat du match de football", "créer une société",
             "s'inscrire à l'école ou à l'université", "chercher un travail",
             "prendre rendez-vous chez le médecin", "question de géographie",
             "assurance d'un véhicule", "réserver un vol ou un hôtel", "ouvrir un compte en banque",
             "louer un appartement", "n7jez tiyara", "kifach nt3elem l anglais", "حجز تذكرة طائرة",
             "تعلم الرياضة", "فتح مشروع تجاري", "raconte-moi une blague", "nchri telephone",
             "nkhdem", "chno lakhbar lyoum", "رخصة السياقة", "شراء سيارة", "وصفة طبخ", "حالة الطقس",
             "التسجيل في الجامعة", "البحث عن عمل", "نتيجة المباراة"],
}
_PHRASES = [(subject, phrase) for subject, phrases in EXAMPLES.items() for phrase in phrases]
# Formules de politesse et d'envie : elles rapprochent à tort des demandes sans rapport
_FILLER = re.compile(r"\b(?:bghit|bghina|je (?:veux|souhaite|voudrais|dois)|j'aimerais|besoin d[eu']"
                     r"|s'il vous plait|3afak|بغيت|اريد|اود|من فضلك|عفاك)\b ?")
MIN_MARGIN = .004  # écart minimal entre les deux meilleurs sujets


def guess_subject(message: str, llm) -> Optional[str]:
    """Sujet le plus proche par le sens, ou None (hors catalogue, hésitation, pas de modèle)."""
    vectors = embed_public(llm, [f"{_SIMILARITY}{phrase}" for _, phrase in _PHRASES], wait=False) if llm else None
    text = _FILLER.sub("", squash(message)).strip()
    query = llm.embed([f"{_SIMILARITY}{text[:400]}"], timeout=_QUERY_SECONDS) if vectors and text else None
    if not query:
        return None
    scores: dict[str, list[float]] = {}
    for (subject, _), vector in zip(_PHRASES, vectors):
        scores.setdefault(subject, []).append(_cosine(query[0], vector))
    ranked = sorted(((sum(sorted(s)[-2:]) / 2, name) for name, s in scores.items()), reverse=True)
    if ranked[0][1] == "hors" or ranked[0][0] - ranked[1][0] < MIN_MARGIN:
        return None
    return ranked[0][1]


_LIGHT_STOP = set(
    "de la le les l d du des un une mon ma mes a au aux et ou en f w dyal dyali pour dans sur je j me m "
    "veux veut faire comment quel quelle est ce que chno kifach من في على الى".split())
LIGHT_MINIMUM = .45  # strict : aucune demande hors catalogue acceptée sur les jeux d'évaluation


def _grams(text: str) -> Counter:
    words = [w for w in re.findall(r"\w+", text) if w not in _LIGHT_STOP]
    return Counter(g for w in words for g in (
        [w] if len(w) < 4 else [f"^{w[:3]}", *(w[i:i + 4] for i in range(len(w) - 3))]))


def guess_subject_light(message: str) -> Optional[str]:
    """Même principe sans modèle : fragments de mots communs avec les phrases types.

    Utilisé en ligne ou sans Ollama. Moins précis que les vecteurs : le seuil est strict et
    l'hypothèse est toujours soumise à confirmation.
    """
    query = _grams(_FILLER.sub("", squash(message)))
    if not query:
        return None
    best: dict[str, float] = {}
    for subject, phrase in _PHRASES:
        grams = _grams(_FILLER.sub("", squash(phrase)))
        shared = sum(min(n, grams[g]) for g, n in query.items())
        score = shared / math.sqrt(sum(query.values()) * max(1, sum(grams.values())))
        best[subject] = max(best.get(subject, 0), score)
    ranked = sorted(((score, name) for name, score in best.items()), reverse=True)
    if ranked[0][1] == "hors" or ranked[0][0] < LIGHT_MINIMUM or ranked[0][0] - ranked[1][0] < .03:
        return None
    return ranked[0][1]


_QUERY_SECONDS = 4.0  # au-delà, les règles répondent seules
_SIMILARITY = "task: sentence similarity | query: "

_STOP = set("a au aux avec ce ces dans de des du elle en est et eux il je la le les leur lui ma mais me "
            "mes moi mon ne nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi "
            "ton tu un une vos votre vous d l s c j n m y quels quelles quel quelle sont faire fait veux "
            "voudrais souhaite besoin comment bonjour salam documents document pieces piece papiers "
            "necessaires bghit dyal l li ana chno wach من في على الى هي هو ما شنو بغيت ديال التي "
            "الوثايق المطلوبه للحصول".split())


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+|[\u0600-\u06ff]+", squash(text))
    output = []
    for word in words:
        word = re.sub(r"^(?:وال|بال|لل|ال)(?=\w{3})", "", word)
        if len(word) > 1 and word not in _STOP:
            output.append(word[:-1] if len(word) > 4 and word.endswith("s") else word)
    return output


def concepts_in(text: str) -> list[str]:
    flat = squash(text)
    found = [(m.start(), name) for name, p in _CONCEPT.items() if (m := p.search(flat))]
    names = [name for _, name in sorted(found)]
    # « permis de construire une maison à habiter » : la démarche citée d'abord l'emporte
    return names


def modifiers_in(text: str) -> set[str]:
    flat = squash(text)
    return {name for name, pattern in _MODIFIER.items() if pattern.search(flat)}


# -------------------------------------------------------------------------------- index

@dataclass
class Entry:
    """Représentation recherchable d'une procédure, avec ses critères d'application."""
    key: str
    procedure: M3Procedure
    text: str
    tokens: Counter
    subjects: list[str]
    modifiers: set[str]
    ages: Optional[tuple[int, int]] = None  # bornes comprises
    abroad: bool = False                    # réservée aux Marocains résidant à l'étranger
    vector: Optional[list[float]] = None

    @property
    def fictional(self) -> bool:
        return kind(self.procedure) == "fictional"


@dataclass
class Hit:
    entry: Entry
    score: float
    lexical: float = 0.0
    semantic: Optional[float] = None
    reasons: list[str] = field(default_factory=list)


def _entry(key: str, procedure: M3Procedure) -> Entry:
    name = squash(procedure.name)
    documents = [d.name for d in procedure.documents] + procedure.unconfirmed
    tokens = Counter()
    for text, weight in ((procedure.name, 4), (procedure.name_ar or "", 3),
                         (procedure.description, 2), (" ".join(documents), 1),
                         (procedure.beneficiaries or "", 1), (procedure.administration, 1),
                         (" ".join(q.label for q in procedure.questions), 1)):
        for token in _tokens(text):
            tokens[token] += weight
    ages = None
    if re.search(r"moins de 12", name):
        ages = (0, 11)
    elif re.search(r"12 a 18", name):
        ages = (12, 17)
    elif re.search(r"majeur", name):
        ages = (18, 130)
    origin = squash(f"{procedure.name} {procedure.beneficiaries or ''} {procedure.deposit or ''}")
    return Entry(
        key=key, procedure=procedure, tokens=tokens, ages=ages,
        text=f"{procedure.name}. {procedure.name_ar or ''} {procedure.description} "
             f"Pièces : {' ; '.join(documents)}",
        subjects=concepts_in(procedure.name) or concepts_in(procedure.description),
        modifiers=modifiers_in(procedure.name),
        abroad=bool(re.search(r"(?:residant|nes) a l'etranger|consulats? et ambassades?", origin)))


class CatalogIndex:
    """Index reconstruit dès que le contenu du catalogue change (voir `fingerprint`)."""

    def __init__(self, items: Iterable[tuple[str, M3Procedure]], llm=None) -> None:
        self.entries = [_entry(key, procedure) for key, procedure in items]
        self._llm = llm
        self._average = sum(sum(e.tokens.values()) for e in self.entries) / max(1, len(self.entries))
        self._frequency = Counter(t for e in self.entries for t in e.tokens)

    @staticmethod
    def fingerprint(items: Iterable[tuple[str, M3Procedure]]) -> str:
        content = "".join(key + p.model_dump_json() for key, p in items)
        return hashlib.sha256(content.encode()).hexdigest()

    def get(self, key: str) -> Optional[Entry]:
        return next((e for e in self.entries if e.key == key), None)

    # -------------------------------------------------------------------- similarité

    def _vectors(self) -> bool:
        """Calcule les vecteurs une seule fois ; les textes du catalogue sont publics."""
        if self._llm is None:
            return False
        if all(e.vector for e in self.entries):
            return self._llm.status().embedding
        vectors = embed_public(
            self._llm, [f"title: none | text: {e.text[:700]}" for e in self.entries], wait=False)
        for entry, vector in zip(self.entries, vectors or []):
            entry.vector = vector
        return bool(vectors)

    def _semantic(self, query: str) -> Optional[list[float]]:
        if not self._vectors():
            return None
        reply = self._llm.embed([f"task: search result | query: {query}"], timeout=_QUERY_SECONDS)
        if not reply:
            return None
        return [_cosine(reply[0], e.vector) for e in self.entries]

    # --------------------------------------------------------------------- recherche

    @staticmethod
    def _covered(query: list[str], entry: Entry) -> float:
        """Part des mots de la demande présents dans la fiche : « permis de conduire » ne doit
        pas mener au « permis de construire »."""
        words = set(query)
        return sum(w in entry.tokens for w in words) / len(words) if words else 0.0

    def _bm25(self, query: list[str], entry: Entry) -> float:
        length, score = sum(entry.tokens.values()), 0.0
        for token in set(query):
            frequency = entry.tokens.get(token, 0)
            if not frequency and len(token) > 4:  # « passeports », « naissances », fautes de fin
                frequency = max((n for t, n in entry.tokens.items()
                                 if t[:5] == token[:5] and abs(len(t) - len(token)) <= 3), default=0) * .6
            if frequency:
                known = self._frequency.get(token, 1)
                rarity = math.log(1 + (len(self.entries) - known + .5) / (known + .5))
                score += rarity * frequency * 2.2 / (
                    frequency + 1.2 * (.25 + .75 * length / self._average))
        return score

    def search(self, query: str, subjects: Iterable[str] = (), modifiers: Iterable[str] = (),
               include_fictional: bool = False, limit: int = 8) -> list[Hit]:
        """Procédures classées ; liste vide quand rien n'est assez proche."""
        subjects = list(dict.fromkeys([*subjects, *concepts_in(query)]))
        wanted = set(modifiers) | modifiers_in(query)
        tokens = _tokens(query)
        similarity = self._semantic(query)
        lexical = [self._bm25(tokens, e) for e in self.entries]
        top_lexical = max(lexical, default=0) or 1
        low, high = (min(similarity), max(similarity)) if similarity else (0, 1)
        hits = []
        for index, entry in enumerate(self.entries):
            if entry.fictional and not include_fictional:
                continue
            reasons, score = [], 0.0
            if subjects and entry.subjects:
                if subjects[0] == entry.subjects[0]:
                    score += 1.0
                    reasons.append("sujet")
                elif set(subjects) & set(entry.subjects):
                    score += .45
            shared = wanted & entry.modifiers
            score += .3 * len(shared) - .12 * len(entry.modifiers - wanted)
            if shared:
                reasons.append("situation")
            word = lexical[index] / top_lexical if lexical[index] >= 1.2 else 0
            score += .5 * word
            if word > .5:
                reasons.append("mots")
            meaning = similarity[index] if similarity else None
            if meaning is not None and high > low:
                score += .5 * (meaning - low) / (high - low)
                if meaning == high:
                    reasons.append("sens")
            hits.append(Hit(entry, score, word, meaning, reasons))
        hits.sort(key=lambda h: -h.score)
        if not subjects:
            # Sans sujet reconnu, les mots doivent correspondre. La similarité seule ne suffit pas :
            # mesurée sur le jeu d'évaluation, elle ne sépare pas les demandes hors catalogue.
            hits = [h for h in hits if self._covered(tokens, h.entry) >= .6]
        best = hits[0].score if hits else 0
        return [h for h in hits if h.score >= max(.35, best * .55)][:limit]


def _cosine(a: list[float], b: Optional[list[float]]) -> float:
    if not b:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b) or 1)
