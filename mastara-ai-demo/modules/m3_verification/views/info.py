"""Pages d'information : aide, à propos, confidentialité, sources, limites."""
from __future__ import annotations

from collections import Counter
from html import escape

import streamlit as st

from .. import presentation as show
from .. import state
from ..catalog import Catalog
from ..components import page_title
from ..engine import format_names, max_megabytes, reads_images
from ..i18n import t
from ..settings import is_cloud

PAGES = {"about": "À propos", "help": "Aide", "privacy": "Confidentialité",
         "sources": "Sources des procédures", "limits": "Limites du diagnostic"}


def _contents(page: str) -> list[tuple[str, str]]:
    if is_cloud() and page in ("about", "privacy"):
        return _online(page)
    return {
        "help": [
            (t("Par où commencer ?"),
             t("Choisissez une démarche, répondez aux questions, puis déposez vos documents. Vous "
               "pouvez revenir en arrière à tout moment sans perdre vos réponses.")),
            (t("Quels fichiers puis-je déposer ?"),
             t("Formats acceptés : {formats}. {size} Mo au maximum par fichier, une pièce par "
               "fichier.", formats=format_names(), size=max_megabytes())),
            (t("Mon document n'est pas reconnu"),
             t("Choisissez vous-même la pièce correspondante sous le fichier. Si son contenu ne "
               "confirme pas votre choix, elle reste non vérifiable.")),
            (t("Que signifie « non vérifiable » ?"),
             t("L'application n'a pas pu lire ou confirmer une information, par exemple une date "
               "d'expiration. Contrôlez la pièce vous-même.")),
            (t("Je ne connais pas la réponse à une question"),
             t("Choisissez « Je ne sais pas ». Les pièces concernées resteront à clarifier."))],
        "about": [
            (t("Un prototype académique"),
             t("MASTARA AI est un projet d'innovation universitaire. Il n'a aucune affiliation avec "
               "une administration et ne délivre aucun document officiel.")),
            (t("Son but"),
             t("Aider chacun à comprendre les pièces demandées et à repérer les oublis avant de se "
               "déplacer.")),
            (t("Comment il décide"),
             t("Par des règles explicites et vérifiables : mots présents dans le document, dates, "
               "identité et conditions de la procédure. Chaque motif est affiché.")),
            (t("Le rôle de l'IA"),
             t("Un modèle installé sur cet ordinateur comprend vos questions et rédige des réponses à "
               "partir du catalogue. Il ne décide jamais du résultat d'une pièce."))],
        "privacy": [
            (t("Traitement local"),
             t("Vos documents sont lus en mémoire sur l'ordinateur qui exécute l'application. Ils ne "
               "sont envoyés à aucun service externe.")),
            (t("Aucune conservation"),
             t("L'application n'enregistre ni vos fichiers, ni vos réponses, ni vos résultats. Ils "
               "disparaissent quand vous fermez ou actualisez la page.")),
            (t("Vos téléchargements"),
             t("Le rapport PDF et l'export JSON contiennent des informations sur votre dossier. Ils "
               "restent là où vous les enregistrez."))],
        "limits": [
            (t("Une aide, pas une décision"),
             t("Seule l'administration compétente décide si un dossier est recevable.")),
            (t("Des fiches à confirmer"),
             t("La plupart des procédures sont en cours de validation. Les traductions françaises "
               "d'Idarati sont indicatives.")),
            (t("Ce qui n'est pas contrôlé"),
             t("L'authenticité, les signatures, les cachets et la ressemblance des photos ne sont pas "
               "vérifiés.")),
            (t("Les documents numérisés"),
             t("Un scan ou une photo sans texte ne peut pas être lu par la version actuelle.")
             if not reads_images() else
             t("La reconnaissance optique fonctionne sur les images nettes et droites. Elle peut se "
               "tromper : vérifiez les informations lues."))],
    }.get(page, [])


def _online(page: str) -> list[tuple[str, str]]:
    """Version en ligne : les phrases vraies sur un poste personnel ne le sont plus ici."""
    if page == "privacy":
        return [
            (t("Une version réservée aux tests"),
             t("Utilisez uniquement des documents fictifs. Ne déposez aucun document personnel réel.")),
            (t("Où vos fichiers sont lus"),
             t("En mémoire, sur un serveur de Streamlit Community Cloud situé aux États-Unis. "
               "L'application ne les enregistre pas et ne les transmet à aucun autre service.")),
            (t("Ce que voit l'hébergeur"),
             t("Streamlit connaît l'adresse électronique des personnes invitées et mesure la "
               "fréquentation de l'application.")),
            (t("Séparation des utilisateurs"),
             t("Chaque session est indépendante : vos réponses et fichiers ne sont pas visibles des "
               "autres testeurs."))]
    return [
        (t("Un prototype académique"),
         t("MASTARA AI est un projet d'innovation universitaire. Il n'a aucune affiliation avec "
           "une administration et ne délivre aucun document officiel.")),
        (t("Comment il décide"),
         t("Par des règles explicites et vérifiables : mots présents dans le document, dates, "
           "identité et conditions de la procédure. Chaque motif est affiché.")),
        (t("Le rôle de l'IA en ligne"),
         t("Cette version n'exécute aucun modèle génératif. L'assistant reconnaît vos demandes avec des "
           "règles et une comparaison de mots, en français, en arabe et en darija.")),
        (t("Code source"),
         t("Il est disponible sur simple demande auprès de l'équipe du projet, avec les licences des "
           "composants utilisés."))]


def render(page: str, catalog: Catalog) -> None:
    page_title(t(PAGES[page]))
    html = "".join(f"<h3>{escape(title)}</h3><p>{escape(text)}</p>"
                   for title, text in _contents(page))
    if html:
        st.html(f'<div class="m3-prose">{html}</div>')
    if page == "sources":
        _sources(catalog)
    if page == "privacy":
        st.button(t("Effacer mes données maintenant"), key="m3_erase", icon=":material/delete:",
                  on_click=state.erase_session)
    st.write("")
    with st.container(horizontal=True):
        st.button(t("Vérifier mon dossier"), key="m3_info_start", type="primary",
                  on_click=state.resume)
        st.button(t("Retour à l'accueil"), key="m3_info_home", on_click=state.go,
                  args=(state.HOME,))


def _sources(catalog: Catalog) -> None:
    pool = [p for p in catalog.procedures if p.origin != "demo"] or catalog.procedures
    counts = Counter(show.kind(p) for p in pool)
    text = t("Le catalogue contient {n} liens vers des fiches officielles. Leur contenu n'est pas "
             "reproduit, car il est protégé.", n=len(pool)) if catalog.references_only else t(
        "Le catalogue contient {n} fiches. Les textes administratifs sont repris tels quels, sans "
        "compléter les informations absentes.", n=len(pool))
    st.html('<div class="m3-prose"><p>' + escape(text) + "</p><ul>" + "".join(
        f"<li><b>{escape(t(label))}</b> : {counts[key]}</li>" for key, label in show.KINDS.items() if counts[key]
        if counts[key] or key == "fictional")
        + "</ul></div>")
    linked = [p for p in pool if (p.source_url or "").startswith("http")]
    if linked:
        st.subheader(t("Pages consultées"), anchor=False)
        st.html("<ul>" + "".join(
            f'<li><a href="{escape(p.source_url)}" target="_blank" rel="noopener noreferrer" dir="auto">'
            f"{escape(show.display_name(p))}</a></li>" for p in linked) + "</ul>")
    if catalog.path:
        st.caption(t("Fichier de catalogue : {name}", name=catalog.path.name))
