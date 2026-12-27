"""Analyse explicable du texte, sans nom de fichier ni décision administrative."""
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import json
import re
import unicodedata


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Cf") and c != "ـ")
    text = text.translate(str.maketrans("ى٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "ي01234567890123456789"))
    return " ".join(re.findall(r"[a-z0-9ء-ي]+", text))


@lru_cache(maxsize=1)
def aliases():
    mapping = {
        "carte_identite": ["cnie", "cni", "carte nationale d'identité électronique",
                           "البطاقة الوطنية للتعريف", "بطاقة التعريف الوطنية", "بطاقة الهوية"],
        "carte_sejour": ["titre de séjour", "بطاقة الإقامة"],
        "justificatif_domicile": ["شهادة السكن", "شهادة السكنى", "شهادة الإقامة"],
        "contrat_vente": ["acte de vente", "عقد البيع"],
        "acte_naissance": ["acte de naissance", "رسم الولادة", "عقد الازدياد"],
        "passeport": ["passeport biométrique", "جواز السفر"],
        "livret_famille": ["livret de famille", "الدفتر العائلي"],
        "permis_construire": ["permis de construire", "رخصة البناء"],
    }
    root = Path(__file__).resolve().parents[2]
    for folder in ("shared2", "shared"):
        ref = root / folder / "pieces_reference.json"
        if ref.is_file():
            for d in json.loads(ref.read_text("utf-8-sig"))["documents"]:
                mapping.setdefault(d["id"], []).extend([d["name"], *d.get("aliases", [])])
            break
    return {code: {normalize(a) for a in names if normalize(a)} for code,names in mapping.items()}


def classify(text):
    normalized = " " + normalize(text) + " "
    return sorted(k for k, phrases in aliases().items()
                  if any(f" {phrase} " in normalized for phrase in phrases))


def script_hint(text):
    arabic = len(re.findall("[ء-ي]", text))
    latin = len(re.findall("[A-Za-zÀ-ÿ]", text))
    return "mixed" if min(arabic,latin)>=4 else "ara" if arabic>=4 else "latin" if latin>=4 else None


def fields(text):
    results, warnings = {}, []
    labels = {
        "expires_on": r"expiration|expire le|valable jusqu|fin de validite|تاريخ الانتهاء|انتهاء الصلاحية",
        "issued_on": r"delivrance|delivre le|date d emission|تاريخ الاصدار",
        "birth_date": r"naissance|تاريخ الميلاد",
    }
    for line in text.splitlines():
        clean = normalize(line)
        for name, pattern in labels.items():
            if not re.search(pattern,clean):
                continue
            dates = re.findall(r"\b\d{1,2} \d{1,2} \d{4}\b", clean)
            if len(dates) != 1 or sum(bool(re.search(p,clean)) for p in labels.values()) > 1:
                if dates or name != "birth_date":
                    warnings.append("date_uncertain")
                continue
            try:
                value = datetime.strptime(dates[0], "%d %m %Y").date().isoformat()
            except ValueError:
                warnings.append("date_uncertain")
                continue
            if name in results and value != results[name]:
                warnings.append("date_conflict")
                results[name] = None
            else:
                results[name] = value
    return {k:v for k,v in results.items() if v}, warnings
