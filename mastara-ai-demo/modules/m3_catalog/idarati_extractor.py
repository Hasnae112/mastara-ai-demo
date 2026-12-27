"""Lecture des rubriques publiques visibles et des fiches locales."""
from datetime import date
from hashlib import sha256
import re
from bs4 import BeautifulSoup
from .normalizer import key
from .schema import Question, Condition
from .validator import Piece, Record, validate_procedure


def digest(value):
    return sha256(value.encode("utf8")).hexdigest()


def clean(text):
    return " ".join(text.replace("\u200f", "").split()).strip(" •▪–-")


FIELDS = {
    "documents": r"documents (?:requis|nécessaires|à fournir)|pièces (?:justificatives|à fournir|à joindre)(?: obligatoires)?|الوثائق المطلوبة|الوثائق اللازمة",
    "administration": r"administration(?: responsable)?|organisme|الإدارة",
    "service": r"service chargé de la délivrance|service compétent|المصلحة المكلفة بالتسليم",
    "deposit": r"service chargé de recevoir la demande|lieu de dépôt|مكان الإيداع",
    "submission": r"modalités de dépôt|طريقة الإيداع",
    "delay": r"délai.*?décision administrative|délais?(?: de traitement)?|الأجل",
    "fees": r"coût|frais|الرسوم|التكلفة|الكلفة",
    "laws": r"actes légaux|références (?:réglementaires|juridiques)|النصوص القانونية",
    "category": r"catégorie|thématique|الفئة",
    "description": r"description|الوصف",
    "eligibility": r"conditions(?: d.éligibilité)?|الشروط",
    "prerequisites": r"prérequis|المتطلبات",
    "beneficiaries": r"bénéficiaires|المستفيدون",
    "notes": r"remarques?|observations?|ملاحظات"
}


def sections(lines):
    buckets, field = {"head": []}, "head"
    for line in lines:
        title, _, rest = line.partition(":")
        match = next((k for k, pat in FIELDS.items() if re.fullmatch(pat, title.strip(), re.I)), None)
        if match:
            field = match
            line = rest.strip()
        if line:
            buckets.setdefault(field, []).append(line)
    return buckets


def extract_conditions(text):
    patterns = [
        (r"pour les militaires", "militaire", "Êtes-vous militaire ?", "oui"),
        (r"pour les (?:personnes )?mineur(?:e)?s|للقاصرين", "mineur", "Le bénéficiaire est-il mineur ?", "oui"),
        (r"pour les marocains(?: résidant au Maroc ou à l.étranger)?", "profil", "Quel est votre profil ?", "marocain"),
        (r"pour les étrangers résidant au maroc", "profil", "Quel est votre profil ?", "etranger_resident"),
        (r"si l.adresse (?:change|est différente de celle de la cni)", "adresse", "L’adresse diffère-t-elle de la CNI ?", "oui"),
        (r"en cas de renouvellement", "renouvellement", "Est-ce un renouvellement ?", "oui"),
    ]
    for pattern, field, label, value in patterns:
        found = re.search(pattern, text, re.I)
        if found and not text[found.end():].strip(" .,;:)"):
            options = ["marocain", "etranger_resident"] if field == "profil" else ["oui", "non"]
            return found[0], Condition(field=field, operator="eq", value=value), Question(id=field, label=label, options=options)
    return None, None, None


def normalize_procedure(text):
    for pattern, code in [(r"carte (?:nationale )?d.identité|cnie?\b|\bcin\b|البطاقة الوطنية", "carte_identite"),
                          ("carte de séjour|بطاقة الإقامة", "carte_sejour"),
                          ("certificat de résidence|شهادة السكن", "justificatif_domicile"),
                          ("contrat de vente|عقد البيع", "contrat_vente"),
                          ("photographie|photo d.identité", "photo_identite"),
                          ("permis de construire", "permis_construire"),
                          ("acte de naissance|رسم الولادة", "acte_naissance")]:
        if re.search(pattern, text, re.I):
            return code
    return "doc_" + digest(key(text))[:12]


def extract_documents(items, public=False):
    docs, questions, review = [], {}, []
    for i, line in enumerate(items, 1):
        if key(line) in {"aucun", "néant", "لا شيء"}:
            continue
        original, cond, question = extract_conditions(line)
        core = line if not original else line[:line.rfind(original)].strip(" ,(")
        uncertain = re.search(r"\b(si|sauf|selon|ou|soit|lorsque|pour|dont|éventuellement|إذا|أو|عند|حسب|في حالة)\b|lorsqu[’']|cas de|le cas échéant|/|à défaut|sous réserve|condition|[؛;]|^[-•]?$", core, re.I)
        if uncertain:
            original = original or line
            cond = question = None
        if question:
            questions[question.id] = question
        count = re.search(r"(\d+)\s*(?:exemplaires?|copies?|photos?|نسخ)", line, re.I)
        age = re.search(r"(?:moins de|ne dépassant pas|datant de)\s*[\w() ]{1,20}?(?:jours?|mois|ans?)", line, re.I)
        validity = re.search(r"valable\s+(\d+)\s+jours?", line, re.I)
        form = "copie" if re.search("copie|نسخة", line, re.I) else "original" if re.search("original|أصل", line, re.I) else None
        name = core if cond else line
        ident = normalize_procedure(name)
        if any(d.document_id == ident for d in docs):
            if any(key(d.name) == key(name) for d in docs):
                review.append(f"Ligne répétée {i}")
                continue
            ident += "_" + digest(key(name))[:6]
        if uncertain:
            review.append(f"Pièce {i} : alternative ou condition à relire")
        docs.append(Piece(document_id=ident, name=name, mandatory=None if uncertain else not bool(
            re.search("facultati|optionnel|اختياري", line, re.I)), condition=cond, original_condition=original,
            copies=int(count[1]) if count else None, form=form, validity_days=int(validity[1]) if validity else None,
            max_age=age[0] if age else None, review=bool(uncertain),
            evidence=f"Documents requis, ligne {i}" if public else line))
    return docs, list(questions.values()), review


def extract_procedure(content, *, reference, url=None, method="HTML", source="local"):
    lines = [clean(x) for x in content.splitlines() if clean(x)]
    if not lines:
        raise ValueError("Texte absent, OCR nécessaire")
    data = sections(lines)
    head = data.pop("head")
    if not head or "documents" not in data:
        raise ValueError("Titre ou rubrique des pièces absente, fiche non exploitable")
    title = head[0]
    portal_layout = any("traduction" in x for x in head)
    if url and not portal_layout:
        raise ValueError("Structure Idarati non reconnue")
    docs, questions, review = extract_documents(data.pop("documents"), bool(url))
    if not docs:
        raise ValueError("Aucune pièce identifiable")
    if portal_layout:
        data["administration"] = [head[-1]] if "automatique" not in head[-1] else []
        if len(head) > 1 and "traduction" not in head[1] and head[1] != title:
            data["description"] = [head[1]]
        review.append("Traduction française indicative, vérifier la version arabe.")
    if "notes" in data:
        review.append("Remarques à consulter dans la source")
        data.pop("notes")
    if "eligibility" in data or "prerequisites" in data:
        review.append("Conditions générales à vérifier")
    lang = "name_ar" if re.search("[ء-ي]", title[0]) else "name_fr"
    attrs = {k: " | ".join(v) or None for k,v in data.items()}
    return validate_procedure(Record(procedure_id="IDR_" + url.rstrip("/").split("/")[-1] if url else "LOC_" + digest(key(title))[:16],
        reference=reference, method=method, source_url=url, source="idarati" if url else source,
        retrieved=date.today(), fingerprint=digest("\n".join(lines)), documents=docs, questions=questions,
        review=review, **{lang:title}, **attrs))


def html_text(raw):
    html = BeautifulSoup(raw, "html.parser")
    for tag in html.select("script,style,nav,footer,header nav,aside,noscript,button:not([aria-expanded]),.breadcrumbs"):
        tag.decompose()
    root = html.find("main") or html.body or html
    if len(root.select("h1")) > 1:
        raise ValueError("Plusieurs titres, fournir une fiche par fichier")
    for tag in root.find_all(["p","li","div","h1","h2","h3","h4","br","tr","dt","dd"]):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = root.get_text(" ", strip=False)
    if root.h1:
        title = root.h1.get_text(" ", strip=False)
        text = text[text.index(title):]
    return text.split("Utilisation des données personnelles et des cookies")[0]
