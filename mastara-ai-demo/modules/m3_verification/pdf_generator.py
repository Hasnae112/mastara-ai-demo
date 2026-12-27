"""Rapport PDF A4 et export JSON d'un résultat de vérification.

Le rapport est en français ; les textes arabes qu'il cite (noms de procédures, de pièces,
de personnes) sont mis en forme de droite à gauche.
"""
from __future__ import annotations

import io
import json
import re
from datetime import datetime
from functools import lru_cache, partial
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (CondPageBreak, Flowable, KeepTogether, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from . import i18n
from . import presentation as show
from .adapters import to_team_result
from .ai.expiration_alerts import LEVEL_LABELS
from .models import STATUS_LABELS, VerificationResult
from .settings import FONTS
from .textutils import is_arabic

GREEN, NAVY, GOLD = (colors.HexColor(c) for c in ("#006B54", "#102A43", "#B58A42"))
GREY, LINE, PALE, SOFT = (colors.HexColor(c) for c in ("#475569", "#D9E2E0", "#F8FAF9", "#E4F0EC"))
TONES = {"success": colors.HexColor("#16794B"), "warning": colors.HexColor("#A15C00")}
STATUS_COLORS = {"valid": "#16794B", "missing": "#B4233A", "expired": "#A15C00",
                 "unverifiable": "#4B4F9E", "inconsistent": "#4B4F9E"}
_FONT_CANDIDATES = [
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    (str(FONTS / "DejaVuSans.ttf"), str(FONTS / "DejaVuSans-Bold.ttf")),  # fournie avec l'application
]
MARGIN = 17 * mm
WIDTH = A4[0] - 2 * MARGIN
HEADER = 21 * mm


@lru_cache(maxsize=1)
def _fonts() -> tuple[str, str]:
    """Police Unicode (accents, arabe) si le système en fournit une, sinon Helvetica."""
    for regular, bold in _FONT_CANDIDATES:
        if Path(regular).is_file() and Path(bold).is_file():
            pdfmetrics.registerFont(TTFont("M3", regular))
            pdfmetrics.registerFont(TTFont("M3-Bold", bold))
            pdfmetrics.registerFontFamily("M3", normal="M3", bold="M3-Bold", italic="M3",
                                          boldItalic="M3-Bold")
            return "M3", "M3-Bold"
    return "Helvetica", "Helvetica-Bold"


def _style(size: float = 9.5, bold: bool = False, color=NAVY, **extra) -> ParagraphStyle:
    return ParagraphStyle("m3", fontName=_fonts()[bold], fontSize=size, leading=size * 1.42,
                          textColor=color, splitLongWords=1, **extra)


def _paragraph(text: str, style: ParagraphStyle, width: float = WIDTH) -> Paragraph:
    """Paragraphe échappé ; l'arabe est mis en forme ligne par ligne, de droite à gauche."""
    text = re.sub(r"« ", "«\u00a0", re.sub(r" (?=[»:;?!])", "\u00a0", text))
    if not is_arabic(text) or style.fontName.startswith("Helvetica"):
        return Paragraph(escape(text), style)
    import arabic_reshaper
    from bidi.algorithm import get_display

    def shape(value: str) -> str:
        return arabic_reshaper.reshape(value)

    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and pdfmetrics.stringWidth(shape(trial), style.fontName,
                                              style.fontSize) > width - 8:
            lines.append(current)
            current = word
        else:
            current = trial
    lines.append(current)
    mostly_arabic = sum(is_arabic(c) for c in text) > len(text) / 2
    direction = "R" if mostly_arabic else "L"
    shown = "<br/>".join(escape(get_display(shape(line), base_dir=direction)) for line in lines)
    if mostly_arabic:
        style = ParagraphStyle("m3ar", parent=style, alignment=TA_RIGHT)
    return Paragraph(shown, style)


# ---------------------------------------------------------------------------- dessins

def _logo(canvas: Canvas, x: float, y: float, size: float) -> None:
    """Symbole de logo.svg, redessiné en vectoriel (repère 62 x 64, origine en haut)."""
    canvas.saveState()
    canvas.translate(x, y)
    scale = size / 64
    canvas.scale(scale, -scale)
    canvas.translate(0, -64)
    page = canvas.beginPath()
    page.moveTo(15, 5)
    page.lineTo(37, 5)
    page.lineTo(51, 19)
    page.lineTo(51, 55)
    page.curveTo(51, 57.2, 49.2, 59, 47, 59)
    page.lineTo(15, 59)
    page.curveTo(12.8, 59, 11, 57.2, 11, 55)
    page.lineTo(11, 9)
    page.curveTo(11, 6.8, 12.8, 5, 15, 5)
    page.close()
    canvas.setFillColor(GREEN)
    canvas.drawPath(page, stroke=0, fill=1)
    fold = canvas.beginPath()
    fold.moveTo(37, 5)
    fold.lineTo(51, 19)
    fold.lineTo(37, 19)
    fold.close()
    canvas.setFillColor(GOLD)
    canvas.drawPath(fold, stroke=0, fill=1)
    canvas.setStrokeColor(colors.HexColor("#5FA192"))
    canvas.setLineWidth(1.3)
    canvas.rect(19, 25, 24, 24)
    canvas.saveState()
    canvas.translate(31, 37)
    canvas.rotate(45)
    canvas.rect(-12, -12, 24, 24)
    canvas.restoreState()
    canvas.setStrokeColor(colors.white)
    canvas.setLineWidth(5.4)
    canvas.setLineCap(1)
    canvas.setLineJoin(1)
    check = canvas.beginPath()
    check.moveTo(20.5, 38.5)
    check.lineTo(28, 46)
    check.lineTo(42.5, 30)
    canvas.drawPath(check, stroke=1, fill=0)
    canvas.restoreState()


class _Ring(Flowable):
    def __init__(self, percent: int, computable: bool, color, provisional: bool = False,
                 size: float = 28 * mm):
        super().__init__()
        self.caption = "provisoire" if provisional and computable else "complétude"
        self.percent, self.computable, self.color, self.size = percent, computable, color, size

    def wrap(self, *_):
        return self.size, self.size

    def draw(self):
        canvas, stroke = self.canv, 3.3 * mm
        low, high = stroke / 2, self.size - stroke / 2
        canvas.setLineWidth(stroke)
        canvas.setStrokeColor(colors.HexColor("#DDE6E3"))
        canvas.circle(self.size / 2, self.size / 2, (high - low) / 2)
        if self.computable and self.percent:
            canvas.setStrokeColor(self.color)
            arc = canvas.beginPath()
            arc.arc(low, low, high, high, 90, -359.9 * self.percent / 100)
            canvas.drawPath(arc, stroke=1, fill=0)
        canvas.setFillColor(NAVY)
        canvas.setFont(_fonts()[1], 17)
        canvas.drawCentredString(self.size / 2, self.size / 2 - 2,
                                 f"{self.percent} %" if self.computable else "–")
        canvas.setFont(_fonts()[0], 7)
        canvas.setFillColor(GREY)
        canvas.drawCentredString(self.size / 2, self.size / 2 - 12, self.caption)


class _NumberedCanvas(Canvas):
    """Écrit en-tête et pied de page une fois le nombre total de pages connu."""

    def __init__(self, *args, reference: str = "", demo: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved: list[dict] = []
        self._reference, self._demo = reference, demo

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._frame(total)
            super().showPage()
        super().save()

    def _frame(self, total: int) -> None:
        regular, bold = _fonts()
        top = A4[1]
        _logo(self, MARGIN - 2 * mm, top - 17.5 * mm, 12.5 * mm)
        self.setFont(bold, 13)
        self.setFillColor(NAVY)
        self.drawString(MARGIN + 11 * mm, top - 11.2 * mm, "MASTARA AI")
        self.setFont(regular, 8.2)
        self.setFillColor(GREY)
        self.drawString(MARGIN + 11 * mm, top - 15.3 * mm, "Rapport de vérification de dossier")
        self.drawRightString(A4[0] - MARGIN, top - 11.2 * mm, f"Référence {self._reference}")
        if self._demo:
            self.setFillColor(colors.HexColor("#8A1729"))
            self.setFont(bold, 8.2)
            self.drawRightString(A4[0] - MARGIN, top - 15.3 * mm, "DÉMONSTRATION, DOCUMENTS FICTIFS")
        self.setStrokeColor(GREEN)
        self.setLineWidth(1.4)
        self.line(MARGIN, top - 19 * mm, A4[0] - MARGIN, top - 19 * mm)
        self.setStrokeColor(LINE)
        self.setLineWidth(.6)
        self.line(MARGIN, 16.5 * mm, A4[0] - MARGIN, 16.5 * mm)
        self.setFont(regular, 7.4)
        self.setFillColor(GREY)
        self.drawString(MARGIN, 12.6 * mm, "Document personnel : ne le transmettez qu'aux personnes "
                                           "concernées par votre démarche.")
        self.drawString(MARGIN, 9 * mm, "Prototype académique, sans affiliation gouvernementale "
                                        "officielle. Ce rapport n'est pas un document administratif.")
        self.setFont(bold, 8)
        self.setFillColor(NAVY)
        self.drawRightString(A4[0] - MARGIN, 12.6 * mm, f"Page {self._pageNumber} / {total}")


# -------------------------------------------------------------------------- sections

def _heading(title: str) -> list:
    """Titre jamais isolé en bas de page, sans repousser un long tableau entier."""
    return [CondPageBreak(32 * mm),
            Paragraph(escape(title), _style(12.2, True, spaceBefore=9, spaceAfter=4))]


def _list(items: list[str], start: int = 0) -> Table:
    """Liste à puces, ou numérotée à partir de `start`."""
    gutter = 7 * mm
    rows = [[Paragraph(f"{start + i}." if start else "•", _style(9.5, True, GREEN)),
             _paragraph(text, _style(9.5), WIDTH - gutter)] for i, text in enumerate(items)]
    return Table(rows, colWidths=[gutter, WIDTH - gutter], style=[
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6)])


def _details(result: VerificationResult, generated_at: Optional[datetime]) -> Table:
    facts = [("Administration", result.administration or "Non précisée par la source"),
             ("Date de vérification", result.reference_date.strftime("%d/%m/%Y")
              + (f", rapport généré le {generated_at:%d/%m/%Y à %H:%M}" if generated_at else ""))]
    facts.append(("État de la fiche", "Procédure validée" if result.procedure_status == "validated"
                  else "Procédure en cours de validation"))
    facts.append(("Source de la procédure", result.procedure_source or "Non précisée"))
    if result.procedure_source_url:
        facts.append(("Page consultée", result.procedure_source_url))
    label = 40 * mm
    return Table([[Paragraph(k, _style(9, color=GREY)), _paragraph(v, _style(9), WIDTH - label)]
                  for k, v in facts], colWidths=[label, WIDTH - label], style=[
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.4)])


def _summary(result: VerificationResult) -> Table:
    """Résumé exécutif : anneau, verdict en clair, décompte."""
    verdict = show.verdict(result)
    unsure = result.count("unverifiable") + result.count("inconsistent")
    inner = WIDTH - 39 * mm
    counts = [("Conformes", result.count("valid"), "#16794B"),
              ("Manquants", result.count("missing"), "#B4233A"),
              ("Expirés", result.count("expired"), "#A15C00"),
              ("À vérifier ou incohérents", unsure, "#4B4F9E")]
    widths = [.19, .19, .17, .45]
    stats = Table([[[Paragraph(str(n), _style(14, True, colors.HexColor(c))),
                     Paragraph(name, _style(8, color=GREY))] for name, n, c in counts]],
                  colWidths=[(inner - 10 * mm) * w for w in widths],
                  style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    checked = (f"{result.confirmed_count} autre(s) vérifiée(s) par vous, hors contrôle automatique."
               if result.confirmed_count else None)
    note = " ".join(filter(None, [result.summary, checked, result.completeness_note]))
    text = [Paragraph(escape(verdict.title), _style(13.5, True, TONES[verdict.tone])),
            Paragraph(escape(verdict.summary), _style(9.5, spaceBefore=2)),
            Paragraph(escape(note), _style(9, color=GREY, spaceBefore=1, spaceAfter=5)), stats]
    return Table([[_Ring(result.completeness, result.computable, TONES[verdict.tone],
                          show.is_provisional(result)), text]],
                 colWidths=[39 * mm, inner], style=[
        ("BACKGROUND", (0, 0), (-1, -1), PALE), ("BOX", (0, 0), (-1, -1), .7, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, 0), 4 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm)])


def _documents(result: VerificationResult) -> Table:
    widths = [WIDTH * w for w in (.27, .15, .31, .27)]
    rows = [[Paragraph(h, _style(8.6, True, colors.white))
             for h in ("Pièce", "Statut", "Motif", "Action recommandée")]]
    for document in result.documents:
        optional = document.status == "missing" and not document.mandatory
        label = "Non fournie" if optional else "Vérifié par vous" if document.confirmed else STATUS_LABELS[document.status]
        color = "#475569" if optional else STATUS_COLORS[document.status]
        reason = [_paragraph(document.reason, _style(8.6), widths[2])]
        if document.filename:
            reason.append(_paragraph(f"Fichier : {document.filename}", _style(7.8, color=GREY),
                                     widths[2]))
        action = document.recommendation or (
            "Rien à faire" if document.status == "valid" or optional else "")
        rows.append([
            [_paragraph(document.name, _style(8.8, True), widths[0]),
             Paragraph("Obligatoire" if document.mandatory else "Facultative",
                       _style(7.8, color=GREY))],
            Paragraph(label, _style(8.8, True, colors.HexColor(color))), reason,
            _paragraph(action, _style(8.6), widths[3])])
    for item in result.to_clarify:
        rows.append([_paragraph(item.name, _style(8.8, True), widths[0]),
                     Paragraph("À clarifier", _style(8.8, True, TONES["warning"])),
                     _paragraph(f"Question sans réponse : {item.question}", _style(8.6), widths[2]),
                     Paragraph("Complétez le questionnaire.", _style(8.6))])
    return Table(rows, colWidths=widths, repeatRows=1, style=[
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), .5, LINE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])


def _recommendations(result: VerificationResult) -> list:
    story, number = _heading("Recommandations"), 1
    actions = show.actions(result)
    for priority, label in show.PRIORITY_LABELS.items():
        texts = [a.text for a in actions if a.priority == priority]
        if texts:
            story += [Paragraph(label, _style(9.6, True, GREY, spaceBefore=3, keepWithNext=1)),
                      _list(texts, number)]
            number += len(texts)
    if number == 1:
        story.append(Paragraph("Aucune action nécessaire.", _style()))
    return story


_ALERT_COLORS = {"expired": "#B4233A", "imminent": "#A15C00", "soon": "#A15C00", "valid": "#16794B",
                 "unknown": "#4B4F9E", "not_applicable": "#475569"}


def _alerts(result: VerificationResult) -> list:
    """Dates d'expiration surveillées, de la plus urgente à la plus lointaine."""
    if not result.alerts:
        return []
    order = list(_ALERT_COLORS)
    rows = []
    for alert in sorted(result.alerts, key=lambda a: order.index(a.level)):
        days = "" if alert.days_left is None else f"{alert.days_left} j"
        rows.append([Paragraph(LEVEL_LABELS[alert.level], _style(
            8.8, True, colors.HexColor(_ALERT_COLORS[alert.level]))),
            _paragraph(alert.message, _style(8.8), WIDTH * .65), Paragraph(days, _style(8.8, True))])
    return [*_heading("Alertes d'expiration"), Table(
        rows, colWidths=[WIDTH * w for w in (.23, .67, .10)], style=[
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), .5, LINE),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)])]


def _explanations(result: VerificationResult) -> list:
    """Diagnostic détaillé des pièces déposées qui posent question."""
    story = []
    for document in result.documents:
        why = document.explanation
        if why is None or document.filename is None or document.status == "valid":
            continue
        facts = [("Document détecté", why.detected), ("Informations utilisées", why.information),
                 ("Règle appliquée", why.rule), ("Motif", why.reason)]
        label = 38 * mm
        story.append(KeepTogether([
            _paragraph(f"{document.name} : {why.status}", _style(9.6, True, spaceBefore=5)),
            Table([[Paragraph(k, _style(8.6, color=GREY)), _paragraph(v, _style(8.6), WIDTH - label)]
                   for k, v in facts if v], colWidths=[label, WIDTH - label], style=[
                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2)])]))
    return [*_heading("Pourquoi ces résultats"), *story] if story else []


def _comparisons(result: VerificationResult) -> list:
    """Seules les comparaisons qui demandent une vérification figurent dans le rapport."""
    items = [f"{c.field} : « {c.left_value} » ({c.left}) et « {c.right_value} » ({c.right}). {c.message}"
             for c in result.cross_checks if c.outcome in ("different", "variation")]
    return [*_heading("Écarts entre vos documents"), _list(items)] if items else []


def _unconfirmed(result: VerificationResult) -> list:
    """Pièces ambiguës : une explication, puis les pièces sous leur intertitre d'origine."""
    story = [*_heading("Pièces à confirmer auprès de l'administration "
                       f"({show.unconfirmed_count(result.unconfirmed_groups)})"),
             Paragraph(escape(show.UNCONFIRMED_NOTE), _style(9, color=GREY, spaceAfter=2))]
    for group in result.unconfirmed_groups:
        if group.context:
            story.append(_paragraph(group.context, _style(9.6, True, spaceBefore=4, keepWithNext=1)))
        story.append(_list([item.name + (" *" if item.abridged else "") for item in group.items]))
    if any(item.abridged for group in result.unconfirmed_groups for item in group.items):
        story.append(Paragraph(escape(show.ABRIDGED_NOTE), _style(8.4, color=GREY, spaceBefore=2)))
    return story


def generate_pdf_report(result: VerificationResult, generated_at: Optional[datetime] = None,
                        demo: bool = False) -> bytes:
    language = i18n.language()
    i18n.set_language("fr")  # libellés partagés avec l'écran, qui peut être en arabe
    try:
        return _build(result, generated_at, demo or result.contains_fictional_documents)
    finally:
        i18n.set_language(language)


def _build(result: VerificationResult, generated_at: Optional[datetime], demo: bool) -> bytes:
    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=HEADER,
        bottomMargin=19 * mm, title="Rapport de vérification - MASTARA AI", author="MASTARA AI",
        lang="fr")
    name = re.sub(r"^\[Fictif\]\s*", "", result.procedure_name)
    story: list = [Spacer(1, 3 * mm), _paragraph(name, _style(16, True, spaceAfter=5)),
                   _details(result, generated_at), *_heading("Résumé"), _summary(result),
                   *_heading("Pièces contrôlées")]
    if result.documents or result.to_clarify:
        story.append(_documents(result))
    else:
        story.append(Paragraph("Aucune pièce applicable n'a pu être déterminée.", _style()))
    story += _alerts(result)
    story += _recommendations(result)
    story += _explanations(result)
    story += _comparisons(result)
    if result.unconfirmed:
        story += _unconfirmed(result)
    if result.not_applicable:
        story += [Spacer(1, 2 * mm), _paragraph(
            "Non demandé dans votre situation : " + " ; ".join(result.not_applicable) + ".",
            _style(9, color=GREY))]
    notes = [f"{f.filename} : {f.note}" for f in result.files if f.note]
    # La mention « documents fictifs » figure déjà dans l'en-tête de chaque page.
    notes += [w for w in result.warnings if "documents fictifs" not in w]
    if notes:
        story += [*_heading("Points d'attention"), _list(notes)]
    limits = Table([[[
        Paragraph("Confidentialité et limites", _style(9.6, True)),
        Paragraph(escape(result.disclaimer), _style(9, True, GREEN, spaceBefore=2)),
        Paragraph("L'authenticité des documents, les signatures et les cachets ne sont pas "
                  "contrôlés. Les documents ont été analysés localement et n'ont pas été conservés.",
                  _style(8.6, color=GREY, spaceBefore=2))]]], colWidths=[WIDTH], style=[
        ("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LINEBEFORE", (0, 0), (0, -1), 3, GREEN),
        ("LEFTPADDING", (0, 0), (-1, -1), 5 * mm), ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])
    story += [Spacer(1, 5 * mm), KeepTogether(limits)]
    pdf.build(story, canvasmaker=partial(_NumberedCanvas, reference=show.reference(result),
                                         demo=demo))
    return buffer.getvalue()


def export_json(result: VerificationResult) -> str:
    payload = to_team_result(result)
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json")
    if "dossier_id" in payload:
        # Conserver le détail M3 (alertes, incohérences, pièces à confirmer).
        payload.update(result.model_dump(mode="json"))
    return json.dumps(payload, ensure_ascii=False, indent=2)
