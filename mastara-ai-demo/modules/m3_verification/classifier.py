"""Classification des pièces par mots-clés et règles, à partir du CONTENU seulement.

Le nom du fichier n'intervient jamais. Le titre (haut de page, grands caractères) pèse
beaucoup plus que le corps : un certificat de résidence cite souvent la CIN sans en être une.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Iterable, Optional

from .equivalences import titles
from .models import Classification, M3Document
from .textutils import find_phrase, head, squash

if TYPE_CHECKING:
    from .extractor import PdfText

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class TypeRule:
    label: str
    strong: list[str]
    medium: list[str] = field(default_factory=list)
    nominative: bool = True        # doit porter l'identité du citoyen
    needs_expiry: bool = False     # titre portant normalement une date d'expiration
    short_names: list[str] = field(default_factory=list)  # pour relier un libellé


BUILTIN: dict[str, TypeRule] = {
    "carte_identite": TypeRule(
        "Carte nationale d'identité",
        ["carte nationale d'identité", "carte d'identité nationale",
         "البطاقة الوطنية للتعريف", "بطاقة التعريف الوطنية"],
        ["date d'expiration", "valable jusqu'au", "date de naissance", "né le", "née le"],
        needs_expiry=True,
        short_names=["cin", "cni", "cnie", "carte nationale", "carte d'identité"]),
    "carte_sejour": TypeRule(
        "Carte de séjour",
        ["carte de séjour", "titre de séjour", "carte d'immatriculation",
         "بطاقة الإقامة", "بطاقة إقامة"],
        ["nationalité", "valable jusqu'au", "date d'expiration", "motif du séjour"],
        needs_expiry=True),
    "justificatif_domicile": TypeRule(
        "Certificat de résidence",
        ["certificat de résidence", "attestation de résidence", "justificatif de domicile",
         "شهادة السكنى", "شهادة السكن"],
        ["demeurant", "réside", "domicilié", "adresse", "الساكن"]),
    "contrat_vente": TypeRule(
        "Contrat de vente",
        ["contrat de vente", "acte de vente", "عقد البيع", "عقد بيع"],
        ["vendeur", "acquéreur", "acheteur", "prix de vente", "البائع", "المشتري"]),
    "contrat_bail": TypeRule(
        "Contrat de bail",
        ["contrat de bail", "contrat de location", "bail commercial", "عقد الكراء"],
        ["bailleur", "locataire", "loyer", "المكري", "المكتري"]),
    "passeport": TypeRule(
        "Passeport", ["passeport", "جواز السفر", "جواز سفر"],
        ["date d'expiration", "nationalité", "date de naissance"], needs_expiry=True),
    "acte_naissance": TypeRule(
        "Acte de naissance",
        ["acte de naissance", "عقد الازدياد", "رسم الولادة"],
        ["officier d'état civil", "né le", "née le"]),
    "formulaire": TypeRule(
        "Formulaire de demande",
        ["formulaire de demande", "demande d'attestation", "déclaration sur l'honneur",
         "طلب شهادة", "تصريح بالشرف"],
        ["je soussigné", "pièces à joindre", "cadre réservé à l'administration"],
        short_names=["formulaire"]),
}

_STOP = {"de", "du", "des", "la", "le", "les", "l", "d", "et", "ou", "un", "une", "copie",
         "original", "pour", "a", "au", "aux", "en", "si", "sur", "par"}


def load_rules(reference_path: Optional[Path] = None) -> dict[str, TypeRule]:
    """Règles intégrées, enrichies des alias du référentiel partagé de l'équipe."""
    rules = {k: replace(r, strong=list(r.strong), short_names=list(r.short_names))
             for k, r in BUILTIN.items()}
    path = reference_path or ROOT / "shared" / "pieces_reference.json"
    try:
        items = json.loads(path.read_text(encoding="utf-8-sig")).get("documents", [])
    except (OSError, ValueError, AttributeError):
        return rules
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        name = str(item.get("name") or item["id"])
        rule = rules.setdefault(str(item["id"]), TypeRule(name, [], nominative=False))
        for alias in [name, *(item.get("aliases") or [])]:
            alias = re.sub(r"^(copie (de la |du |de l'|de )|نسخه من )", "", squash(alias))
            target = rule.strong if len(alias) > 5 else rule.short_names
            if alias and alias not in map(squash, target):
                target.append(alias)
    return rules


@lru_cache(maxsize=1)
def default_rules() -> dict[str, TypeRule]:
    return load_rules()


def mentioned_types(text: str) -> list[str]:
    """Types cités dans un libellé ou une phrase, par ordre d'apparition."""
    flat, hits = squash(text), []
    for type_id, rule in default_rules().items():
        positions = [find_phrase(a, flat) for a in rule.strong + rule.short_names]
        positions = [p for p in positions if p >= 0]
        if positions:
            hits.append((min(positions), type_id))
    return [type_id for _, type_id in sorted(hits)]


@lru_cache(maxsize=4096)  # même libellé, même type : relu à chaque affichage du catalogue
def resolve_type(document_id: str, name: str) -> str:
    """Relie une exigence (id libre, libellé) à un type reconnu, sinon à un type dédié."""
    if document_id in default_rules():
        return document_id
    for text in (name, document_id.replace("_", " ")):
        # Seul l'intitulé compte : « Demande de passeport » n'est pas un passeport.
        title = head(text)
        for type_id in mentioned_types(title):
            rule = default_rules()[type_id]
            if any(find_phrase(p, title) == 0 for p in rule.strong + rule.short_names):
                return type_id
    return f"custom:{document_id}"


# Précisions qui suivent l'intitulé dans les libellés d'Idarati et ne figurent pas en
# titre du document : « Fiche d'identification signée par l'intéressé ».
_DETAILS = re.compile(
    r"\s*(?:[,:;(…]|\b(?:signée?s?|établie?s?|conformes? (?:au|à)|adressée?s?|relati(?:f|ve)s?"
    r"|complétée?s?|valides?|récente?s?|datée?s?|délivrée?s?|couleur|de face|comprenant"
    r"|comportant|en cours de)\b).*", re.I | re.S)


def rule_for(document: M3Document) -> TypeRule:
    """Règle d'une exigence ; construite depuis son libellé si le type est inédit."""
    rule = default_rules().get(document.doc_type)
    if rule:
        return rule
    name = re.sub(r"^\s*(une\s+)?(photo)?copies?\s+(de la|du|de l['’]|des|de)\s*", "",
                  document.name, flags=re.I)
    phrases = [_DETAILS.sub("", name).strip() or name.strip()]
    if " valant " in phrases[0]:  # « Demande valant déclaration d'achèvement »
        phrases.append(phrases[0].split(" valant ", 1)[1])
    known = {squash(p) for p in phrases}
    phrases += [p for p in titles(document.name) if squash(p) not in known]
    return TypeRule(document.name, phrases, nominative=False)


def _opens_a_line(phrase: str, header: str) -> bool:
    """Vrai si l'expression ouvre une ligne, comme un intitulé, et non dans une phrase."""
    lines = header.splitlines()
    return any(find_phrase(phrase, head(" ".join(lines[i:i + 3]))) == 0
               for i in range(len(lines)))


def _score(rule: TypeRule, pdf: "PdfText", custom: bool) -> tuple[int, list[str]]:
    title, body = squash(pdf.title), squash(pdf.text)
    score, evidence = 0, []
    for phrase in rule.strong:
        # Un libellé d'un seul mot (« Mandat », « Portrait ») ne compte que comme titre.
        single = custom and len(squash(phrase).split()) == 1
        if _opens_a_line(phrase, pdf.title):
            value, where = 14, "titre"
        elif _opens_a_line(phrase, pdf.header):
            value, where = (3 if single else 8), "en-tête"
        elif find_phrase(phrase, body) >= 0:
            value, where = (1 if single else 3), "corps du texte"
        else:
            continue
        if value > score:
            score, evidence = value, [f"« {phrase} » ({where})"]
    if custom and score < 12:
        tokens = [t for t in re.findall(r"\w+", squash(rule.strong[0])) if t not in _STOP]
        if len(tokens) >= 2 and all(find_phrase(t, title) >= 0 for t in tokens):
            score, evidence = 12, [f"mots du titre : {', '.join(tokens)}"]
    if score:
        found = [m for m in rule.medium if find_phrase(m, body) >= 0][:3]
        score += len(found)
        evidence += [f"« {m} »" for m in found]
    return score, evidence


def classify(pdf: "PdfText", documents: Iterable[M3Document] = ()) -> Classification:
    if not pdf.readable:
        return Classification(label="Illisible")
    rules = {t: (r, False) for t, r in default_rules().items()}
    for document in documents:
        if document.doc_type not in rules:
            rules[document.doc_type] = (rule_for(document), True)
    scored = {t: _score(rule, pdf, custom) for t, (rule, custom) in rules.items()}
    ranked = sorted(((s, t, e) for t, (s, e) in scored.items() if s), reverse=True)
    scores = {t: s for s, t, _ in ranked}
    if not ranked:
        return Classification()
    best, type_id, evidence = ranked[0]
    second = ranked[1][0] if len(ranked) > 1 else 0
    if best >= 8 and best - second >= 3:
        confidence = "élevée" if best >= 12 else "moyenne"
    elif best >= 5 and second == 0:
        confidence = "moyenne"
    else:  # indices trop faibles ou contradictoires : on ne tranche pas
        return Classification(scores=scores)
    return Classification(doc_type=type_id, label=rules[type_id][0].label,
                          confidence=confidence, evidence=evidence, scores=scores)
