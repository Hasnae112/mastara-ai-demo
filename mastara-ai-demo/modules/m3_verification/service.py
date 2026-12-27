"""Point d'entrée du moteur M3 : `verify_dossier(...)`, sans dépendance à Streamlit."""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Optional

from .adapters import adapt_procedure
from .ai.cross_validation import cross_check
from .ai.document_classifier import add_semantic_opinion
from .ai.expiration_alerts import build_alert
from .ai.explainability import explain
from .ai.intelligent_extractor import apply_values, describe
from .ai.llm_provider import local_llm
from .catalog import source_label
from .classifier import rule_for
from .conditions import active_notices, relevant_unconfirmed, split_documents
from .equivalences import equivalents
from .engine import classify_document, read_document
from .extractor import PdfText, extract_fields
from .models import (IDARATI_METADATA_WARNING, CitizenProfile, CrossCheck, DocumentResult, FileResult,
                     M3Document, M3Procedure, PendingDocument, UploadedDocument, VerificationResult)
from .recommendations import build_recommendations
from .scoring import compute_score
from .textutils import squash
from .validator import (AnalyzedDocument, accepted_types, concerns_third_party, evaluate_requirement,
                        is_old_title, reference_identity, rule_applied)

OTHER = "autre"


def analyze_documents(procedure: M3Procedure, uploads: Iterable[UploadedDocument],
                      applicable: Optional[list[M3Document]] = None,
                      cache: Optional[dict[bytes, PdfText]] = None) -> list[AnalyzedDocument]:
    """Lit, classe et rattache chaque fichier à une pièce de la procédure.

    `cache` évite de relire les mêmes PDF. Il appartient à l'appelant (la session
    Streamlit) : aucun document citoyen n'est conservé au niveau du serveur.
    """
    cache = {} if cache is None else cache
    documents = procedure.documents
    preferred = applicable if applicable is not None else documents
    # Les pièces applicables passent d'abord si deux exigences ont le même type.
    ordered = [*preferred, *(d for d in documents if d not in preferred)]
    analyzed: list[AnalyzedDocument] = []
    seen: dict[str, str] = {}
    taken: set[str] = set()
    for upload in uploads:
        if upload.content not in cache:
            cache[upload.content] = read_document(upload.content, upload.filename)
        pdf = cache[upload.content]
        classification = classify_document(pdf, documents)
        if pdf.readable and classification.doc_type is None:
            kinds = tuple(d.doc_type for d in documents)
            if kinds not in pdf.opinions:
                pdf.opinions[kinds] = add_semantic_opinion(classification, pdf.text, documents,
                                                           local_llm())
            classification = pdf.opinions[kinds]
        manual = next((d for d in documents if d.document_id == upload.assigned_to), None)
        doc_type = manual.doc_type if manual else classification.doc_type
        if doc_type is None and upload.assigned_to is None:  # règles muettes : avis sémantique
            doc_type = classification.semantic_type
        fields, notes = extract_fields(pdf.text if pdf.readable else "", doc_type)
        missing = {k: v for k, v in upload.proposals.items() if getattr(fields, k, None) is None}
        fields = apply_values(fields, missing, "ia")
        fields = apply_values(fields, upload.corrections, "declare")
        item = AnalyzedDocument(upload, pdf, classification, fields, [*pdf.warnings, *notes])

        # Doublon : même fichier, ou même texte enregistré dans un autre fichier.
        keys = [pdf.sha256] + ([squash(pdf.text)] if pdf.readable else [])
        item.duplicate_of = next((seen[k] for k in keys if k in seen), None)
        for key in keys:
            seen.setdefault(key, upload.filename)

        if manual:
            item.assigned_to = manual.document_id
        elif upload.assigned_to is None and doc_type:
            # La pièce nommée d'abord, puis une exigence générale que ce type satisfait.
            matches = ([d for d in ordered if d.doc_type == doc_type]
                       + [d for d in ordered if doc_type in equivalents(d.name)[0]])
            if matches:
                free = [d for d in matches if d.document_id not in taken]
                item.assigned_to = (free or matches)[0].document_id
        if item.assigned_to and not item.duplicate_of:
            taken.add(item.assigned_to)
        analyzed.append(item)
    return analyzed


def _profile(value: CitizenProfile | dict[str, Any] | None) -> CitizenProfile:
    if isinstance(value, CitizenProfile):
        return value
    value = dict(value or {})
    if "answers" not in value:  # dictionnaire à plat : tout le reste est une réponse
        known = set(CitizenProfile.model_fields)
        value["answers"] = {k: value.pop(k) for k in list(value) if k not in known}
    return CitizenProfile.model_validate(value)


def verify_dossier(procedure: Any, citizen_profile: CitizenProfile | dict[str, Any] | None,
                   uploaded_documents: Iterable[UploadedDocument | dict[str, Any]],
                   reference_date: Optional[date] = None,
                   cache: Optional[dict[bytes, PdfText]] = None) -> VerificationResult:
    """Vérifie un dossier citoyen.

    `procedure` : M3Procedure, `shared.models.Procedure`, ou dict à l'un des deux formats.
    `citizen_profile` : CitizenProfile, ou dict de réponses au questionnaire.
    `uploaded_documents` : UploadedDocument ou dicts {"filename", "content"[, "assigned_to"]}.
    """
    procedure = adapt_procedure(procedure)
    profile = _profile(citizen_profile)
    today = reference_date or date.today()
    uploads = [u if isinstance(u, UploadedDocument) else UploadedDocument.model_validate(u)
               for u in uploaded_documents]

    applicable, excluded, unknown = split_documents(procedure, profile.answers)
    analyzed = analyze_documents(procedure, uploads, applicable, cache)
    # Une pièce au nom d'un tiers (défunt, époux) ne sert jamais de référence d'identité.
    third_party = {d.document_id for d in procedure.documents if concerns_third_party(d)}
    own = [a for a in analyzed if a.assigned_to not in third_party]
    reference = reference_identity(profile, own)
    results = [
        evaluate_requirement(
            document, [a for a in analyzed
                       if a.assigned_to == document.document_id and not a.duplicate_of],
            reference, own, today)
        for document in applicable]

    _enrich(results, applicable, analyzed, procedure, today)

    # Un fichier illisible non rattaché peut être une pièce attendue : on le dit.
    unread = [a.upload.filename for a in analyzed if not a.pdf.readable and not a.assigned_to
              and a.upload.assigned_to is None]
    for result in results:
        if unread and result.status == "missing" and result.mandatory:
            result.reason += (" Un fichier déposé n'a pas pu être lu : il s'agit peut-être de cette "
                              "pièce.")

    labels = {q.id: q.label for q in procedure.questions}
    pending = [PendingDocument(document_id=d.document_id, name=d.name,
                               question=labels.get(d.condition.field, d.condition.field))
               for d in unknown]
    files = [_file_result(a, procedure, {d.document_id for d in excluded}) for a in analyzed]
    unconfirmed = relevant_unconfirmed(procedure, profile.answers)
    notices = active_notices(procedure, profile.answers)
    uncovered = any(n.blocking for n in notices)
    score = compute_score(results, sum(d.mandatory for d in unknown),
                          # aucune pièce sûre, mais d'autres à confirmer : pas une dispense
                          uncovered or bool(procedure.unconfirmed))
    recommendations = build_recommendations(applicable, results, pending, files)
    metadata_missing = procedure.source == "idarati" and not procedure.idarati_metadata_available
    controlled = score.computable and not pending and not uncovered and score.valid == score.total
    ready = controlled and not procedure.unconfirmed and not metadata_missing
    if metadata_missing:
        recommendations.append(IDARATI_METADATA_WARNING)
    elif uncovered:
        recommendations.append("Contactez l'administration compétente : la source de cette "
                               "procédure ne décrit pas votre situation.")
    elif procedure.unconfirmed and not pending and score.valid == score.total:
        start = ("Les pièces contrôlées sont conformes, mais la source en cite d'autres"
                 if score.total else "La source cite des pièces pour votre situation, mais")
        recommendations.append(f"{start} de façon incomplète. Faites confirmer la liste « Pièces "
                               "à confirmer » par l'administration.")
    elif ready:
        recommendations.append("Vos pièces obligatoires passent tous les contrôles. Munissez-vous "
                               "des originaux et confirmez les exigences auprès de "
                               "l'administration avant de vous déplacer.")
    for result, document in zip(results, applicable):  # après les recommandations
        item = _retained(result, analyzed)
        result.explanation = explain(
            document, result, _detected(item) if item else None,
            procedure.source_detail or source_label(procedure), procedure.source_url)
    fictional = any(a.pdf.fictional for a in analyzed)
    warnings = [*procedure.warnings, *(n.message for n in notices), *procedure.notes]
    if metadata_missing and IDARATI_METADATA_WARNING not in warnings:
        warnings.append(IDARATI_METADATA_WARNING)
    if procedure.is_demo:
        warnings.append("Procédure de démonstration : ses exigences ne sont pas une "
                        "réglementation vérifiée.")
    elif procedure.status != "validated":
        warnings.append("Procédure en cours de validation : exigences à confirmer auprès de "
                        "l'administration.")
    if fictional:
        warnings.append("Le dossier contient des documents fictifs de test.")
    return VerificationResult(
        procedure_id=procedure.procedure_id, completeness=0 if metadata_missing else score.completeness,
        documents=results,
        recommendations=recommendations, procedure_name=procedure.name,
        administration=procedure.administration,
        procedure_source=" : ".join(filter(None, [source_label(procedure),
                                                  procedure.source_detail])),
        procedure_source_url=procedure.source_url, procedure_status=procedure.status,
        reference_date=today, ready=ready, computable=score.computable and not metadata_missing,
        completeness_note=IDARATI_METADATA_WARNING if metadata_missing else score.note,
        mandatory_total=score.total, mandatory_valid=score.valid,
        not_applicable=[d.name for d in excluded],
        unconfirmed=list(dict.fromkeys(i.name for g in unconfirmed for i in g.items)),
        unconfirmed_groups=unconfirmed, to_clarify=pending, files=files,
        alerts=[r.alert for r in results if r.alert],
        cross_checks=_cross_checks(own, analyzed, profile),
        warnings=warnings, contains_fictional_documents=fictional)


def _retained(result: DocumentResult, analyzed: list[AnalyzedDocument]
              ) -> Optional[AnalyzedDocument]:
    """Fichier retenu pour une pièce."""
    return next((a for a in analyzed if result.filename and a.upload.filename == result.filename
                 and a.assigned_to == result.document_id and not a.duplicate_of), None)


def _detected(item: AnalyzedDocument) -> str:
    found = item.classification
    if not item.pdf.readable:
        return "Document illisible"
    if found.doc_type is None and found.semantic_label:
        return f"{found.semantic_label} (proposition de l'IA locale)"
    return found.label


def _enrich(results: list[DocumentResult], documents: list[M3Document],
            analyzed: list[AnalyzedDocument], procedure: M3Procedure, today: date) -> None:
    """Ajoute informations extraites et alerte d'expiration ; ne touche pas aux statuts."""
    for result, document in zip(results, documents):
        item = _retained(result, analyzed)
        if item:
            _human_check(result, document, item)
        if item is None or not item.pdf.readable:
            continue
        result.fields = describe(item.fields, item.pdf.page_texts or [item.pdf.text])
        result.alert = build_alert(
            document.name, item.upload.filename, item.fields.expiry_date, today,
            rule_applied(document, item).needs_expiry, is_old_title(document),
            "expiry_date" not in item.fields.origins)


def _human_check(result: DocumentResult, document: M3Document, item: AnalyzedDocument) -> None:
    """Pièce que personne ne peut contrôler automatiquement : le citoyen peut la vérifier lui-même.

    Un fichier abîmé, ou reconnu comme un autre document, ne peut pas être confirmé.
    """
    found = item.classification.doc_type
    other = found is not None and found not in accepted_types(document)
    result.human_check = (result.status == "unverifiable" and not other
                          and (item.pdf.readable or item.pdf.textless))
    result.confirmed = result.human_check and item.upload.confirmed


def recognition(item: AnalyzedDocument, documents: Iterable[M3Document]) -> str:
    """« reconnu », « a_verifier » ou « non_reconnu » : ce que la lecture a établi, sans juger la conformité."""
    found = item.classification
    if item.pdf.textless:
        return "a_verifier" if item.assigned_to else "non_reconnu"
    if not item.pdf.readable:
        return "non_reconnu"
    document = next((d for d in documents if d.document_id == item.assigned_to), None)
    if document and item.manual:
        known = found.doc_type in accepted_types(document) or (
            found.doc_type is None and found.scores.get(document.doc_type, 0) >= 3)
        return "reconnu" if known and not item.pdf.uncertain else "a_verifier"
    if found.doc_type:
        return "a_verifier" if item.pdf.uncertain else "reconnu"
    return "a_verifier" if item.assigned_to or found.semantic_label else "non_reconnu"


def _cross_checks(own: list[AnalyzedDocument], analyzed: list[AnalyzedDocument],
                  profile: CitizenProfile) -> list[CrossCheck]:
    """Compare les pièces de la même personne ; celles d'un tiers sont écartées."""
    items = [a for a in own if a.pdf.readable and not a.duplicate_of and a.assigned_to]
    moved = any("adresse" in k and squash(str(v)) == "oui" for k, v in profile.answers.items())
    return [check for i, left in enumerate(items) for right in items[i + 1:]
            for check in cross_check(left.upload.filename, left.fields, right.upload.filename,
                                     right.fields, moved)]


def _file_result(item: AnalyzedDocument, procedure: M3Procedure, excluded: set[str]) -> FileResult:
    note = None
    if item.duplicate_of:
        note = f"Doublon de « {item.duplicate_of} », non pris en compte."
    elif not item.pdf.readable:
        note = item.pdf.error
    elif item.assigned_to in excluded:
        note = "Pièce non exigée dans votre situation."
    elif item.assigned_to is None:
        note = ("Type non reconnu : indiquez de quelle pièce il s'agit."
                if item.classification.doc_type is None and item.upload.assigned_to is None
                else "Pièce non demandée par cette procédure.")
    elif item.notes:
        note = " ".join(item.notes)
    name = next((d.name for d in procedure.documents if d.document_id == item.assigned_to), None)
    return FileResult(filename=item.upload.filename, detected_type=item.classification.label,
                      confidence=item.classification.confidence, assigned_to=name,
                      recognition=recognition(item, procedure.documents),
                      readable=item.pdf.readable, duplicate_of=item.duplicate_of, note=note)
