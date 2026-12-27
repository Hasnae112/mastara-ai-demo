# Guide de MASTARA AI

## Vérifier une démarche Idarati

Ouvrez le catalogue central avec le compte administrateur local. Contrôlez la source et les pièces avant de valider les fiches prêtes. Sur les 20 fiches initiales, 14 peuvent être validées et 6 demandent des précisions. La validation groupée conserve les décisions individuelles. Une modification concurrente impose une relecture.

Avec le compte citoyen, ouvrez Procédures, choisissez une fiche validée, consultez le lien Idarati, répondez aux questions et chargez les pièces demandées. Une photo confirmée par vos soins reste distincte des documents dont l’application a vérifié le contenu. Une correspondance proposée par M3 doit être confirmée par l’administration.

Dans M2, consultez les contrôles effectués et leurs limites. Seuls les prérequis attestés servent à établir les boucles.

## Installer et lancer

Il faut Windows, [Python 3.11](https://www.python.org/downloads/) et une connexion internet la première fois.

**Une seule commande**, depuis le dossier du projet (ou un double-clic sur le fichier) :

```powershell
.\LANCER_MASTARA.bat
```

Elle installe ce qui manque, crée les deux comptes de démonstration, démarre l'application et ouvre le navigateur. La
première installation prend quelques minutes. Pour arrêter : Ctrl+C dans la fenêtre.

## Comptes de démonstration

| Rôle | Adresse |
|---|---|
| Administrateur | `admin.demo@mastara.test` |
| Citoyen | `citoyen.demo@mastara.test` |

Les mots de passe sont générés sur le poste et écrits dans **`private/COMPTES_DEMO.txt`**. Ce fichier n'est jamais
envoyé dans Git. Pour créer un autre administrateur : `.venv\Scripts\python -m backend.accounts`.

Facultatif : Tesseract pour les documents scannés ; Ollama avec `llama3.2` pour l'extraction de M1, `qwen3:1.7b` et
`embeddinggemma-2:270m` pour l'assistant. Sans eux, la page concernée l'indique et le reste fonctionne.

## Données

L'application n'utilise que les 20 fiches officielles d'Idarati.ma. Preuves : [provenance](PROVENANCE_IDARATI.md).

| Nature | Où | Comment c'est affiché |
|---|---|---|
| Réelle | 114 lignes de pièces sur 123 | « Source officielle vérifiée », avec la date de contrôle |
| À confirmer | 9 lignes que le portail coupe ou laisse ambiguës | « À confirmer », avec le motif |
| Interne | Procédures ajoutées par l'administrateur dans M1 | « Ajout interne, non officiel », invisible du citoyen et de M2 |
| De test | Dossier `tests/` et `data/demo`, `data/sample` | Jamais affichée |

## Cycle de vie d'une fiche

```
Idarati.ma → brouillon → l'administrateur contrôle ou corrige → validée → publiée au citoyen → M3
                                                              ↘ rejetée (conservée, non publiée)
```

- Une correction remet la fiche en brouillon : il faut toujours une nouvelle décision pour la publier.
- L'original, la référence, la justification, l'auteur et la date sont conservés.
- M1, M2 et M3 lisent ce même catalogue.

## Démonstration devant le jury

Ouvrir deux navigateurs, un par compte. **Au premier lancement, aucune fiche n'est publiée** : c'est la première étape.

1. **Citoyen.** Page « Procédures » : aucune démarche publiée, 20 en attente.
2. **Administrateur, Catalogue central.** 14 prêtes, 6 en attente. Écrire une justification, puis « Valider et
   publier ».
3. **Citoyen.** Changer de page et revenir : les 14 fiches apparaissent.
4. **Administrateur.** Ouvrir « Permis de construire » : rubriques « Sources » (preuve ligne par ligne) et « Statut »
   (pourquoi elle reste en attente). Corriger une autre fiche et montrer son « Historique ».
5. **Citoyen.** Choisir « passeport biométrique, personnes majeures » et répondre aux questions : la liste des pièces
   s'adapte. Vérifier sans document montre tout ce qui manque. Télécharger le rapport PDF.
6. **Assistant.** « Bghit nkhrej 3a9d l'izdiad ». Passer l'interface en arabe.
7. **M2.** Graphe des 20 fiches par administration et dix rapprochements relevés.

Si le jury demande pourquoi M2 ne montre aucune boucle : aucune fiche officielle ne déclare de prérequis, et
l'application n'en invente pas. Le détecteur est testé. Un administrateur peut attester un prérequis avec sa source.

Ne pas recharger la page pendant la démonstration : cela déconnecte.

## Espaces

| Citoyen | Contenu |
|---|---|
| Tableau de bord | Dossiers, complétude, pièces à régler, historique, rapport PDF |
| Procédures | Fiches validées, recherche, fiche détaillée avec source ; fiches en attente à part |
| Mon dossier | Questionnaire, dépôt des pièces, lecture optique, bilan, PDF et JSON |
| Assistant IA | Questions en français, arabe ou darija, réponses sourcées |
| Mon profil, Aide | Identité préremplie, effacement des données, sources, limites |

| Administrateur | Contenu |
|---|---|
| Vue générale | Indicateurs, tâches, services, activité récente |
| Catalogue central | 20 fiches : sources, correction, validation, rejet, dépendances, historique |
| M1 Extraction PDF | Fiches officielles au format commun, extraction, import, brouillons |
| M2 Dépendances | Graphe, anomalies, boucles par administration, prérequis attestés |
| M3 Catalogue Idarati | Qualité, conditions, lignes à relire, rapprochements |

## Organisation

```
LANCER_MASTARA.bat     commande unique
app.py                 point d'entrée
ui/                    interface : connexion, espaces citoyen et administrateur
backend/facade.py      fonctions appelées par l'interface
backend/central.py     catalogue central : corrections, statuts, journal
backend/official.py    lecture et contrôle des fiches Idarati
modules/m1_extraction  M1, Salma
modules/m2_analyse     M2, Hasnae
modules/m3_*           M3, Aya : vérification, OCR, collecte
data/                  catalogue d'origine, compléments et preuves
private/               comptes et décisions, hors de Git
```

[Fonctionnalités et limites](FONCTIONNALITES_ET_LIMITES.md) · [Tests](RAPPORT_TESTS_FINAL.md) ·
[Provenance](PROVENANCE_IDARATI.md)
