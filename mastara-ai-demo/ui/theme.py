"""Habillage de la plateforme. S'ajoute à la feuille de style de M3, dont il réutilise les jetons."""
from __future__ import annotations

import re

CSS = """
:root { --c-bg: #F5F7F6; --c-line: #DCE4E1; --r-md: 12px; --c-primary-soft: #E6F1ED;
  --ui-side: #FFFFFF; --ui-side-ink: #33475B; --ui-side-head: #102A43; --ui-side-line: #E3EAE7;
  --ui-side-on: #E6F1ED; --ui-side-on-ink: #004D40; --ui-side-hover: #F3F7F5; }
.stApp .block-container { max-width: 1240px; padding: 2.6rem 2rem 4rem; }
.stApp header[data-testid="stHeader"] { background: transparent; }
.stApp [data-testid="stAppDeployButton"], .stApp [data-testid="stMainMenu"] { display: none; }

/* Barre latérale */
[data-testid="stSidebar"] { background: var(--ui-side); border-inline-end: 1px solid var(--ui-side-line); }
[data-testid="stSidebarHeader"] { height: 2.6rem; padding-bottom: 0; }
[data-testid="stSidebarUserContent"] { padding: 0 .9rem 1.2rem; }
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] { gap: .2rem; }
.ui-brand { padding: 0 .4rem 1.1rem; }
.ui-brand img { height: 38px; display: block; }
.ui-brand.word { color: #fff; font-weight: 700; font-size: 1.3rem; letter-spacing: -.01em; line-height: 38px; }
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] { width: 100%;
  justify-content: flex-start; min-height: 2.6rem; padding: 0 .7rem; border-radius: 8px;
  color: var(--ui-side-ink); }
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] > div { justify-content: flex-start; }
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] p { font-weight: 500; font-size: 1rem;
  color: inherit; }
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"]:hover { background: var(--ui-side-hover);
  color: var(--ui-side-head); }

.ui-side-user { font-size: .9rem; line-height: 1.4; color: var(--ui-side-ink); padding: .9rem .7rem .4rem;
  border-top: 1px solid var(--ui-side-line); margin-top: .9rem; }
.ui-side-user b { display: block; color: var(--ui-side-head); font-size: 1rem; overflow-wrap: anywhere; }

/* Connexion */
.ui-login { text-align: center; padding: 2.5rem 0 .8rem; }
.ui-login img { height: 46px; display: block; margin: 0 auto 1.6rem; }
.stApp .block-container .ui-login :is(h1, p) { text-align: center; }
.stApp .ui-login h1 { font-size: 1.75rem; line-height: 1.25; } .ui-login p { color: var(--c-muted); margin: .5rem 0 0; }

/* En-tête de page */
.ui-head { margin: 0 0 .6rem; }
.stApp .ui-head h1 { font-size: 1.95rem; font-weight: 700; line-height: 1.2; margin: 0; }
.ui-head p { margin: .35rem 0 0; color: var(--c-muted); font-size: 1.05rem; max-width: 46em; }
.stApp .ui-h2 { font-size: 1.2rem; font-weight: 650; color: var(--c-navy); margin: 1rem 0 0; padding: 0; }
.ui-h2-note { color: var(--c-muted); margin: .15rem 0 0; font-size: .97rem; max-width: 52em; }

/* Cartes */
[class*="st-key-ui_card"] { background: #fff; border-color: var(--c-line) !important;
  border-radius: var(--r-md) !important; padding: 1.3rem 1.4rem !important; }
.ui-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: .9rem; }
.ui-stat { background: #fff; border: 1px solid var(--c-line); border-radius: var(--r-md); padding: 1rem 1.15rem; }
.ui-stat .lab { color: var(--c-muted); font-size: .95rem; display: flex; gap: .45rem; align-items: center; }
.ui-stat .val { color: var(--c-navy); font-size: 2rem; font-weight: 700; line-height: 1.25;
  font-variant-numeric: tabular-nums; margin-top: .2rem; }
.ui-stat .val small { font-size: 1.05rem; font-weight: 500; color: var(--c-muted); }
.ui-stat .hint { color: var(--c-muted); font-size: .9rem; line-height: 1.4; }
.ui-stat .m3-i { color: var(--c-primary); }
.ui-stat.warn .m3-i { color: var(--c-warning); } .ui-stat.bad .m3-i { color: var(--c-error); }

/* Tableaux */
.stApp table.ui-table { width: 100%; border-collapse: collapse; font-size: .98rem; }
.stApp .ui-table th { text-align: start; color: var(--c-muted); font-size: .9rem; font-weight: 600; border: 0;
  border-bottom: 1px solid var(--c-line); padding: .1rem .8rem .55rem 0; }
.stApp .ui-table td { border: 0; border-bottom: 1px solid #E9EFEC; padding: .65rem .8rem .65rem 0;
  vertical-align: top; line-height: 1.45; overflow-wrap: anywhere; }
.stApp .ui-table tr:last-child td { border-bottom: 0; }
.stApp .ui-table .num { text-align: end; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ui-table .m3-tag { white-space: nowrap; }
.stApp button:disabled { opacity: .5; }
.ui-table small { color: var(--c-muted); display: block; }
.ui-scroll { overflow-x: auto; }

/* Jauges */
.ui-meters { display: grid; gap: .75rem; }
.ui-meter { display: grid; grid-template-columns: minmax(7rem, 12rem) 1fr 4.6rem; gap: .9rem; align-items: center;
  font-size: .97rem; }
.ui-meter .track { height: 10px; border-radius: 4px; background: #E6ECEA; overflow: hidden; }
.ui-meter .fill { height: 100%; background: #0B7A63; border-radius: 0 4px 4px 0; }
.ui-meter b { text-align: end; font-weight: 600; color: var(--c-navy); font-variant-numeric: tabular-nums; }

/* Dossiers */
.ui-file { display: grid; grid-template-columns: auto 1fr; gap: 1.1rem; align-items: center; }
.stApp .ui-file h3 { font-size: 1.1rem; margin: 0 0 .2rem; } .ui-file p { margin: 0; color: var(--c-muted); }
.ui-ring { width: 76px; height: 76px; border-radius: 50%; display: grid; place-items: center; }
.ui-ring span { width: 58px; height: 58px; border-radius: 50%; background: #fff; display: grid; place-items: center;
  font-weight: 700; color: var(--c-navy); font-size: 1.05rem; font-variant-numeric: tabular-nums; }
.ui-file .m3-tags { margin-top: .5rem; }

/* Boucles */
.ui-loop { display: flex; flex-wrap: wrap; align-items: stretch; gap: .5rem; margin: .4rem 0 .8rem; }
.ui-loop .step { border: 1px solid #EAB4BD; background: var(--c-error-soft); border-radius: 8px;
  padding: .55rem .8rem; max-width: 19rem; line-height: 1.4; }
.ui-loop .step b { color: var(--c-navy); display: block; } .ui-loop .step small { color: #5B3A42; }
.ui-loop .arrow { align-self: center; color: var(--c-error); font-weight: 700; font-size: 1.2rem; }

.ui-empty { text-align: center; padding: 1.6rem 1rem .6rem; }
.ui-empty .m3-i { color: var(--c-primary); }
.stApp .ui-empty h3 { margin: .6rem 0 .2rem; } .ui-empty p { color: var(--c-muted); margin: 0 auto; max-width: 34em; }
.ui-quote { border-radius: 8px; background: #F1F5F4; padding: .6rem .8rem; margin: .35rem 0; line-height: 1.5; }
.stApp dl.ui-kv { display: grid; grid-template-columns: 11rem 1fr; gap: .45rem 1rem; margin: 0; padding: 0; }
.stApp .ui-kv dt { color: var(--c-muted); font-weight: 400; margin: 0; padding: 0; }
.stApp .ui-kv dd { margin: 0; padding: 0; color: var(--c-navy); overflow-wrap: anywhere; }
.stApp [data-testid="stTabs"] button[role="tab"] p { font-size: 1rem; font-weight: 600; }

@media (max-width: 640px) {
  .stApp .block-container { padding: 3.2rem 1rem 3rem; }
  .ui-stats { grid-template-columns: 1fr 1fr; } .ui-stat .val { font-size: 1.6rem; }
  .ui-meter { grid-template-columns: 1fr 3.4rem; } .ui-meter .track { grid-column: 1 / -1; grid-row: 2; }
  .stApp dl.ui-kv { grid-template-columns: 1fr; gap: .1rem; } .stApp .ui-kv dd { margin-bottom: .5rem; }
}
"""

# Un fond sombre distingue d'un coup d'œil l'espace où l'on modifie le catalogue.
ADMIN = """
:root { --ui-side: #10283E; --ui-side-ink: #C9D6E2; --ui-side-head: #FFFFFF; --ui-side-line: #27425C;
  --ui-side-on: #23415C; --ui-side-on-ink: #FFFFFF; --ui-side-hover: #1A354F; }
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] * { color: #C9D6E2; }
"""

RTL = """
[data-testid="stAppViewContainer"] { flex-direction: row-reverse; }
.ui-ring span, .ui-table .num { direction: ltr; unicode-bidi: isolate; }
[data-testid="stSidebarUserContent"] { direction: rtl; text-align: right; }
.stApp .ui-table th, .stApp .ui-table td { text-align: right; padding-right: 0; padding-left: .8rem; }
"""


def stylesheet(page: str, admin: bool, rtl: bool) -> str:
    active = (f'[data-testid="stSidebar"] .st-key-ui_nav_{page} button[data-testid="stBaseButton-tertiary"] '
              "{ background: var(--ui-side-on); color: var(--ui-side-on-ink); } "
              f'[data-testid="stSidebar"] .st-key-ui_nav_{page} button p {{ font-weight: 650 !important; }}')
    css = "\n".join([CSS, ADMIN if admin else "", RTL if rtl else "", active])
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert "<" not in css  # st.html supprimerait toute la feuille
    return f"<style>{css}</style>"
