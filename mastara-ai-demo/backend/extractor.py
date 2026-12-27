
import os
import re
import json
import logging
import ollama
import unicodedata

from shared.models import Procedure


logger = logging.getLogger(__name__)

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

REFERENCE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "shared",
    "pieces_reference.json"
)


# --------------------------------------------------
# 1. NORMALISATION
# --------------------------------------------------

def normalize_text(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"[‐‑‒–—-]", " ", text)
    return " ".join(text.split()).casefold()


def normalize_with_offsets(text):
    chars = []
    offsets = []
    previous_space = True

    for index, original_char in enumerate(text):
        decomposed = unicodedata.normalize("NFKD", original_char)

        for char in decomposed:
            if unicodedata.combining(char):
                continue

            if char in "’‘":
                char = "'"

            if char in "‐‑‒–—-":
                char = " "

            for output_char in char.casefold():
                if output_char.isspace():
                    if not previous_space:
                        chars.append(" ")
                        offsets.append(index)
                    previous_space = True
                else:
                    chars.append(output_char)
                    offsets.append(index)
                    previous_space = False

    while chars and chars[-1] == " ":
        chars.pop()
        offsets.pop()

    return "".join(chars), offsets


# --------------------------------------------------
# 2. REFERENTIEL
# --------------------------------------------------

def load_document_reference():
    if not os.path.exists(REFERENCE_PATH):
        raise FileNotFoundError(
            f"Référentiel introuvable : {REFERENCE_PATH}"
        )

    with open(REFERENCE_PATH, "r", encoding="utf-8") as file:
        data = json.load(file)

    documents = data.get("documents", [])

    if not isinstance(documents, list):
        raise ValueError("Le référentiel doit contenir une liste.")

    return documents


def identify_document(document_name, reference):
    """
    Recherche une correspondance exacte ou un alias présent
    dans le nom du document. En cas de plusieurs possibilités,
    privilégie l'alias le plus long.
    """

    name = normalize_text(document_name)

    if not name:
        return None

    matches = []

    for item in reference:
        if not isinstance(item, dict):
            continue

        document_id = item.get("id")

        if not document_id:
            continue

        names = [item.get("name", "")]
        names.extend(item.get("aliases", []))

        for ref_name in names:
            normalized = normalize_text(ref_name)

            if not normalized:
                continue

            if normalized == name or normalized in name:
                matches.append((len(normalized), document_id))

    if not matches:
        return None

    matches.sort(reverse=True)
    return matches[0][1]


def generate_document_id(name):
    normalized = normalize_text(name)
    slug = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    return f"doc_{slug[:60]}" if slug else "doc_inconnu"


# --------------------------------------------------
# 3. PAGES
# --------------------------------------------------

def split_pages(text):
    matches = list(
        re.finditer(
            r"---\s*Page\s+(\d+)\s*---",
            text,
            re.IGNORECASE
        )
    )

    if not matches:
        return {1: text.strip()} if text.strip() else {}

    pages = {}

    for index, match in enumerate(matches):
        start = match.end()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )

        page_number = int(match.group(1))
        page_text = text[start:end].strip()

        if page_text:
            pages[page_number] = page_text

    return pages


# --------------------------------------------------
# 4. VERIFICATION DES SOURCES
# --------------------------------------------------

def find_exact_excerpt(excerpt, page_text):
    if not isinstance(excerpt, str) or not excerpt.strip():
        return None

    normalized_excerpt = normalize_text(excerpt)

    if len(normalized_excerpt) < 10:
        return None

    normalized_page, offsets = normalize_with_offsets(page_text)
    position = normalized_page.find(normalized_excerpt)

    if position == -1:
        return None

    end_position = position + len(normalized_excerpt)

    if end_position > len(offsets):
        return None

    original_start = offsets[position]
    original_end = offsets[end_position - 1] + 1

    return page_text[original_start:original_end].strip()


def find_source(excerpt, filename, pages, preferred_pages=None):
    page_numbers = []

    if isinstance(preferred_pages, list):
        for number in preferred_pages:
            try:
                number = int(number)

                if number in pages and number not in page_numbers:
                    page_numbers.append(number)

            except (TypeError, ValueError):
                continue

    for number in pages:
        if number not in page_numbers:
            page_numbers.append(number)

    for number in page_numbers:
        verified = find_exact_excerpt(excerpt, pages[number])

        if verified:
            return {
                "filename": filename,
                "pages": [number],
                "excerpt": verified
            }

    return {
        "filename": filename,
        "pages": [],
        "excerpt": None
    }


# --------------------------------------------------
# 5. NETTOYAGE
# --------------------------------------------------

def clean_optional_value(value):
    if value is None:
        return None

    if isinstance(value, str):
        value = value.strip()

        if value.casefold() in [
            "", "null", "none", "n/a",
            "non disponible", "inconnu"
        ]:
            return None

        return value

    return value


def clean_integer(value):
    value = clean_optional_value(value)

    if value is None or isinstance(value, bool):
        return None

    try:
        number = int(value)
        return number if number >= 0 else None
    except (TypeError, ValueError):
        return None


def clean_boolean(value, default=False):
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        value = normalize_text(value)

        if value in ["true", "oui", "yes", "obligatoire"]:
            return True

        if value in ["false", "non", "no", "facultatif"]:
            return False

    return default


def clean_string_list(values):
    if not isinstance(values, list):
        return []

    result = []

    for value in values:
        if isinstance(value, str):
            value = value.strip()

            if value and value not in result:
                result.append(value)

    return result


# --------------------------------------------------
# 6. EXTRACTION DES DOCUMENTS DEPUIS LE PDF
# --------------------------------------------------

DOCUMENT_HEADINGS = [
    r"pieces\s+a\s+fournir",
    r"pieces\s+a\s+joindre",
    r"documents\s+a\s+fournir",
    r"documents\s+a\s+joindre",
    r"liste\s+des\s+pieces",
    r"pieces\s+justificatives"
]

SECTION_ENDINGS = [
    r"conditions?",
    r"delais?",
    r"modalites?",
    r"depot",
    r"procedure",
    r"cout",
    r"frais",
    r"observations?",
    r"remarques?",
    r"contact",
    r"lieu\s+de\s+depot"
]


def normalize_heading(line):
    normalized = normalize_text(line).strip(" :.-")

    # Supprimer la numérotation : 3. / 4) / 2 -
    normalized = re.sub(
        r"^\s*\d+\s*[.)\-:]\s*",
        "",
        normalized
    )

    # Supprimer les mentions de continuation
    normalized = re.sub(
        r"\s*\(?\s*(suite|continuation)\s*\)?\s*$",
        "",
        normalized
    )

    return normalized.strip(" :.-")


def is_document_heading(line):
    normalized = normalize_heading(line)

    return any(
        re.fullmatch(pattern, normalized)
        for pattern in DOCUMENT_HEADINGS
    )


def is_section_ending(line):
    normalized = normalize_heading(line)

    return any(
        re.match(r"^" + pattern + r"(?:\s|$)", normalized)
        for pattern in SECTION_ENDINGS
    )


def extract_document_items(section):
    """
    Extrait les lignes d'une section de pièces à fournir.
    Accepte les listes numérotées, les puces et les lignes simples.
    """

    lines = [
        line.strip()
        for line in section.splitlines()
        if line.strip()
    ]

    items = []

    for line in lines:
        cleaned = re.sub(
            r"^\s*(?:[-*•▪◦]|\d+\s*[.)\-])\s*",
            "",
            line
        ).strip()

        if len(normalize_text(cleaned)) >= 10:
            items.append(cleaned)

    return items


def extract_document_sections(pages):
    """
    Repère les sections de documents sur toutes les pages.
    """

    sections = []

    for page_number, page_text in pages.items():
        lines = page_text.splitlines()
        inside_section = False
        current_lines = []

        for line in lines:
            stripped = line.strip()

            if is_document_heading(stripped):
                if current_lines:
                    sections.append(
                        (page_number, "\n".join(current_lines))
                    )

                inside_section = True
                current_lines = []
                continue

            if inside_section and is_section_ending(stripped):
                if current_lines:
                    sections.append(
                        (page_number, "\n".join(current_lines))
                    )

                inside_section = False
                current_lines = []
                continue

            if inside_section:
                current_lines.append(line)

        if inside_section and current_lines:
            sections.append(
                (page_number, "\n".join(current_lines))
            )

    return sections


def extract_document_evidence(filename, pages, reference):
    """
    Extrait les documents mentionnés dans les sections du PDF.

    Les documents ne sont retenus que si leur extrait est
    vérifiable dans la page d'origine.

    Un document est conditionnel uniquement si le texte
    contient une indication conditionnelle explicite.
    """

    documents_by_id = {}
    conditions_by_key = {}

    conditional_patterns = [
        r"\bsi\b",
        r"\blorsque\b",
        r"\ben cas de\b",
        r"\bdans le cas de\b",
        r"\bsauf\b",
        r"\bselon\b"
    ]

    sections = extract_document_sections(pages)

    for page_number, section in sections:
        items = extract_document_items(section)

        for item in items:
            normalized = normalize_text(item)

            if len(normalized) < 10:
                continue

            source = find_source(
                item,
                filename,
                {page_number: pages[page_number]}
            )

            if not source["excerpt"]:
                continue

            is_conditional = any(
                re.search(pattern, normalized)
                for pattern in conditional_patterns
            )

            document_name = item.strip()

            # Enlève uniquement la ponctuation finale.
            document_name = document_name.rstrip(" .;:")

            document_id = identify_document(
                document_name,
                reference
            )

            if not document_id:
                document_id = generate_document_id(document_name)

            document = {
                "id": document_id,
                "name": document_name,
                "mandatory": not is_conditional,
                "validity_days": None,
                "issued_by_procedure_id": None,
                "issuing_authority": None,
                "source": source
            }

            if document_id not in documents_by_id:
                documents_by_id[document_id] = document

            # Une condition n'est créée que si elle est
            # explicitement présente dans la ligne du document.
            if is_conditional:
                condition_match = re.search(
                    r"\b(?:si|lorsque|en cas de|dans le cas de|sauf|selon)\b(.+)",
                    item,
                    re.IGNORECASE
                )

                if condition_match:
                    condition_text = condition_match.group(0).strip()

                    condition = {
                        "field": f"required_document:{document_id}",
                        "operator": "requis_si",
                        "value": condition_text,
                        "text": condition_text,
                        "source": source
                    }

                    key = normalize_text(
                        condition["field"] + "|" +
                        condition["operator"] + "|" +
                        condition["value"]
                    )

                    conditions_by_key[key] = condition

    return (
        list(documents_by_id.values()),
        list(conditions_by_key.values())
    )


# --------------------------------------------------
# 7. RECUPERATION DES DOCUMENTS PROPOSES PAR OLLAMA
# --------------------------------------------------

def flatten_raw_documents(raw_procedure):
    """
    Récupère les documents même si Ollama les a placés
    par erreur dans des objets prerequisites imbriqués.

    Seuls les objets contenant un nom et une source sont
    considérés comme des propositions de documents.
    """

    documents = []
    visited = set()

    def walk(value):
        if isinstance(value, dict):
            object_id = id(value)

            if object_id in visited:
                return

            visited.add(object_id)

            name = clean_optional_value(value.get("name"))
            source = value.get("source")

            if name and isinstance(source, dict):
                documents.append(value)

            for key in [
                "required_documents",
                "prerequisites",
                "documents"
            ]:
                child = value.get(key)

                if isinstance(child, (list, dict)):
                    walk(child)

        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(raw_procedure.get("required_documents", []))
    walk(raw_procedure.get("prerequisites", []))

    return documents


def process_documents(raw_documents, filename, pages, reference):
    """
    Ne conserve que les documents dont la source est vérifiable.
    Les validités et autorités non vérifiées ne sont pas conservées.
    """

    if not isinstance(raw_documents, list):
        return []

    documents_by_id = {}

    for item in raw_documents:
        if not isinstance(item, dict):
            continue

        name = clean_optional_value(item.get("name"))

        if not name:
            continue

        source_data = item.get("source")

        if not isinstance(source_data, dict):
            continue

        verified_source = find_source(
            source_data.get("excerpt"),
            filename,
            pages,
            source_data.get("pages")
        )

        if not verified_source["excerpt"]:
            continue

        document_id = identify_document(name, reference)

        if not document_id:
            document_id = generate_document_id(name)

        documents_by_id[document_id] = {
            "id": document_id,
            "name": name,
            "mandatory": clean_boolean(
                item.get("mandatory"),
                default=False
            ),
            "validity_days": None,
            "issued_by_procedure_id": None,
            "issuing_authority": None,
            "source": verified_source
        }

    return list(documents_by_id.values())


# --------------------------------------------------
# 8. CONDITIONS
# --------------------------------------------------

def process_conditions(raw_conditions, filename, pages):
    """
    Ne conserve pas les conditions non justifiées par une citation.
    """

    if not isinstance(raw_conditions, list):
        return []

    conditions_by_key = {}

    for item in raw_conditions:
        if not isinstance(item, dict):
            continue

        field = clean_optional_value(item.get("field"))
        operator = clean_optional_value(item.get("operator"))
        value = clean_optional_value(item.get("value"))

        if not field or not operator or not value:
            continue

        source_data = item.get("source")

        if not isinstance(source_data, dict):
            continue

        verified_source = find_source(
            source_data.get("excerpt"),
            filename,
            pages,
            source_data.get("pages")
        )

        if not verified_source["excerpt"]:
            continue

        # Contrat v2 : `text` est obligatoire. L'ancien nom `explanation`
        # reste accepté en entrée (anciennes réponses du LLM).
        text = (
            clean_optional_value(item.get("text"))
            or clean_optional_value(item.get("explanation"))
            or f"{field} {operator} {value}"
        )

        condition = {
            "field": field,
            "operator": operator,
            "value": value,
            "text": str(text),
            "source": verified_source
        }

        key = normalize_text(field + "|" + operator + "|" + value)
        conditions_by_key[key] = condition

    return list(conditions_by_key.values())


# --------------------------------------------------
# 9. VERIFICATION DES DELAIS
# --------------------------------------------------

def extract_verified_processing_days(complete_text):
    """
    Récupère un délai uniquement si un nombre de jours
    est explicitement associé au traitement ou à la délivrance.
    """

    patterns = [
        r"(?:delai|traitement)[^.\n]{0,100}?"
        r"(\d+)\s+jours?(?:\s+ouvrables?)?",

        r"(\d+)\s+jours?(?:\s+ouvrables?)?"
        r"[^.\n]{0,100}?(?:traitement|delivrance)"
    ]

    for pattern in patterns:
        match = re.search(
            pattern,
            complete_text,
            re.IGNORECASE
        )

        if match:
            try:
                return int(match.group(1))
            except (TypeError, ValueError):
                continue

    return None


def extract_verified_deadline_days(complete_text):
    """
    Récupère une échéance uniquement si le document
    mentionne explicitement une date limite ou un délai
    de dépôt.
    """

    patterns = [
        r"(?:delai limite|date limite|au plus tard)"
        r"[^.\n]{0,100}?(\d+)\s+jours?",

        r"(\d+)\s+jours?[^.\n]{0,100}?"
        r"(?:date limite|au plus tard|delai de depot)"
    ]

    for pattern in patterns:
        match = re.search(
            pattern,
            complete_text,
            re.IGNORECASE
        )

        if match:
            try:
                return int(match.group(1))
            except (TypeError, ValueError):
                continue

    return None


# --------------------------------------------------
# 10. PROCEDURE
# --------------------------------------------------

def process_procedure(
    raw_procedure,
    index,
    filename,
    pages,
    reference,
    complete_text
):
    if not isinstance(raw_procedure, dict):
        return None

    name = clean_optional_value(raw_procedure.get("name"))

    if not name:
        return None

    procedure_id = clean_optional_value(raw_procedure.get("id"))

    if not procedure_id:
        procedure_id = f"PROC_{index:03d}"

    # Vérification de la source proposée par Ollama.
    source_data = raw_procedure.get("source")

    if not isinstance(source_data, dict):
        source_data = {}

    procedure_source = find_source(
        source_data.get("excerpt"),
        filename,
        pages,
        source_data.get("pages")
    )

    # Secours : recherche du nom de procédure dans le PDF.
    # Aucun titre extérieur ou prédéfini n'est utilisé.
    if not procedure_source["excerpt"]:
        procedure_source = find_source(
            name,
            filename,
            pages
        )

    # Une procédure sans preuve documentaire est rejetée.
    if not procedure_source["excerpt"]:
        return None

    # Extraction déterministe des pièces depuis le PDF.
    extracted_documents, extracted_conditions = (
        extract_document_evidence(
            filename,
            pages,
            reference
        )
    )

    # Si aucune pièce n'est trouvée dans les sections du PDF,
    # on vérifie les propositions d'Ollama.
    if not extracted_documents:
        raw_documents = flatten_raw_documents(raw_procedure)

        extracted_documents = process_documents(
            raw_documents,
            filename,
            pages,
            reference
        )

    # Les conditions explicites des pièces sont prioritaires.
    # Sinon, on vérifie les conditions proposées par Ollama.
    if not extracted_conditions:
        extracted_conditions = process_conditions(
            raw_procedure.get("conditions", []),
            filename,
            pages
        )

    processing_days = extract_verified_processing_days(
        complete_text
    )

    deadline_days = extract_verified_deadline_days(
        complete_text
    )

    procedure = {
        "id": str(procedure_id),
        "name": name,

        # Informations non vérifiées : null.
        "description": None,
        "organism": None,

        # Le modèle attend une liste de chaînes.
        "prerequisites": clean_string_list(
            raw_procedure.get("prerequisites", [])
        ),

        "required_documents": extracted_documents,
        "conditions": extracted_conditions,

        "processing_days": processing_days,
        "deadline_days": deadline_days,

        "status": "draft",
        "source": procedure_source
    }

    return Procedure.model_validate(procedure).model_dump(mode="json")


# --------------------------------------------------
# 11. EXTRACTION OLLAMA
# --------------------------------------------------

def request_raw_procedures(
    text: str,
    filename: str = "unknown.pdf",
    model: str | None = None
) -> list:
    """
    Interroge le LLM (Ollama) et retourne la liste brute des procédures
    proposées. Rien n'est encore vérifié à ce stade.
    """

    model = model or OLLAMA_MODEL

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Le texte du document est vide.")

    reference = load_document_reference()

    reference_text = json.dumps(
        reference,
        ensure_ascii=False,
        indent=2
    )

    filename_json = json.dumps(
        filename,
        ensure_ascii=False
    )

    prompt = f"""
Tu es un système expert chargé d'extraire des procédures
administratives marocaines à partir de documents PDF.

Le document peut être rédigé en français, en arabe ou dans les deux langues.

MISSION :
Extraire toutes les procédures distinctes et leurs informations.

FORMAT OBLIGATOIRE :
Retourne un objet JSON contenant une clé "procedures".

Chaque procédure doit respecter cette structure :

{{
  "id": null,
  "name": null,
  "description": null,
  "organism": null,
  "prerequisites": [],
  "required_documents": [],
  "conditions": [],
  "processing_days": null,
  "deadline_days": null,
  "status": "draft",
  "source": {{
    "filename": {filename_json},
    "pages": [],
    "excerpt": null
  }}
}}

Chaque élément de required_documents doit être un objet indépendant :

{{
  "name": "Nom du document",
  "mandatory": true,
  "validity_days": null,
  "issued_by_procedure_id": null,
  "issuing_authority": null,
  "source": {{
    "filename": {filename_json},
    "pages": [],
    "excerpt": "Citation exacte du PDF"
  }}
}}

Chaque élément de conditions doit être un objet :

{{
  "field": "champ concerné",
  "operator": "opérateur",
  "value": "valeur ou condition",
  "text": "phrase du document décrivant la condition",
  "source": {{
    "filename": {filename_json},
    "pages": [],
    "excerpt": "Citation exacte du PDF"
  }}
}}

REGLES CRITIQUES SUR LES SOURCES :
1. Copie uniquement des passages réellement présents dans le PDF.
2. Ne résume jamais un extrait.
3. N'invente jamais une citation ou un numéro de page.
4. Chaque extrait doit être suffisamment long pour être retrouvé.
5. Si tu ne trouves pas de passage exact, n'inclus pas l'élément.
6. Le nom d'un document peut être normalisé, mais sa source doit rester littérale.

REGLES D'EXTRACTION :
- Analyse toutes les pages.
- Identifie chaque procédure réellement décrite.
- Les prerequisites doivent être une liste de chaînes.
- Les required_documents doivent être une liste plate d'objets.
- Ne place jamais les documents dans prerequisites.
- Ne confonds pas une pièce justificative avec un prérequis.
- N'invente aucune pièce, condition, autorité ou délai.
- Un délai ne doit être renseigné que s'il est explicitement indiqué.
- Une condition doit décrire une situation réellement mentionnée.
- Ne crée pas de condition artificielle.
- Un document demandé uniquement dans une situation particulière est conditionnel.
- Pour un document conditionnel, utilise mandatory=false.
- Ne transforme pas une simple mention en obligation.
- Les prérequis doivent être explicitement indiqués.
- N'associe pas des documents à une procédure différente.
- Utilise les identifiants du référentiel lorsqu'une correspondance exacte existe.
- Le statut initial est toujours draft.
- Si une information est absente, utilise null ou une liste vide.
- Si aucune procédure n'est présente, retourne une liste vide.

IMPORTANT :
Les extraits doivent être recherchés dans le DOCUMENT COMPLET ci-dessous.
Ne reprends aucune phrase provenant de ces instructions comme source.

Retourne uniquement un objet JSON valide.
Respecte exactement les noms de champs décrits ci-dessus.

REFERENTIEL DES DOCUMENTS :
{reference_text}

DOCUMENT COMPLET :
{text}
"""

    client = ollama.Client(host=OLLAMA_HOST, timeout=120)

    response = client.chat(
        model=model,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
        format="json",
        options={
            "temperature": 0,
            "num_predict": 7000
        }
    )

    raw = response["message"]["content"]

    logger.debug("Réponse brute Ollama : %s", raw)

    if not raw or not raw.strip():
        raise ValueError("Ollama a retourné une réponse vide.")

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Réponse Ollama JSON invalide : {error}"
        )

    if not isinstance(result, dict):
        raise ValueError(
            "La réponse Ollama doit être un objet JSON."
        )

    raw_procedures = result.get("procedures")

    if not isinstance(raw_procedures, list):
        raise ValueError(
            "Le champ procedures doit être une liste."
        )

    logger.info(
        "Ollama a proposé %d procédure(s) pour %s",
        len(raw_procedures),
        filename
    )

    return raw_procedures


def verify_raw_procedures(
    raw_procedures: list,
    text: str,
    filename: str = "unknown.pdf"
) -> dict:
    """
    Vérifie les propositions du LLM contre le texte réel du PDF.

    Une procédure, un document ou une condition sans citation
    retrouvable dans le PDF est rejeté. Cette étape est déterministe
    et ne dépend pas du LLM.
    """

    pages = split_pages(text)

    if not pages:
        raise ValueError("Aucune page exploitable dans le document.")

    reference = load_document_reference()

    verified_procedures = []

    for index, raw_procedure in enumerate(
        raw_procedures,
        start=1
    ):
        procedure = process_procedure(
            raw_procedure,
            index,
            filename,
            pages,
            reference,
            text
        )

        if procedure:
            verified_procedures.append(procedure)

    for procedure in verified_procedures:
        logger.info(
            "Procédure retenue : %s (%d document(s), %d condition(s))",
            procedure["name"],
            len(procedure["required_documents"]),
            len(procedure["conditions"])
        )

    return {
        "procedures": verified_procedures
    }


def extract_information(
    text: str,
    filename: str = "unknown.pdf",
    model: str | None = None
) -> dict:
    """Extraction complète : LLM puis vérification contre le PDF."""

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Le texte du document est vide.")

    if not split_pages(text):
        raise ValueError("Aucune page exploitable dans le document.")

    raw_procedures = request_raw_procedures(text, filename, model)

    return verify_raw_procedures(raw_procedures, text, filename)
