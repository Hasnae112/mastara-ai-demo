"""Module M3 de MASTARA AI : vérification des dossiers citoyens."""
from .models import CitizenProfile, UploadedDocument, VerificationResult
from .service import verify_dossier

__all__ = ["CitizenProfile", "UploadedDocument", "VerificationResult", "verify_dossier",
           "render_m3_page"]


def render_m3_page(**kwargs):
    """Affiche M3 dans une application Streamlit (import différé de l'interface)."""
    from .ui import render_m3_page as render
    return render(**kwargs)
