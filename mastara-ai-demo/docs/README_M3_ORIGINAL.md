# MASTARA AI, module M3

Application d'aide à la préparation des dossiers administratifs marocains. Elle indique les pièces à
fournir selon la situation de chacun, contrôle les documents déposés et explique ce qui manque avant le
déplacement.

> Prototype universitaire, sans affiliation avec une administration. Il ne délivre aucun document
> officiel. Utilisez uniquement des documents fictifs.

## Problématique

Un dossier refusé l'est souvent pour une pièce oubliée, périmée ou au mauvais nom. Les exigences sont
dispersées, dépendent de la situation de la personne et sont difficiles à lire pour qui parle surtout
arabe ou darija.

## Objectifs

- Trouver la bonne démarche, par recherche ou en décrivant son besoin avec ses mots.
- Obtenir une liste de pièces adaptée à sa situation.
- Vérifier les documents et comprendre chaque résultat.
- Ne jamais présenter comme certain ce qui ne l'est pas.

## Fonctionnalités

| Fonction | En local | En ligne |
|---|---|---|
| Catalogue de 26 fiches (20 d'Idarati.ma, 2 documentaires, 4 fictives) | Oui | Oui |
| Recherche, filtres, questionnaire dynamique | Oui | Oui |
| Assistant en français, arabe et darija | Oui | Oui |
| Compréhension par le sens (EmbeddingGemma 2) | Oui, avec Ollama | Non, remplacée par une comparaison de mots |
| Explication rédigée par un modèle (Qwen3 1.7B) | Oui, avec Ollama | Non |
| Lecture PDF, classification, extraction | Oui | Oui |
| OCR des images et scans | Oui, si Tesseract est installé | Oui, si `packages.txt` s'installe |
| Vérification croisée, alertes d'expiration, complétude | Oui | Oui |
| Diagnostic expliqué, rapports PDF et JSON | Oui | Oui |
| Mode démonstration, interface arabe | Oui | Oui |

L'application affiche elle-même ce qui n'est pas disponible. Aucune fonction d'IA n'est simulée.

## Lancement local

Prérequis : Python 3.11. Facultatifs : [Tesseract 5](https://github.com/tesseract-ocr/tesseract) pour
l'OCR, [Ollama](https://ollama.com) pour l'IA générative.

Sous Windows, depuis le dossier du projet :

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_local.ps1
```

Sous Linux ou macOS :

```sh
sh scripts/start_local.sh
```

Le script crée l'environnement au premier lancement. L'application s'ouvre sur `http://localhost:8501`
et n'est joignable que depuis ce poste. Équivalent manuel :

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost
```

Pour activer l'IA locale : `ollama pull embeddinggemma-2:270m` puis `ollama pull qwen3:1.7b`. Le premier
calcul des vecteurs prend environ une minute ; les règles répondent en attendant.

## Configuration

Aucune clé n'est nécessaire. Copiez `.env.example` en `.env` pour changer un réglage.

| Réglage | Valeurs | Effet |
|---|---|---|
| `MASTARA_MODE` | `auto`, `local`, `cloud` | `auto` détecte Streamlit Community Cloud |
| `MASTARA_CATALOGUE` | `complet`, `liens` | `liens` remplace les fiches par des liens officiels |
| `MASTARA_LLM` | `1`, `0` | Désactive l'IA locale |
| `MASTARA_LLM_MODEL` | `qwen3:1.7b`, `lfm3:1.7b` | Modèle génératif |
| `MASTARA_M3_OCR` | `1`, `0` | Désactive l'OCR (variable d'environnement) |

Pour essayer le mode en ligne sur votre poste :

```powershell
$env:MASTARA_MODE = "cloud"; .\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost
```

## Déploiement en ligne

Voir [DEPLOYMENT.md](DEPLOYMENT.md) : dépôt GitHub privé, application privée, invitations par e-mail.

## Architecture

```text
app.py                     point d'entrée unique
modules/m3_verification/   moteur, interface (views/), IA (ai/), logos (assets/)
modules/m3_ocr/            lecture des images avec Tesseract
shared/                    modèles communs à M1, M2 et M3
data/catalog_complet/      26 fiches, sources et métadonnées
data/catalog_liens/        variante : liens vers les fiches officielles
data/demo/                 exemples fictifs
data/fonts, ocr_models/    police DejaVu et modèles de lecture, avec leurs licences
tests/unit/                tests automatiques
tests/ai_evaluation/       mesures avec les vrais modèles
docs/                      architecture, tests, compatibilité, droits
scripts/                   lancement local et contrôle avant publication
```

Le moteur (`verify_dossier`) ne dépend pas de Streamlit. Les diagrammes, l'architecture de l'IA et le RAG
sont décrits dans [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Technologies : Python 3.11, Streamlit, Pydantic, PyMuPDF, Tesseract, ReportLab, Ollama.

## Sources des procédures

20 fiches ont été relevées sur [Idarati.ma](https://idarati.ma) le 19/12/2026. Chaque fiche affiche son
lien, sa date de consultation et la mention « en cours de validation ». Les conditions de réutilisation
sont dans [docs/DROITS_ET_SOURCES.md](docs/DROITS_ET_SOURCES.md), à lire avant toute diffusion.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/unit -q
.\.venv\Scripts\python.exe scripts/check_release.py
```

Résultats : [docs/RAPPORT_TESTS.md](docs/RAPPORT_TESTS.md). Sous Linux, les tests s'exécutent avec GitHub
Actions (`.github/workflows/tests.yml`).

## Intégration avec M1 et M2

**M1 (extraction).** Déposez la sortie dans `data/processed/procedures.json`, ou passez un objet
`shared.models.Procedure` à `verify_dossier`. Quand une condition ne cite pas la pièce concernée, M3
l'affiche comme point à clarifier.

**M2 et application commune.**

```python
from modules.m3_verification import render_m3_page, verify_dossier

render_m3_page(embedded=True)   # dans une page Streamlit, après st.set_page_config

resultat = verify_dossier(procedure, {"nationalite": "marocaine"},
                          [{"filename": "cin.pdf", "content": octets}])
resultat.model_dump(mode="json")
```

Les clés de session commencent toutes par `m3_`. Pour fournir une fiche au format commun :
`modules.m3_verification.adapters.to_shared_procedure(procedure)`.

## Limites

- Les fiches ne remplacent pas la page officielle et ne sont pas mises à jour automatiquement.
- L'authenticité (signature, cachet, falsification) n'est pas vérifiée.
- L'OCR demande des images nettes et droites. Un mot douteux rend la pièce « non vérifiable ».
- Une pièce par fichier. Le rapport PDF est en français.
- Les traductions arabes et la darija doivent être relues par un locuteur natif.
- Les tests portent sur des documents synthétiques.

## Équipe et licences

Projet universitaire : Salma (M1, extraction), Hasnae (M2), Aya (M3, vérification). Le développement de M3
a été assisté par des outils d'IA.

Les composants tiers et leurs licences sont dans [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). PyMuPDF
est sous licence AGPL 3.0 : le code source doit pouvoir être remis aux utilisateurs de l'application.
