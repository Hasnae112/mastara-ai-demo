"""MASTARA AI, portail intégré : point d'entrée de l'application.

    streamlit run app.py
"""
import os
from pathlib import Path

import streamlit as st

# Même en présence de réglages hérités, ne jamais ouvrir la base des comptes du projet initial.
_root = Path(__file__).resolve().parent
_local = Path(os.environ.get("MASTARA_LOCAL_DIR", _root / "private"))
os.environ["MASTARA_DB"] = str(_local / "espaces_locaux.sqlite")
os.environ["MASTARA_DATA_DIR"] = str(_local / "donnees")
os.environ["MASTARA_MODE"] = "local"
os.environ.setdefault("MASTARA_CATALOGUE", "liens")  # dépôt public : aucune fiche reproduite

from modules.m3_verification.settings import is_cloud
from ui.app import render_platform

if is_cloud():
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # OCR : un seul cœur sur un serveur partagé

st.set_page_config(
    page_title="MASTARA AI", layout="wide",
    page_icon=str(Path(__file__).parent / "modules" / "m3_verification" / "assets" / "favicon.svg"),
    initial_sidebar_state="auto")
render_platform()
