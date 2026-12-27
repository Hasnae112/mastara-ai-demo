"""Système de design de MASTARA AI : jetons, composants, adaptations Streamlit.

Police : Source Sans, livrée avec Streamlit donc disponible hors connexion ; Segoe UI ou
Tahoma prennent le relais pour l'arabe.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from .assets import svg_data_uri

TOKENS = """
:root {
  --c-primary: #006B54; --c-primary-dark: #004D40; --c-primary-soft: #E4F0EC;
  --c-navy: #102A43; --c-text: #243B53; --c-muted: #475569;
  --c-bg: #F8FAF9; --c-surface: #FFFFFF; --c-line: #D9E2E0;
  --c-gold: #B58A42; --c-gold-soft: #FBF6EC; --c-gold-text: #6F5220;
  --c-success: #16794B; --c-success-soft: #E6F4EC;
  --c-warning: #A15C00; --c-warning-soft: #FDF2E1;
  --c-error: #B4233A; --c-error-soft: #FCEBEE;
  --c-review: #4B4F9E; --c-review-soft: #EEEEFA;
  --s-1: .25rem; --s-2: .5rem; --s-3: .75rem; --s-4: 1rem; --s-5: 1.5rem; --s-6: 2rem; --s-7: 3rem;
  --t-xs: .84rem; --t-sm: .93rem; --t-md: 1.03rem; --t-lg: 1.2rem; --t-xl: 1.55rem; --t-2xl: 2rem;
  --r-sm: 6px; --r-md: 10px; --shadow: 0 1px 2px rgba(16,42,67,.05), 0 4px 14px rgba(16,42,67,.05);
  --font: "Source Sans", "Source Sans 3", "Segoe UI", Tahoma, system-ui, sans-serif;
}
"""

BASE = """
.stApp { background: var(--c-bg); color: var(--c-text); font-family: var(--font); }
.stApp .block-container { max-width: 1180px; padding: 0 1.5rem; overflow: visible; }
.stApp [data-testid="stMain"] { overflow-x: clip; }
.stApp h1, .stApp h2, .stApp h3 { color: var(--c-navy); letter-spacing: -.012em; padding: 0;
  text-wrap: balance; font-family: var(--font); }
.stApp h2 { font-size: var(--t-2xl); font-weight: 700; line-height: 1.2; }
.m3-sub { margin: .15rem 0 0; color: var(--c-muted); font-size: 1.06rem; }
.m3-page-title h1 { font-size: var(--t-2xl); font-weight: 700; line-height: 1.2; margin: .3rem 0 0; }
.m3-page-title { margin-bottom: .5rem; }
.stApp h3 { font-size: var(--t-lg); font-weight: 650; line-height: 1.35; }
.stApp [data-testid="stHeading"] h3 { padding-bottom: .3rem; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {
  color: var(--c-muted); opacity: 1; font-size: var(--t-sm); }
.stApp p { line-height: 1.55; }

/* Boutons et focus */
.stApp button[data-testid^="stBaseButton"] { border-radius: var(--r-sm); min-height: 2.85rem;
  transition: background-color .12s, border-color .12s; }
.stApp button[data-testid^="stBaseButton"] p { font-weight: 600; font-size: 1rem; }
.stApp button[data-testid="stBaseButton-primary"]:hover { background: var(--c-primary-dark);
  border-color: var(--c-primary-dark); }
.stApp button[data-testid="stBaseButton-secondary"] { background: #fff; border-color: #B8C7C3;
  color: var(--c-navy); }
.stApp button[data-testid="stBaseButton-secondary"]:hover { border-color: var(--c-primary);
  color: var(--c-primary-dark); background: var(--c-primary-soft); }
.stApp button[data-testid="stBaseButton-tertiary"] { color: var(--c-primary-dark); }
.stApp [data-testid="stPopover"] button { min-height: 2.85rem; border-radius: var(--r-sm); border-color: #B8C7C3; }
.stApp [data-testid="stPopover"] button p { font-weight: 600; font-size: 1rem; }
.stApp button:focus-visible, .stApp a:focus-visible, .stApp summary:focus-visible,
.stApp label:has(input:focus-visible) { outline: 3px solid #E0B458 !important; outline-offset: 2px;
  box-shadow: none !important; }

/* Surfaces */
[class*="st-key-m3_card"] { background: var(--c-surface); border-color: var(--c-line) !important;
  border-radius: var(--r-md) !important; padding: var(--s-5) !important; }
[class*="st-key-m3_demo_zone"] { background: var(--c-gold-soft); border: 1px solid #E5D3AE !important;
  border-radius: var(--r-md) !important; padding: var(--s-5) !important; }
[data-testid="stExpander"] details { background: #fff; border-color: var(--c-line);
  border-radius: var(--r-md); }

/* Bandes pleine largeur : en-tête, accueil, pied de page */
.st-key-m3_top, .st-key-m3_hero, .st-key-m3_footer { position: relative; isolation: isolate; }
.st-key-m3_top::before, .st-key-m3_hero::before, .st-key-m3_footer::before { content: "";
  position: absolute; inset: 0 -100vw; z-index: -1; }
.st-key-m3_top::before { background: #fff; border-bottom: 1px solid var(--c-line); }
.st-key-m3_top { padding: .7rem 0; margin-bottom: .35rem; }
.st-key-m3_hero::before { background: #fff; inset: -2.4rem -100vw 0; }
.st-key-m3_hero { padding: 2.2rem 0 2.6rem; }
.st-key-m3_footer::before { background: var(--c-navy); }
.st-key-m3_footer { padding: 2.2rem 0 1.8rem; margin-top: 3.5rem; color: #C8D6E2; }

/* En-tête */
.m3-brand { display: flex; align-items: center; }
.m3-brand img { height: 44px; display: block; }
.st-key-m3_nav { flex-wrap: wrap; justify-content: flex-end; gap: .15rem !important; }
.st-key-m3_nav button { min-height: 2.6rem !important; padding: 0 .85rem; border-radius: 0;
  border-bottom: 3px solid transparent; }
.st-key-m3_nav button p { color: var(--c-navy); }
.st-key-m3_nav button:hover { border-bottom-color: #B7D3CA; }
.st-key-m3_nav .st-key-m3_lang_toggle button { border: 1px solid #B8C7C3; border-radius: var(--r-sm); }

/* Étapes */
.stApp ol.m3-steps { display: flex; list-style: none; gap: .5rem; padding: 0; margin: .9rem 0 .4rem; }
.stApp .m3-steps li { flex: 1; margin: 0; padding: .6rem 0 0; border-top: 4px solid #D3DEDB;
  color: var(--c-muted); font-size: var(--t-sm); display: flex; gap: .4rem; align-items: center; }
.stApp .m3-steps li.done { border-color: var(--c-primary); color: var(--c-primary-dark); }
.stApp .m3-steps li.now { border-color: var(--c-gold); color: var(--c-navy); font-weight: 700; }

/* Messages */
.m3-notice { display: flex; gap: .65rem; align-items: flex-start; border-radius: var(--r-sm);
  padding: .7rem .95rem; font-size: var(--t-sm); line-height: 1.5; background: var(--c-primary-soft);
  color: #0B4438; }
.m3-notice .m3-i { margin-top: .15rem; }
.m3-notice.demo { background: var(--c-gold-soft); color: var(--c-gold-text); box-shadow: inset 0 0 0 1px #E5D3AE; }
.m3-notice.warning { background: var(--c-warning-soft); color: #6E3F00; }
.m3-notice.error { background: var(--c-error-soft); color: #8A1729; }

/* Étiquettes */
.m3-tag { display: inline-flex; align-items: center; gap: .3rem; font-size: var(--t-xs);
  font-weight: 650; border-radius: 5px; padding: .14rem .5rem; background: #ECF1F4; color: #33475B;
  max-width: 100%; }
.m3-tag.valid { background: var(--c-success-soft); color: #0E5A37; }
.m3-tag.missing { background: var(--c-error-soft); color: #98192E; }
.m3-tag.expired { background: var(--c-warning-soft); color: #7D4700; }
.m3-tag.inconsistent, .m3-tag.unverifiable { background: var(--c-review-soft); color: #3B3F87; }
.m3-tag.idarati { background: var(--c-primary-soft); color: var(--c-primary-dark); }
.m3-tag.fictional { background: var(--c-gold-soft); color: var(--c-gold-text); }
.m3-tags { display: flex; flex-wrap: wrap; gap: .4rem; }
"""

COMPONENTS = """
/* Accueil */
.m3-hero h1 { font-size: clamp(2rem, 4.4vw, 3.05rem); line-height: 1.1; font-weight: 700; margin: 0 0 1rem; }
.m3-hero p { font-size: 1.2rem; line-height: 1.55; color: var(--c-muted); margin: 0; max-width: 34em; }
.m3-art img { width: 100%; max-width: 440px; display: block; margin: 0 auto; }
.m3-motif { height: 20px; background: url("__MOTIF__") center / 40px 20px round; opacity: .55; }
.m3-section { margin: 1.4rem 0 .2rem; }
.m3-section h2 { font-size: var(--t-xl); margin: 0 0 .3rem; }
.m3-section p { color: var(--c-muted); margin: 0; max-width: 46em; }
.stApp ol.m3-how { list-style: none; padding: 0; margin: .4rem 0 0; display: grid;
  grid-template-columns: repeat(4, 1fr); gap: 1.6rem; counter-reset: n; }
.stApp .m3-how li { margin: 0; padding: 0; counter-increment: n; position: relative; }
.m3-how li::before { content: counter(n); display: grid; place-items: center; width: 2.4rem; height: 2.4rem;
  border-radius: 50%; background: var(--c-primary); color: #fff; font-weight: 700; font-size: 1.1rem;
  margin-bottom: .8rem; }
.m3-how li:not(:last-child)::after { content: ""; position: absolute; top: 1.2rem; height: 2px;
  inset-inline: 3.1rem -.9rem; background: #C9DBD5; }
.m3-how b { display: block; color: var(--c-navy); font-size: 1.1rem; margin-bottom: .25rem; }
.m3-how span { color: var(--c-muted); line-height: 1.5; }
.m3-trust { display: grid; grid-template-columns: 1fr 1fr; gap: 1.3rem 2.2rem; margin-top: .5rem; }
.m3-trust div { display: flex; gap: .85rem; line-height: 1.5; color: var(--c-muted); }
.m3-trust .m3-i { color: var(--c-primary); margin-top: .1rem; }
.m3-trust b { display: block; color: var(--c-navy); font-size: 1.05rem; }

/* Démarches */
.m3-proc { display: flex; flex-direction: column; gap: .55rem; }
.m3-proc h3 { margin: 0; font-size: 1.16rem; display: -webkit-box; -webkit-line-clamp: 3;
  -webkit-box-orient: vertical; overflow: hidden; }
.m3-proc .sub { color: var(--c-muted); font-size: var(--t-sm); line-height: 1.45; margin: 0;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.m3-proc .desc { margin: 0; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 2;
  -webkit-box-orient: vertical; overflow: hidden; }
.m3-proc .meta { font-size: var(--t-sm); color: var(--c-muted); display: flex; gap: .4rem; align-items: center; }
.m3-title h1 { font-size: var(--t-2xl); margin: 0 0 .5rem; line-height: 1.22; }
.m3-title .sub { color: var(--c-muted); margin: 0 0 .8rem; }
.stApp dl.m3-facts { margin: 0; padding: 0; display: grid; gap: .9rem; }
.stApp .m3-facts dt, .stApp .m3-facts dd { margin: 0; padding: 0; }
.m3-facts dt { color: var(--c-muted); font-size: var(--t-sm); font-weight: 400; }
.m3-facts dd { margin: 0; color: var(--c-navy); font-weight: 600; line-height: 1.45; overflow-wrap: anywhere; }
.m3-facts dd.none { color: var(--c-muted); font-weight: 400; }

/* Listes de pièces */
.stApp ul.m3-list { list-style: none; margin: 0; padding: 0; }
.stApp .m3-list li { display: flex; gap: .7rem; margin: 0; padding: .75rem 0;
  border-bottom: 1px solid var(--c-line); line-height: 1.45; font-size: 1rem; }
.stApp .m3-list li:last-child { border-bottom: 0; padding-bottom: .1rem; }
.stApp .m3-list li:first-child { padding-top: .2rem; }
.m3-list li > span:last-child { min-width: 0; overflow-wrap: anywhere; }
.m3-list .m3-i { margin-top: .12rem; color: var(--c-primary); }
.m3-list li.ask .m3-i { color: var(--c-warning); }
.m3-list li.wait .m3-i { color: #8A9BA8; }
.m3-list b { color: var(--c-navy); font-weight: 600; }
.m3-list small { display: block; color: var(--c-muted); font-size: var(--t-sm); margin-top: .1rem; }

.stApp .m3-group + .m3-group { margin-top: 1.3rem; }
.stApp .m3-group h4, .stApp .m3-unconfirmed h4 { font-size: 1rem; font-weight: 700; color: var(--c-navy);
  margin: 0; padding: 0; line-height: 1.4; }
.m3-group h4 span { display: inline-block; min-width: 1.5rem; text-align: center; font-size: var(--t-xs);
  font-weight: 650; background: #ECF1F4; color: #33475B; border-radius: 5px; padding: 0 .4rem;
  margin-inline-start: .2rem; }
.m3-group > p { margin: .1rem 0 .3rem; color: var(--c-muted); font-size: var(--t-sm); }
.stApp .m3-group .m3-list li { padding: .6rem 0; }
.m3-unconfirmed .m3-lead { margin: 0 0 1rem; line-height: 1.55; }
.stApp .m3-unconfirmed h4 { margin-top: 1rem; }
.stApp .m3-unconfirmed ul { list-style: none; margin: .2rem 0 0; padding: 0; }
.stApp .m3-unconfirmed li { margin: 0; padding: .55rem 0; border-bottom: 1px solid var(--c-line); line-height: 1.45;
  overflow-wrap: anywhere; }
.m3-unconfirmed li b { font-weight: 600; color: var(--c-navy); }
.m3-unconfirmed li small { display: block; color: var(--c-muted); font-size: var(--t-sm); margin-top: .15rem; }
.m3-unconfirmed summary { cursor: pointer; list-style: none; display: flex; gap: .5rem;
  justify-content: space-between; align-items: baseline; }
.m3-unconfirmed summary::-webkit-details-marker { display: none; }
.m3-unconfirmed summary::after { content: "+"; font-weight: 700; color: var(--c-primary); flex: none;
  font-size: 1.15rem; line-height: 1; }
.m3-unconfirmed details[open] summary::after { content: "–"; }
.m3-unconfirmed summary:hover b { color: var(--c-primary-dark); text-decoration: underline;
  text-underline-offset: 3px; }
.m3-unconfirmed li i { font-style: normal; font-weight: 650; }
.m3-unconfirmed .m3-legend { color: var(--c-muted); font-size: var(--t-sm); margin: .8rem 0 .2rem; }

/* Questionnaire */
.m3-q { margin-bottom: .2rem; }
.m3-q .count { color: var(--c-primary-dark); font-weight: 650; font-size: var(--t-sm); }
.stApp .m3-q h2 { text-wrap: pretty; font-size: 1.45rem; margin: .25rem 0 .55rem; }
.m3-q p { color: var(--c-muted); margin: 0; }
.m3-dots { display: flex; gap: .35rem; margin: .1rem 0 1rem; }
.m3-dots i { height: 5px; flex: 1; border-radius: 3px; background: #D3DEDB; }
.m3-dots i.on { background: var(--c-primary); }
[class*="st-key-m3_q_"], [class*="st-key-m3_q_"] .stRadio { width: 100% !important; }
[class*="st-key-m3_q_"] [role="radiogroup"] { gap: .6rem !important; width: 100%; }
[class*="st-key-m3_q_"] [role="radiogroup"] > div { width: 100%; }
[class*="st-key-m3_q_"] [data-testid="stRadioOption"] { border: 1.5px solid #C5D2CE;
  border-radius: var(--r-sm); padding: .85rem 1rem; margin: 0; width: 100%; background: #fff; cursor: pointer; }
[class*="st-key-m3_q_"] [data-testid="stRadioOption"]:hover { border-color: var(--c-primary); }
[class*="st-key-m3_q_"] [data-testid="stRadioOption"]:has(input:checked) { border-color: var(--c-primary);
  background: var(--c-primary-soft); box-shadow: inset 0 0 0 1px var(--c-primary); }
[class*="st-key-m3_q_"] [data-testid="stRadioOption"] p { font-size: 1.06rem; color: var(--c-navy); }
.m3-answer small { color: var(--c-muted); font-size: var(--t-sm); display: block; line-height: 1.4; }
.m3-answer b { color: var(--c-navy); font-size: 1.05rem; }

/* Dépôt */
[data-testid="stFileUploaderDropzone"] { background: #fff; border: 2px dashed #8DB5A8;
  border-radius: var(--r-md); padding: 1.7rem 1.4rem; }
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--c-primary); background: #FBFDFC; }
/* Streamlit n'offre pas de traduction pour les textes du composant de dépôt. */
[data-testid="stFileUploaderDropzone"] button p { font-size: 0 !important; }
[data-testid="stFileUploaderDropzone"] button p::after { content: "__BROWSE__"; font-size: 1rem; }
[data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0 !important; }
[data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "__FORMATS__";
  font-size: var(--t-sm); color: var(--c-muted); }
.m3-file { display: flex; gap: .8rem; align-items: flex-start; }
.m3-file > .m3-i { color: var(--c-navy); margin-top: .1rem; }
.m3-file b { color: var(--c-navy); overflow-wrap: anywhere; }
.m3-file small { display: block; color: var(--c-muted); font-size: var(--t-sm); margin-top: .3rem; line-height: 1.45; }
.m3-file .m3-tags { margin-top: .4rem; }
.m3-count { display: flex; align-items: baseline; gap: .5rem; color: var(--c-muted); margin-bottom: .3rem; }
.m3-count b { font-size: 1.7rem; color: var(--c-navy); font-variant-numeric: tabular-nums; }

/* Bilan */
.m3-score { display: grid; grid-template-columns: auto 1fr; gap: 2rem; align-items: center; }
.m3-donut { width: 156px; height: 156px; border-radius: 50%; display: grid; place-items: center; }
.m3-donut > span { width: 122px; height: 122px; border-radius: 50%; background: #fff; display: grid;
  place-items: center; align-content: center; color: var(--c-navy); font-weight: 700; font-size: 2.1rem; line-height: 1.1; }
.m3-donut small { font-size: var(--t-xs); font-weight: 400; color: var(--c-muted); }
.m3-score h2 { font-size: var(--t-xl); margin: 0 0 .35rem; }
.m3-score p { margin: 0; color: var(--c-muted); font-size: 1.06rem; }
.m3-stats { display: grid; grid-template-columns: repeat(4, 1fr); margin-top: 1.4rem;
  border-top: 1px solid var(--c-line); padding-top: 1.1rem; }
.m3-stats div { padding-inline: 1.1rem; border-inline-start: 1px solid var(--c-line); color: var(--c-muted);
  font-size: var(--t-sm); line-height: 1.35; }
.m3-stats div:first-child { border: 0; padding-inline-start: 0; }
.m3-stats b { display: flex; align-items: center; gap: .4rem; font-size: 1.8rem; color: var(--c-navy);
  font-variant-numeric: tabular-nums; }
.m3-stats .valid .m3-i { color: var(--c-success); } .m3-stats .missing .m3-i { color: var(--c-error); }
.m3-stats .expired .m3-i { color: var(--c-warning); } .m3-stats .unverifiable .m3-i { color: var(--c-review); }
.m3-todo h4 { font-size: 1rem; color: var(--c-navy); margin: 1rem 0 .1rem; padding: 0; display: flex; gap: .45rem; align-items: center; }
.m3-todo h4:first-child { margin-top: 0; }
.m3-todo .high .m3-i { color: var(--c-error); } .m3-todo .medium .m3-i { color: var(--c-warning); }
.m3-todo .low .m3-i { color: var(--c-primary); }
.m3-todo ol { margin: 0; padding-inline-start: 1.6rem; } .m3-todo li { margin: .35rem 0; line-height: 1.5; }
.stApp table.m3-table { width: 100%; border-collapse: collapse; font-size: 1rem; }
.stApp .m3-table th { text-align: start; color: var(--c-muted); font-size: var(--t-sm); font-weight: 600;
  padding: 0 .9rem .55rem 0; border: 0; border-bottom: 2px solid var(--c-line); }
.stApp .m3-table td { vertical-align: top; padding: .9rem .9rem .9rem 0; border: 0;
  border-bottom: 1px solid var(--c-line); line-height: 1.5; overflow-wrap: anywhere; }
.stApp .m3-table tr:last-child td { border-bottom: 0; padding-bottom: .1rem; }
.m3-table td:first-child { width: 29%; } .m3-table td:nth-child(2) { width: 8.6rem; }
.m3-table small { display: block; color: var(--c-muted); font-size: var(--t-sm); }
.m3-table .m3-tag { white-space: nowrap; }

/* Deux parcours */
[class*="st-key-m3_path_"][data-testid="stVerticalBlock"], .st-key-m3_path_manual, .st-key-m3_path_guided {
  background: #fff; border-radius: var(--r-md) !important; }
.st-key-m3_path_manual, .st-key-m3_path_guided { padding: 1.6rem !important; border-color: var(--c-line) !important;
  transition: border-color .12s, box-shadow .12s; }
.st-key-m3_path_manual:hover, .st-key-m3_path_guided:hover { border-color: #006655 !important; box-shadow: var(--shadow); }
.m3-path-icon { display: grid; place-items: center; width: 54px; height: 54px; border-radius: 12px;
  background: #E4F1E9; color: #006655; margin-bottom: .9rem; }
.st-key-m3_path_guided .m3-path-icon { background: #102B40; color: #fff; }
.m3-path h3 { font-size: 1.35rem; margin: 0 0 .4rem; } .m3-path p { margin: 0; color: var(--c-muted); font-size: 1.04rem; }

/* Conversation */
.st-key-m3_chat { background: #FAF8F2; border: 1px solid #E8E1D0; border-radius: 14px; padding: 1.3rem !important;
  gap: .8rem !important; }
.m3-msg { display: flex; gap: .7rem; align-items: flex-start; }
.m3-msg img { width: 38px; height: 38px; flex: none; }
.m3-bubble { max-width: min(44em, 86%); padding: .75rem 1rem; border-radius: 4px 14px 14px 14px; background: #fff;
  border: 1px solid #E8E1D0; color: #102B40; line-height: 1.6; overflow-wrap: anywhere; font-size: 1.03rem; }
.m3-bubble small { display: block; margin-top: .45rem; color: var(--c-muted); font-size: var(--t-xs); }
.m3-msg.me { justify-content: flex-end; }
.m3-msg.me .m3-bubble { background: #E4F1E9; border-color: #C7DFD2; border-radius: 14px 4px 14px 14px; }
.m3-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.m3-source { font-size: var(--t-sm); color: var(--c-muted); margin: 0; }
.m3-source a { color: #006655; } .m3-source .m3-i { vertical-align: -2px; }
[class*="st-key-m3_choices_"], .st-key-m3_chat_examples { flex-wrap: wrap; gap: .5rem !important; }
[class*="st-key-m3_choices_"] button, .st-key-m3_chat_examples button { border-radius: 999px; border-color: #BD9654; }
[class*="st-key-m3_card_chat_"], [class*="st-key-m3_choices_"], .st-key-m3_chat .m3-source { margin-inline-start: 2.9rem; }
.st-key-m3_chat [class*="st-key-m3_card_chat_"] .m3-source { margin-inline-start: 0; }
[class*="st-key-m3_card_chat_"] { width: auto !important; }

/* Alertes d'expiration */
.m3-alerts { display: grid; gap: .6rem; }
.m3-alert { display: grid; grid-template-columns: auto 1fr auto; gap: .8rem; align-items: center; padding: .7rem .9rem;
  border-radius: var(--r-sm); background: #F3F6F8; line-height: 1.45; }
.m3-alert > b { font-size: 1.1rem; color: var(--c-navy); white-space: nowrap; font-variant-numeric: tabular-nums; }
.m3-alert.expired { background: var(--c-error-soft); } .m3-alert.expired .m3-i { color: var(--c-error); }
.m3-alert.imminent, .m3-alert.soon { background: var(--c-warning-soft); }
.m3-alert.imminent .m3-i, .m3-alert.soon .m3-i { color: var(--c-warning); }
.m3-alert.valid { background: var(--c-success-soft); } .m3-alert.valid .m3-i { color: var(--c-success); }

/* Diagnostic */
.stApp dl.m3-why { margin: 0; padding: 0; display: grid; grid-template-columns: 12.5rem 1fr; gap: .55rem 1rem; }
.stApp .m3-why dt, .stApp .m3-why dd { margin: 0; padding: 0; line-height: 1.5; }
.m3-why dt { color: var(--c-muted); font-weight: 400; } .m3-why dd { color: var(--c-navy); overflow-wrap: anywhere; }
.m3-fields small { color: var(--c-muted); }

/* Pied de page et pages d'information */
.m3-foot img { height: 40px; } .m3-foot p { color: #C8D6E2; font-size: var(--t-sm); margin: .7rem 0 0; max-width: 40em; }
.st-key-m3_foot_links { gap: .1rem 1rem !important; flex-wrap: wrap; justify-content: flex-end; }
.st-key-m3_foot_links button { min-height: 2.2rem !important; padding: 0 .2rem; }
.stApp .st-key-m3_foot_links button p { color: #fff; font-weight: 500; text-decoration: underline;
  text-underline-offset: 4px; text-decoration-color: rgba(255,255,255,.4); }
.stApp .st-key-m3_foot_links button:hover p { text-decoration-color: #fff; }
.m3-prose { max-width: 46em; } .m3-prose h3 { margin: 1.5rem 0 .3rem; } .m3-prose p, .m3-prose li { line-height: 1.6; }
.m3-disclaimer { color: var(--c-muted); font-size: var(--t-sm); text-align: center; margin: .6rem auto 0; max-width: 52em; }

/* Icônes en masque CSS : st.html retire les balises <svg>, pas les styles. */
.m3-i { display: inline-block; flex: none; background: currentColor; -webkit-mask-size: contain;
  mask-size: contain; -webkit-mask-repeat: no-repeat; mask-repeat: no-repeat; }
"""

RESPONSIVE = """
@media (max-width: 900px) {
  .stApp ol.m3-how { grid-template-columns: 1fr 1fr; }
  .m3-how li::after { display: none; }
  .stApp .st-key-m3_top [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  .st-key-m3_nav, .st-key-m3_foot_links { justify-content: flex-start; }
}
@media (max-width: 640px) {
  .stApp .block-container { padding: 0 1rem; }
  .stApp h2, .m3-title h1, .m3-page-title h1 { font-size: 1.6rem; }
  .m3-brand img { height: 36px; }
  .st-key-m3_nav { flex-wrap: nowrap !important; justify-content: space-between; gap: 0 !important; }
  .st-key-m3_nav > div { flex: none; }
  .st-key-m3_nav button { padding: 0 .25rem; white-space: nowrap; }
  .st-key-m3_nav button p { font-size: .95rem !important; }
  .st-key-m3_nav .st-key-m3_lang_toggle { position: absolute; top: .75rem; inset-inline-end: 0; }
  .st-key-m3_nav .st-key-m3_lang_toggle button { padding: 0 .7rem; }
  .st-key-m3_hero { padding: 1.2rem 0 1.8rem; }
  .m3-hero p { font-size: 1.08rem; }
  .m3-art img { max-width: 270px; }
  .stApp ol.m3-how, .m3-trust { grid-template-columns: 1fr; gap: 1.2rem; }
  .stApp .m3-how li { display: grid; grid-template-columns: 2.4rem 1fr; column-gap: .9rem; }
  .m3-how li::before { grid-row: span 2; }
  .stApp .m3-steps li span { display: none; }
  .stApp .m3-steps li.now { flex: 2.6; } .stApp .m3-steps li.now span { display: inline; }
  [class*="st-key-m3_card"], [class*="st-key-m3_demo_zone"] { padding: 1.05rem !important; }
  .stApp dl.m3-why { grid-template-columns: 1fr; gap: .1rem; } .stApp .m3-why dd { margin-bottom: .6rem; }
  [class*="st-key-m3_card_chat_"], [class*="st-key-m3_choices_"], .st-key-m3_chat .m3-source { margin-inline-start: 0; }
  .st-key-m3_chat { padding: .8rem !important; } .m3-bubble { max-width: 100%; } .m3-msg.me .m3-bubble { max-width: 88%; }
  .m3-score { grid-template-columns: 1fr; justify-items: center; text-align: center; gap: 1rem; }
  .m3-stats { grid-template-columns: 1fr 1fr; gap: 1rem 0; }
  .m3-stats div:nth-child(3) { border: 0; padding-inline-start: 0; }
  .stApp .m3-table thead { display: none; }
  .stApp .m3-table tr { display: block; padding: .8rem 0; border-bottom: 1px solid var(--c-line); }
  .stApp .m3-table tr:last-child { border-bottom: 0; }
  .stApp .m3-table td, .stApp .m3-table td:first-child, .stApp .m3-table td:nth-child(2) { display: block;
    width: auto; border: 0; padding: .18rem 0; }
  .stApp .m3-table td[data-label]:not(:empty)::before { content: attr(data-label) " : "; color: var(--c-muted); font-size: var(--t-sm); }
}
@media (prefers-reduced-motion: reduce) { .stApp * { transition: none !important; } }
"""

RTL = """
.stApp .block-container, [data-baseweb="popover"] { direction: rtl; text-align: right; }
.stApp .block-container input, .stApp .block-container p, .stApp .block-container label { text-align: start; }
.stApp [data-testid="stHeading"], .stApp [data-testid="stHeading"] * { direction: rtl; text-align: right; }
.stApp [data-testid="stHeading"], .stApp [data-testid="stHeading"] > div { width: 100%; }
.m3-donut { direction: ltr; }
.m3-steps, .m3-table th, .m3-table td { text-align: right; }
.stApp .m3-table th, .stApp .m3-table td { padding-right: 0; padding-left: .9rem; }
.stApp [dir="auto"] { unicode-bidi: plaintext; }
.stApp h1, .stApp h2, .stApp h3 { letter-spacing: 0; line-height: 1.4; }
.stApp [data-testid="stIconMaterial"] { direction: ltr; }
"""

# Application autonome : la barre d'outils de Streamlit recouvrirait la navigation.
STANDALONE = '.stApp header[data-testid="stHeader"] { display: none; }'

_PATHS = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "cross": '<path d="M18 6 6 18M6 6l12 12"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.3 9.2a2.8 2.8 0 1 1 3.9 2.6'
            'c-.8.4-1.2 1-1.2 1.9M12 17h.01"/>',
    "alert": '<path d="M12 3 2 20h20L12 3ZM12 10v4M12 17h.01"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "file": '<path d="M14 2H6v20h12V6l-4-4ZM14 2v4h4M9 13h6M9 17h6"/>',
    "file-check": '<path d="M14 2H6v20h12V6l-4-4ZM14 2v4h4M9 14l2 2 4-4"/>',
    "circle": '<circle cx="12" cy="12" r="8" stroke-dasharray="3 3.3"/>',
    "computer": '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/>',
    "shield": '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3ZM8.5 12l2.5 2.5 4.5-5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>',
    "chat": '<path d="M4 5h16v11h-8l-5 4v-4H4ZM8.5 10.5l2.3 2.3 4.2-4.6"/>',
    "bell": '<path d="M6 10a6 6 0 0 1 12 0c0 5 2 6 2 6H4s2-1 2-6ZM10 20h4"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
}


def _icons() -> str:
    rules = []
    for name, paths in _PATHS.items():
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               'stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
               f"{paths}</svg>")
        url = f'url("data:image/svg+xml,{quote(svg)}")'
        rules.append(f".m3-i-{name} {{ -webkit-mask-image: {url}; mask-image: {url}; }}")
    return "\n".join(rules)


_ICONS = _icons()


def stylesheet(*, rtl: bool, standalone: bool, active_nav: str, browse: str, formats: str) -> str:
    components = (COMPONENTS.replace("__MOTIF__", svg_data_uri("motif.svg"))
                  .replace("__BROWSE__", browse).replace("__FORMATS__", formats))
    parts = [TOKENS, BASE, components, _ICONS, RESPONSIVE]
    if active_nav:
        parts.append(f".st-key-m3_nav_{active_nav} button {{ border-bottom-color: var(--c-primary) "
                     "!important; }")
    if rtl:
        parts.append(RTL)
    if standalone:
        parts.append(STANDALONE)
    # st.html supprime toute la feuille si elle contient un « < », même en commentaire.
    css = re.sub(r"/\*.*?\*/", "", "\n".join(parts), flags=re.S)
    assert "<" not in css
    return f"<style>{css}</style>"
