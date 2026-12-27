# 🧭 MASTARA AI

**Préparer et vérifier un dossier administratif au Maroc avant de le déposer.**

![Python](https://img.shields.io/badge/Python-3.11-blue) ![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B) ![Statut](https://img.shields.io/badge/statut-prototype%20universitaire-orange)

> ⚠️ **Version publique sans les données d'Idarati.ma.** Les mentions légales du portail interdisent de reproduire ses contenus sans autorisation écrite, que nous n'avons pas obtenue. Les fiches détaillées ont donc été retirées et remplacées par des liens vers les fiches officielles. La vérification complète d'un dossier sur ces procédures n'est pas disponible dans cette version. Quelques courts libellés peuvent subsister dans le code.

## Sommaire
- [La problématique](#la-problématique)
- [Fonctionnalités](#fonctionnalités)
- [Architecture](#architecture)
- [Technologies](#technologies)
- [Installation](#installation)
- [Première utilisation](#première-utilisation)
- [Configuration](#configuration)
- [Structure du projet](#structure-du-projet)
- [Tests](#tests)
- [Données et droits](#données-et-droits)
- [Limites](#limites)
- [Équipe](#équipe)

## La problématique
Quelles pièces faut-il fournir ? Sont-elles encore valides ? Que manque-t-il ? Ces questions sont souvent difficiles à résoudre avant de se présenter au guichet. MASTARA AI aide le citoyen à contrôler son dossier et l'administrateur à gérer les fiches de procédures.

## Fonctionnalités

_Fonctions du projet complet. Dans ce dépôt public, celles qui dépendent des fiches détaillées ne sont pas disponibles._

**Espace citoyen**
- Catalogue des procédures validées, avec recherche, filtres et source
- Questionnaire adapté à la situation
- Dépôt de PDF, JPG et PNG, avec lecture optique des scans
- Détection des pièces manquantes, expirées, incohérentes ou non vérifiables
- Taux de complétude, rapport PDF et export JSON
- Assistant en français, arabe et darija

**Espace administrateur**
- Correction, validation et publication des fiches
- Preuve d'origine ligne par ligne et historique
- Extraction de procédures (M1)
- Graphe des dépendances et détection d'anomalies (M2)
- Contrôle de qualité et export CSV (M3)

## Architecture

```mermaid
flowchart LR
    S[Sources administratives] --> M1[M1 : extraction]
    M1 --> V{Validation administrateur}
    V --> C[(Catalogue)]
    C --> M2[M2 : graphe et anomalies]
    C --> M3[M3 : vérification du dossier]
    D[Documents du citoyen] --> O[Lecture PDF / OCR] --> M3
    M3 --> R[Résultat et rapport PDF]
```

**Principe :** le statut d'une pièce est décidé par des règles, jamais par un modèle d'IA.

| Statut | Signification |
|---|---|
| `valid` | Tous les contrôles applicables sont satisfaits |
| `missing` | Aucun fichier ne correspond |
| `expired` | Date dépassée ou pièce trop ancienne |
| `inconsistent` | Identité ou dates contradictoires |
| `unverifiable` | Illisible, date non lue ou type non confirmé |

## Technologies

| Domaine | Outils |
|---|---|
| Langage | Python 3.11 |
| Interface | Streamlit |
| Modèles de données | Pydantic |
| Graphe | NetworkX, PyVis |
| Documents | PyMuPDF, Tesseract OCR, ReportLab |
| IA locale (facultative) | Ollama |
| Stockage | SQLite, JSON |
| Tests | pytest |

## Installation

**Prérequis :** Python 3.11 et une connexion Internet pour la première installation. Tesseract est nécessaire pour les documents scannés. Ollama est facultatif.

```bash
git clone https://github.com/Hasnae112/mastara-ai-demo.git
cd mastara-ai-demo
```

**Windows**

```powershell
.\LANCER_MASTARA.bat
```

**Linux / macOS**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Avec le lanceur Windows, l'application s'ouvre sur le port 8560 ou le prochain port libre. Avec `streamlit run`, utilisez l'adresse affichée dans le terminal.

## Première utilisation
Choisir un espace, puis parcourir le catalogue : chaque démarche renvoie à sa fiche officielle.

## Configuration
Copier `.env.example` en `.env` pour modifier un réglage.

| Variable | Rôle |
|---|---|
| `MASTARA_CATALOGUE` | `liens` dans ce dépôt public |
| `MASTARA_LLM` | `0` pour désactiver l'IA locale |
| `MASTARA_OLLAMA_URL` | Adresse locale d'Ollama |
| `MASTARA_LLM_MODEL` | Modèle génératif |
| `MASTARA_EMBED_MODEL` | Modèle d'embeddings |

## Structure du projet

```
app.py          point d'entrée
ui/             interface citoyen et administrateur
backend/        services, catalogue et analyse
modules/        M1 extraction, M2 analyse, M3 vérification, OCR
shared/         modèles de données communs
data/           catalogue, polices et modèles OCR
scripts/        lancement et contrôles
tests/          tests automatisés
docs/           architecture, sources et décisions
```

## Tests
Une partie des tests dépend des données retirées et ne passe pas dans cette version.

## Données et droits
Les contenus détaillés d'[Idarati.ma](https://idarati.ma) ne sont pas inclus. Contexte : [docs/DROITS_ET_SOURCES.md](docs/DROITS_ET_SOURCES.md).

Les licences des composants tiers sont listées dans [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). PyMuPDF est sous AGPL 3.0.

## Limites
- Usage local uniquement : toute personne ayant accès à l'application peut administrer les fiches.
- L'authenticité des documents n'est pas contrôlée.
- Les données ne sont pas chiffrées sur le disque.
- L'extraction M1 par modèle n'a pas été testée avec un vrai modèle.
- L'interface arabe doit être relue par un locuteur natif.

## Équipe
| Membre | Contribution |
|---|---|
| Salma | M1 : extraction |
| Hasnae Elballaoui | M2 : graphe et anomalies, intégration |
| Aya | M3 : vérification du dossier |
