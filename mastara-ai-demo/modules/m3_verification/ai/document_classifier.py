"""Classification sémantique locale, en renfort des règles documentaires.

Les règles (titre, mentions) décident quand elles le peuvent. Sinon, le texte est comparé
par le modèle local EmbeddingGemma 2 à une description de chaque type. Le résultat n'est
qu'une proposition : la pièce reste « non vérifiable » tant que le citoyen ne confirme pas.
Le nom du fichier n'est jamais transmis.
"""
from __future__ import annotations

from typing import Iterable

from ..classifier import default_rules
from ..models import Classification, M3Document
from .retriever import _cosine
from .vector_store import embed_public

DESCRIPTIONS = {
    "carte_identite": "Carte nationale d'identité électronique marocaine, nom, prénom, date de "
                      "naissance, numéro CIN, valable jusqu'au. البطاقة الوطنية للتعريف",
    "carte_sejour": "Titre de séjour d'un étranger résidant au Maroc, nationalité, motif du séjour, "
                    "validité. بطاقة الإقامة",
    "passeport": "Passeport, document de voyage international, numéro de passeport, date d'expiration. "
                 "جواز السفر",
    "justificatif_domicile": "Certificat de résidence : l'autorité locale atteste que la personne habite "
                             "à une adresse. شهادة السكنى",
    "acte_naissance": "Extrait d'acte de naissance de l'état civil : né le, à, fils ou fille de, officier "
                      "d'état civil. رسم الولادة",
    "contrat_vente": "Contrat de vente d'un bien immobilier entre un vendeur et un acquéreur, prix. "
                     "عقد البيع",
    "contrat_bail": "Contrat de location entre un bailleur et un locataire, loyer mensuel. عقد الكراء",
    "formulaire": "Formulaire administratif à remplir et signer, demande adressée à une administration. "
                  "استمارة طلب",
}
OTHER = {
    "attestation": ("Attestation administrative", "Attestation délivrée par une administration ou un "
                    "employeur certifiant un fait : travail, scolarité, perte. شهادة إدارية"),
    "facture": ("Facture", "Facture d'eau, d'électricité ou d'achat, montant à payer, date d'échéance. "
                "فاتورة"),
    "courrier": ("Autre document", "Lettre, curriculum vitae, article, recette, publicité ou texte sans "
                 "valeur administrative. رسالة"),
}
# Seuils mesurés sur le jeu d'évaluation (tests/m3_ai_eval) : proximité minimale et écart
# avec le deuxième type. En dessous, le document reste de type inconnu.
MIN_SIMILARITY = .65
MIN_MARGIN = .01

def _types(documents: Iterable[M3Document]) -> dict[str, tuple[str, str]]:
    rules = default_rules()
    types = {k: (rules[k].label, text) for k, text in DESCRIPTIONS.items() if k in rules}
    types |= OTHER
    for document in documents:  # pièces propres à la procédure
        if document.doc_type.startswith("custom:"):
            types[document.doc_type] = (document.name, document.name)
    return types


def ranking(text: str, documents: Iterable[M3Document], llm) -> list[tuple[float, str, str]]:
    """(similarité, type, libellé), du plus proche au plus lointain ; vide sans modèle."""
    types = _types(documents)
    vectors = embed_public(llm, [f"title: none | text: {d}" for _, d in types.values()])
    query = llm.embed([f"task: classification | query: {' '.join(text.split())[:1200]}"]) \
        if vectors else None
    if not query:
        return []
    return sorted(((_cosine(query[0], vector), key, label)
                   for (key, (label, _)), vector in zip(types.items(), vectors)), reverse=True)


def add_semantic_opinion(classification: Classification, text: str,
                         documents: Iterable[M3Document], llm) -> Classification:
    """Ajoute une proposition quand les règles n'ont pas tranché."""
    if classification.doc_type or len(text.split()) < 6 or not llm.status().embedding:
        return classification
    ranked = ranking(text, list(documents), llm)
    if len(ranked) < 2 or ranked[0][0] < MIN_SIMILARITY or ranked[0][0] - ranked[1][0] < MIN_MARGIN:
        return classification
    _, key, label = ranked[0]
    if key == "courrier":
        return classification
    known = key not in OTHER
    return classification.model_copy(update={
        "semantic_type": key if known else None, "semantic_label": label,
        "evidence": [*classification.evidence, "sens général du texte (IA locale)"]})
