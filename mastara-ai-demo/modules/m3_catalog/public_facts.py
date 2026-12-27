"""Réduction des résultats du portail à des faits et pointeurs vérifiables."""
import re
from .schema import Question, Condition
from .validator import validate_procedure
from .idarati_extractor import digest, key, normalize_procedure

DATASET = "https://data.gov.ma/data/dataset/listes-des-actes-administratifs"
# Associations relues entre titres, administrations et profils. Jamais par proximité seule.
ARABIC = {
    "c4d8cb86-2184-4ebd-9f7e-4cc22f4f7290": (1439, "الدرك الملكي", "gendarmerie"),
    "c430f1e6-bc5b-4e08-8909-5145b01feb4a": (2091, "رسم الولادة", "naissance"),
    "e814b93c-d906-4cee-a66c-cf40628d9dd5": (1971, "جواز السفر", "passeport"),
}


def enrich_arabic(item, workbook):
    link = ARABIC.get(item.procedure_id.removeprefix("IDR_"))
    if not link or not workbook.is_file():
        return
    import openpyxl
    row, marker, keyword = link
    book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    try:
        title = book.active.cell(row, 1).value
        if title and marker in title and keyword in key(item.name_fr):
            item.name_ar = " ".join(title.split())
            item.open_data = f"MTNRA, ODbL, 28/10/2025, A{row} • {DATASET}"
    finally:
        book.close()


def excerpt(s, limit):
    if not s or len(s) <= limit:
        return s
    return s[:limit].rsplit(" ", 1)[0] + "…"


# L'expression doit être présente dans la source. Les conditions ne sont jamais
# déclenchées par un identifiant de procédure seul.
RULES = [
    (r"si la construction projetée est contiguë à une voie publique", "voie_publique",
     "La construction projetée est-elle contiguë à une voie publique ?", "Copie du constat d’alignement"),
    (r"lorsqu.il assure la direction des travaux de construction", "direction_architecte",
     "L’architecte dirige-t-il les travaux de construction ?", "Attestation de l’architecte"),
    (r"^En cas de renouvellement, l.ancien passeport doit être remis", "renouvellement",
     "Est-ce un renouvellement ?", "Ancien passeport"),
    (r"^Si le document de résidence habituelle ne comporte pas l.adresse actuelle", "adresse_absente",
     "L’adresse actuelle manque-t-elle sur le document de résidence habituelle ?", "Justificatif de résidence à l’adresse actuelle"),
    (r"dans les cas où le recours à un architecte est obligatoire en vertu de la législation en vigueur", "architecte_obligatoire",
     "L’obligation légale de recourir à un architecte a-t-elle été confirmée ?", "Contrat d’architecte"),
]


def reduce_public(item, workbook):
    if item.source != "idarati":
        return item
    enrich_arabic(item, workbook)
    full = item.description or ""
    title = key(item.name_fr)
    if "résidant à l’étranger" in title:
        item.beneficiaries = "Marocains résidant à l’étranger"
        if "mineurs de moins de 12 ans" in title:
            item.beneficiaries += ", moins de 12 ans"
    if "permis de construire" in full.lower() and "conformité" in title:
        item.description = "Contrôle de conformité des travaux au permis de construire."
    elif "permis de construire" in title:
        item.description = "Contrôle communal ou provincial du projet de construction."
    else:
        item.description = excerpt(item.description, 115)
    if item.laws:
        codes = re.findall(r"(?:n°|nº)\s*([0-9][0-9.\-]*\d)", item.laws)
        item.laws = ", ".join(dict.fromkeys(codes)) or excerpt(item.laws, 55)
    if item.fees and len(item.fees) > 160:
        item.fees = excerpt(item.fees, 100)
        item.review.append("Tarification partielle, consulter le détail des taxes.")
    for attr in ["deposit", "service"]:
        value = getattr(item, attr)
        if value and len(value) > 145:
            setattr(item, attr, " | ".join(excerpt(t, 48) for t in value.split(" | ")))
            item.review.append(f"{attr} : vérifier le guichet suivant le projet.")
    questions = {q.id:q for q in item.questions}
    item.review = [s for s in item.review if not s.startswith("Pièce ")]
    for n, doc in enumerate(item.documents, 1):
        text = doc.name
        if text.startswith("Photographie d’identité en couleur sur fond blanc ou bleu (format 35x45 mm)"):
            doc.name = "Photo d’identité couleur, fond blanc ou bleu, 35 × 45 mm, visage identifiable"
            doc.document_id = "photo_identite"
            doc.review, doc.mandatory, doc.original_condition = False, True, None
            continue
        if "services payants" in text:
            doc.review, doc.mandatory = True, None
        for pattern, field, label, name in RULES:
            m = re.search(pattern, text, re.I)
            if m and (name.lower().split()[0] in text.lower()):
                doc.original_condition = m[0]
                doc.condition = Condition(field=field, operator="eq", value="oui")
                questions[field] = Question(id=field, label=label, options=["oui", "non"])
                doc.name = name
                doc.document_id = normalize_procedure(name)
                doc.review = False
                doc.mandatory = True
                break
        else:
            if re.search(r"lorsqu|cas où|le cas échéant|sous condition|en cas|si |pour les |selon ", text, re.I) or len(text) > 225:
                doc.review = True
                doc.mandatory = None
            if "6 mois au maximum" in text:
                doc.max_age = "6 mois au maximum (branche de l’acte uniquement, à relire)"
            if doc.review:
                item.review.append(f"Pièce {n} : alternative, portée ou texte incomplet à vérifier.")
                if doc.original_condition:
                    doc.original_condition = excerpt(doc.original_condition, 95)
                if "pour les militaires" in text:
                    doc.original_condition = "pour les militaires"
                doc.name = excerpt(text, 85)
            elif len(text) > 115:
                doc.name = excerpt(text, 110)
                item.review.append(f"Pièce {n} : consulter les caractéristiques complètes.")
        if doc.review and " ou " in text:
            doc.document_id = "groupe_" + digest(key(text))[:12]
    item.questions = list(questions.values())
    return validate_procedure(item)
