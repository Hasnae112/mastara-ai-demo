"""Lecture locale des PDF et extraction des champs utiles (identité, dates).

Tout se passe en mémoire : rien n'est écrit sur disque ni envoyé sur le réseau.
Toute valeur ambiguë est abandonnée plutôt que devinée.
"""
from __future__ import annotations

import hashlib
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import pymupdf

from .models import ExtractedFields
from .textutils import fold, fold_map, is_arabic, squash

MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 60
MIN_CHARS = 25

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


PDF_LOCK = threading.RLock()  # partagé par toutes les sessions, voir engine.read_document


@dataclass
class PdfText:
    text: str = ""
    header: str = ""      # tiers supérieur de la première page
    title: str = ""       # plus grands caractères de cet en-tête
    pages: int = 0
    error: Optional[str] = None
    sha256: str = ""
    method: str = "texte"               # texte | ocr
    confidence: Optional[int] = None    # confiance moyenne de l'OCR, sur 100
    uncertain: Optional[str] = None     # motif interdisant de conclure à la conformité
    warnings: list[str] = field(default_factory=list)
    page_texts: list[str] = field(default_factory=list)  # pour citer la page d'une information
    opinions: dict = field(default_factory=dict)  # avis sémantiques déjà calculés

    @property
    def readable(self) -> bool:
        return self.error is None

    @property
    def textless(self) -> bool:
        """Photo, plan ou scan sans texte : le fichier s'ouvre, mais il n'y a rien à lire."""
        return (self.error or "").startswith("Aucun texte")

    @property
    def fictional(self) -> bool:
        flat = squash(self.text)
        return "document fictif" in flat or "specimen" in flat


def read_pdf(content: bytes) -> PdfText:
    result = PdfText(sha256=hashlib.sha256(content).hexdigest())
    if not content:
        result.error = "Le fichier est vide."
    elif len(content) > MAX_BYTES:
        result.error = f"Le fichier dépasse {MAX_BYTES // 1024 // 1024} Mo."
    elif b"%PDF" not in content[:1024]:
        result.error = "Le fichier n'est pas un PDF valide."
    if result.error:
        return result
    try:
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            if pdf.needs_pass:
                result.error = "Le PDF est protégé par un mot de passe."
                return result
            result.pages = pdf.page_count
            if not result.pages:
                result.error = "Le PDF ne contient aucune page."
                return result
            if result.pages > MAX_PAGES:
                result.warnings.append(f"Seules les {MAX_PAGES} premières pages ont été lues.")
            pages = [_page_lines(pdf[i]) for i in range(min(result.pages, MAX_PAGES))]
            result.page_texts = [_rows(lines) for lines in pages]
            result.text = "\n".join(result.page_texts)
            _read_header(pages[0], pdf[0].rect, result)
    except Exception as exc:  # PDF corrompu : on informe, on ne plante pas
        result.error = f"Le PDF est endommagé ou illisible ({type(exc).__name__})."
        return result
    if len(re.sub(r"[\W_]", "", result.text)) < MIN_CHARS:
        result.error = ("Aucun texte exploitable : le document est probablement un scan ou une "
                        "photo.")
    return result


@dataclass
class _Line:
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    text: str


def _page_lines(page) -> list[_Line]:
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            if text:
                lines.append(_Line(*line["bbox"], max(s["size"] for s in line["spans"]), text))
    return sorted(lines, key=lambda item: (item.y0, item.x0))


def _rows(lines: list[_Line]) -> str:
    """Réunit « libellé » et « valeur » d'une même rangée, même en colonnes.

    L'option `sort` de PyMuPDF n'est pas utilisée : elle inverse les lettres arabes.
    """
    rows: list[list[_Line]] = []
    for line in lines:
        middle = (line.y0 + line.y1) / 2
        if rows and rows[-1][0].y0 <= middle <= rows[-1][0].y1:
            rows[-1].append(line)
        else:
            rows.append([line])
    output = []
    for row in rows:
        row.sort(key=lambda item: item.x0, reverse=all(is_arabic(i.text) for i in row))
        text = row[0].text
        for left, right in zip(row, row[1:]):
            gap = max(right.x0 - left.x1, left.x0 - right.x1)
            text += (" " if gap < left.size else "    ") + right.text
        output.append(text)
    return "\n".join(output)


def _read_header(lines: list[_Line], rect, result: PdfText) -> None:
    limit = rect.y0 + rect.height / 3
    top = [item for item in lines if item.y0 <= limit
           and not any(m in squash(item.text) for m in ("document fictif", "specimen"))]
    if top:
        biggest = max(item.size for item in top)
        result.header = "\n".join(item.text for item in top)
        result.title = "\n".join(item.text for item in top if item.size >= biggest * 0.9)


# --------------------------------------------------------------------------- dates
# Les motifs ci-dessous s'appliquent à du texte passé par fold() : minuscules, sans
# accents ni hamzas, « ة » devenu « ه » et « ى » devenu « ي ».

_MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
    "يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "مايو": 5, "ماي": 5, "يونيو": 6,
    "يوليوز": 7, "يوليو": 7, "غشت": 8, "شتنبر": 9, "سبتمبر": 9, "اكتوبر": 10,
    "نونبر": 11, "نوفمبر": 11, "دجنبر": 12, "ديسمبر": 12,
}
_DATE = re.compile(
    r"(?<!\d)(?:(?P<d1>\d{1,2})\s?[/.\-]\s?(?P<m1>\d{1,2})\s?[/.\-]\s?(?P<y1>\d{4})"
    r"|(?P<y2>\d{4})\s?[/.\-]\s?(?P<m2>\d{1,2})\s?[/.\-]\s?(?P<d2>\d{1,2})"
    r"|(?P<d3>\d{1,2})(?:er)?\s+(?P<m3>" + "|".join(_MONTHS) + r")\s+(?P<y3>\d{4}))(?!\d)")
_DATE_LABELS = {
    "expiry": r"(?:valable|valide|validite) jusqu'?\s?au|date d'expiration|expire(?:ra)? le"
              r"|expiration|fin de validite|date limite de validite"
              r"|صالحه? الي(?: غايه)?|تاريخ انتهاء(?: الصلاحيه)?|نهايه الصلاحيه",
    "birth": r"\bnee?(?:\(e\))? le|date de naissance|تاريخ الازدياد|المزداده? (?:ب|في)",
    "issue": r"delivree?(?:\(e\))? le|date de delivrance|date d'emission|emise? le"
             r"|etablie? le|fait a [^\n\d]{2,40}?,? ?le|\bfait le|date de l'acte"
             r"|date du contrat|signee? le|date de signature|حرر (?:ب|في)"
             r"|تاريخ التسليم|سلمت? (?:ب|في)",
}
_LABEL = re.compile("|".join(f"(?P<{k}>{v})" for k, v in _DATE_LABELS.items()))
_DATE_NAMES = {"expiry": "d'expiration", "issue": "de délivrance", "birth": "de naissance"}


def _to_date(match: re.Match) -> Optional[date]:
    g = match.groupdict()
    for i in "123":
        if g[f"y{i}"]:
            month = _MONTHS.get(g[f"m{i}"]) or int(g[f"m{i}"])
            try:
                return date(int(g[f"y{i}"]), month, int(g[f"d{i}"]))
            except ValueError:
                return None
    return None


def find_dates(text: str) -> list[date]:
    """Toutes les dates lisibles d'un texte, sans interpréter leur nature."""
    return [d for d in map(_to_date, _DATE.finditer(fold(text))) if d]


def extract_dates(text: str) -> tuple[dict[str, date], list[str]]:
    """Associe chaque date au libellé qui la précède ; abandonne les cas ambigus."""
    flat = fold(text)
    found: dict[str, set[date]] = {}
    previous = 0
    for match in _DATE.finditer(flat):
        context = flat[max(previous, match.start() - 90):match.start()]
        previous = match.end()
        kinds = {m.lastgroup for m in _LABEL.finditer(context)}
        value = _to_date(match)
        if value and len(kinds) == 1:  # 0 : sans libellé ; 2 ou plus : mise en page ambiguë
            found.setdefault(kinds.pop(), set()).add(value)
    notes = [f"Plusieurs dates {_DATE_NAMES[k]} différentes ont été lues."
             for k, v in found.items() if len(v) > 1]
    return {k: next(iter(v)) for k, v in found.items() if len(v) == 1}, notes


# ------------------------------------------------------------------------- identité

_FULL = (r"noms? et prenoms?|prenoms? et nom|nom complet|titulaire|vendeur|vendeuse"
         r"|beneficiaire|demandeur|locataire|الاسم العايلي والشخصي|الاسم الكامل|البايع")
_LAST = r"nom de famille|nom|الاسم العايلي"
_FIRST = r"prenoms?|الاسم الشخصي"
_ANY_LABEL = re.compile(
    rf"^(?:{_FULL}|{_LAST}|{_FIRST}|adresse|date|lieu|nationalite|cin|cni|n°"
    r"|العنوان|تاريخ|رقم)")
_CUT = re.compile(
    r"\s{3,}|[,;:(|/]|\s(?:titulaire|nee? le|ne\(e\)|demeurant|portant|cin|cni|n°)(?!\w)")
_BILINGUAL = r"(?:\s*/\s*[\u0600-\u06ff ]+)?"
_CIVILITY = re.compile(r"^\s*(?:M\.|Mr\.?|Mme|Mlle|Monsieur|Madame)\s+", re.I)


def _clean_name(raw: str, raw_flat: str) -> Optional[str]:
    cut = _CUT.search(raw_flat)
    if cut:
        _, positions = fold_map(raw)
        raw = raw[:positions[cut.start()]]
    value = _CIVILITY.sub("", raw.strip()).strip(" .:-_…")
    if len(re.sub(r"[\W\d_]", "", value)) < 2 or re.search(r"[\d…_]|\.\.", value):
        return None
    value = " ".join(unicodedata.normalize("NFKC", value).split())
    return value if len(value) <= 70 else None


def _labelled(text: str, labels: str) -> Optional[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    folded = [fold_map(line) for line in lines]
    inline = re.compile(rf"(?<!\w)(?:{labels}){_BILINGUAL}\s*:\s*(?P<v>\S.*)$")
    alone = re.compile(rf"^\W*(?:{labels}){_BILINGUAL}\s*:?\s*$")
    for i, (flat, positions) in enumerate(folded):
        match = inline.search(flat)
        if match:
            start = match.start("v")
            return _clean_name(lines[i][positions[start]:], flat[start:])
        if alone.match(flat) and i + 1 < len(lines) and not _ANY_LABEL.match(folded[i + 1][0]):
            return _clean_name(lines[i + 1], folded[i + 1][0])
    return None


_ID_VALUE = r"[^\n\d]{0,40}?(?<![a-z])(?P<id>[a-z]{1,2}\s?\d{4,8}[a-z]?)(?!\w)"
_ID = re.compile(
    r"(?:(?<!\w)c\.?\s?i\.?\s?n(?!\w)\.?|(?<!\w)c\.?\s?n\.?\s?i(?:\.?e)?(?!\w)\.?"
    r"|carte nationale(?: d'identite)?|carte de sejour|رقم البطاقه)" + _ID_VALUE)
# « N° AB123 » seul : fiable sur un titre d'identité, mais ailleurs c'est souvent la
# référence du document.
_ID_BARE = re.compile(r"(?:(?<!\w)n°|(?<!\w)numero|رقم)" + _ID_VALUE)


_ADDRESS = re.compile(
    # « réside à l'adresse indiquée » : sans deux-points, « adresse » n'est pas un libellé
    r"(?<!\w)(?:adresse(?: actuelle| du domicile)?(?=[^:]{0,14}:)|domicilie\(?e?\)? (?:a|au)|demeurant (?:a|au)|العنوان"
    rf"|الساكن(?: ب)?){_BILINGUAL}\s*:?\s*(?P<v>\S.*)$")
_AUTHORITY = re.compile(
    r"(?:(?<!\w)(?:delivree? par|administration emettrice|autorite(?: emettrice| de delivrance)?(?=\s*:)"
    r"|etablie? par)|سلمت? من طرف)\s*:?\s*(?P<v>\S.*)$")


def _line_value(text: str, pattern: re.Pattern, minimum: int = 6) -> Optional[str]:
    """Fin de la ligne qui suit un libellé (adresse, administration)."""
    for line in text.splitlines():
        flat, positions = fold_map(line.strip())
        match = pattern.search(flat)
        if match:
            raw = line.strip()[positions[match.start("v")]:]
            value = " ".join(unicodedata.normalize("NFKC", re.split(r"\s{3,}", raw)[0]).split())
            if len(value) >= minimum and not re.search(r"\.{3}|…", value):
                return value.strip(" .,;:")[:140]
    return None


def normalize_id(value: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(value))


def extract_fields(text: str, doc_type: Optional[str] = None
                   ) -> tuple[ExtractedFields, list[str]]:
    dates, notes = extract_dates(text)
    scope = text
    if doc_type == "contrat_vente":  # seule l'identité du vendeur concerne le citoyen
        flat, positions = fold_map(text)
        start = re.search(r"vendeur|vendeuse|البايع", flat)
        scope = ""
        if start:
            end = re.compile(r"acquereur|acheteur|المشتري").search(flat, start.end())
            scope = text[positions[start.start()]:positions[end.start()] if end else len(text)]
    name = _labelled(scope, _FULL)
    if not name:
        last, first = _labelled(scope, _LAST), _labelled(scope, _FIRST)
        name = f"{last} {first}" if last and first else None
    number = _ID.search(fold(scope))
    if not number and doc_type in ("carte_identite", "carte_sejour"):
        number = _ID_BARE.search(fold(scope))
    return ExtractedFields(
        person_name=name,
        id_number=normalize_id(number.group("id")).upper() if number else None,
        birth_date=dates.get("birth"), issue_date=dates.get("issue"),
        expiry_date=dates.get("expiry"), address=_line_value(scope, _ADDRESS),
        authority=_line_value(text, _AUTHORITY, 4)), notes
