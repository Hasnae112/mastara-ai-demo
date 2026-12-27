"""Normalisation de texte français / arabe, partagée par tout le module M3."""
from __future__ import annotations

import re
import unicodedata

_DIGITS = {ord(c): str(i % 10) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")}
_SUBST = {
    "’": "'", "‘": "'", "`": "'", "´": "'", "ʼ": "'",
    "‐": "-", "‑": "-", "–": "-", "—": "-", "：": ":", "،": ",", "؛": ";",
    "ٱ": "ا", "ى": "ي", "ة": "ه", "ـ": "",
    "\u200e": "", "\u200f": "", "\u202a": "", "\u202b": "", "\u202c": "", "\ufeff": "",
}


def fold_map(text: str) -> tuple[str, list[int]]:
    """Minuscules sans accents, avec la position d'origine de chaque caractère.

    Les hamzas sont retirées (« العائلي » devient « العايلي »). Les PDF restituent
    souvent la ligature « لا » à l'envers (« اال » pour « الا ») : elle est remise
    dans l'ordre pour que les mots-clés soient reconnus.
    """
    out: list[str] = []
    pos: list[int] = []
    for i, original in enumerate(text):
        for ch in unicodedata.normalize("NFKC", original):
            ch = _SUBST.get(ch, ch).translate(_DIGITS)
            for base in unicodedata.normalize("NFD", ch):
                if unicodedata.combining(base):
                    continue
                for low in base.lower():
                    if unicodedata.combining(low):
                        continue
                    out.append(" " if low in "\t\xa0\u202f\u2009" else low)
                    pos.append(i)
    return "".join(out).replace("اال", "الا"), pos


def fold(text: str | None) -> str:
    return fold_map(text or "")[0]


def squash(text: str | None) -> str:
    """Texte normalisé sur une seule ligne, espaces réduits."""
    return " ".join(fold(text).split())


def is_arabic(text: str | None) -> bool:
    return any("\u0600" <= c <= "\u06ff" or "\ufb50" <= c <= "\ufefc" for c in text or "")


def find_phrase(phrase: str, squashed_text: str) -> int:
    """Position d'une expression entière dans un texte déjà normalisé (-1 si absente)."""
    needle = squash(phrase)
    if not needle:
        return -1
    if is_arabic(needle):  # l'article et les prépositions se collent au mot
        return squashed_text.find(needle)
    m = re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", squashed_text)
    return m.start() if m else -1


_QUALIFIERS = re.compile(
    r"^(?:(?:une?|deux|trois|\d+|copies?|photocopies?|originale?|originaux|nouveau|nouvelle"
    r"|ancien(?:ne)?|extraits?|duplicata|exemplaires?|legalisee?s?|certifiee?s?|conformes?"
    r"|integrale|de|du|des|d|la|le|les|l|et|ou|royaume|maroc|نسخه|من)(?=[\s']|$)[\s']*)+")


def head(text: str) -> str:
    """Intitulé sans ce qui le précède : « Copie de la CIN » -> « cin »."""
    flat = squash(text)
    return _QUALIFIERS.sub("", flat) or flat


def slug(text: str) -> str:
    return re.sub(r"[^\w]+", "_", squash(text)).strip("_")[:60] or "champ"


_DISPLAY = {
    "cin": "CIN", "cni": "CNI", "cnie": "CNIE", "maroc": "Maroc",
    "etranger": "étranger", "etrangere": "étrangère", "etrangers": "étrangers",
    "residant": "résidant", "residente": "résidente", "salarie": "salarié",
    "marie": "marié", "mariee": "mariée", "celibataire": "célibataire",
    "divorce": "divorcé", "proprietaire": "propriétaire",
}


_PHRASES = {
    "marocain_maroc_ou_etranger": "Marocain, au Maroc ou à l'étranger",
    "etranger_residant_maroc": "Étranger résidant au Maroc",
    "autre_ou_multiple": "Autre motif ou plusieurs motifs",
    "declaration": "Déclaration",
}


def humanize(option: str) -> str:
    """« sans_cni » -> « Sans CNI ». N'altère que l'affichage, jamais la valeur."""
    if str(option) in _PHRASES:
        return _PHRASES[str(option)]
    label = " ".join(_DISPLAY.get(w, w) for w in str(option).replace("_", " ").split())
    return label[:1].upper() + label[1:]
