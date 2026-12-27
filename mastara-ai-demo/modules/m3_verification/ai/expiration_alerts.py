"""Alertes d'expiration : calcul exact des jours restants, sans modifier les statuts.

Seuils configurables : MASTARA_M3_ALERTE_IMMINENTE (7) et MASTARA_M3_ALERTE_PROCHE (30).
"""
from __future__ import annotations

import os
from datetime import date
from typing import Optional

from ..models import ExpirationAlert

LEVEL_LABELS = {
    "expired": "Expiré",
    "imminent": "Expiration imminente",
    "soon": "Expire bientôt",
    "valid": "Encore valide",
    "unknown": "Date inconnue",
    "not_applicable": "Ancien titre",
}
URGENT = ("expired", "imminent", "soon", "unknown")


def _threshold(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, default)))
    except ValueError:
        return default


def thresholds() -> tuple[int, int]:
    """(imminente, proche), remis dans l'ordre si la configuration les inverse."""
    low = _threshold("MASTARA_M3_ALERTE_IMMINENTE", 7)
    return low, max(low, _threshold("MASTARA_M3_ALERTE_PROCHE", 30))


def level_for(days_left: int) -> str:
    imminent, soon = thresholds()
    if days_left < 0:
        return "expired"
    if days_left <= imminent:
        return "imminent"
    return "soon" if days_left <= soon else "valid"


def build_alert(name: str, filename: str, expiry: Optional[date], today: date,
                needs_expiry: bool, old_title: bool = False,
                confirmed: bool = True) -> Optional[ExpirationAlert]:
    """Alerte d'une pièce ; None si elle n'a pas de date d'expiration à surveiller."""
    def alert(level: str, message: str, days: Optional[int] = None) -> ExpirationAlert:
        if not confirmed and expiry:
            message += " Cette date a été corrigée ou proposée : vérifiez-la sur le document."
        return ExpirationAlert(document_name=name, filename=filename, level=level, message=message,
                               expiry_date=expiry, days_left=days, confirmed=confirmed)

    if old_title:
        return alert("not_applicable", f"« {name} » : un ancien titre est demandé, son expiration "
                                       "n'est pas un obstacle.")
    if expiry is None:
        if not needs_expiry:
            return None
        return alert("unknown", f"« {name} » : la date d'expiration n'a pas pu être lue. "
                                "Contrôlez-la sur le document.")
    days = (expiry - today).days
    level, shown = level_for(days), expiry.strftime("%d/%m/%Y")
    if level == "expired":
        ago = -days
        return alert(level, f"« {name} » a expiré le {shown}, il y a {ago} jour"
                            f"{'s' if ago > 1 else ''}.", days)
    when = "aujourd'hui" if days == 0 else "demain" if days == 1 else f"dans {days} jours"
    text = f"« {name} » expire {when} (le {shown})."
    if level != "valid":
        text += (" Vérifiez si un renouvellement est nécessaire avant votre démarche : la pièce "
                 "reste valable d'ici là.")
    return alert(level, text, days)
