"""Disponibilit? des moteurs M1 sans d?pendance Streamlit."""
import os

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")


def ollama_status() -> tuple[bool, str]:
    """Teste la disponibilité d'Ollama et du modèle configuré."""

    try:
        import ollama

        client = ollama.Client(host=OLLAMA_HOST, timeout=3)
        models = client.list()
        names = [
            getattr(item, "model", None) or item.get("model", "")
            for item in getattr(models, "models", None) or models.get("models", [])
        ]
    except Exception as error:
        return False, (
            f"Ollama est inaccessible ({OLLAMA_HOST}). Lancez `ollama serve` "
            f"puis `ollama pull {OLLAMA_MODEL}`. Détail : {type(error).__name__}."
        )

    if not any(name.split(":")[0] == OLLAMA_MODEL.split(":")[0] for name in names):
        return False, (
            f"Ollama répond, mais le modèle « {OLLAMA_MODEL} » n'est pas installé. "
            f"Lancez `ollama pull {OLLAMA_MODEL}`."
        )

    return True, f"Ollama disponible, modèle « {OLLAMA_MODEL} »."


def tesseract_status() -> tuple[bool, str]:
    try:
        import pytesseract

        from backend import pdf_parser  # configure le chemin de Tesseract

        version = pytesseract.get_tesseract_version()
        return True, f"Tesseract {version} (langues : {pdf_parser._ocr_languages()})."
    except Exception:
        return False, "Tesseract introuvable : seuls les PDF avec texte sélectionnable sont lus."
