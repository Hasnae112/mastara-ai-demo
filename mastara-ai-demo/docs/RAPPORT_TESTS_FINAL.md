# Rapport des tests du 20 décembre 2026

Windows, Python 3.11, branche `integration/mastara-final`. Claude a lancé les groupes en parallèle. Codex a repris les résultats et vérifié les corrections finales.

| Groupe | Commande | Réussis | Ignorés |
|---|---|---:|---:|
| Interfaces | `pytest tests/interface` | 93 | 0 |
| Moteur et écrans M3 | `pytest tests/unit` | 338 | 0 |
| Autres contrôles | `pytest tests --ignore=tests/unit --ignore=tests/interface --ignore=tests/ai_evaluation` | 221 | 1 |
| **Total** | | **652** | **1** |

Le premier passage d’interface a donné 92 succès et un échec. Le test M2 comparait une apostrophe à son encodage HTML. Après décodage des entités, le test isolé réussit. Le test M1 utilisant Ollama a été ignoré faute de modèle disponible. La suite d’évaluation IA est exclue.

Codex a relancé 93 tests ciblés sur les sessions, la validation groupée, M3 et les fiches officielles. Sur une extraction temporaire avec l’environnement Python existant, 15 tests sont passés, dont les écrans Procédures et M2 et les équivalences M3. Le contrôle de traduction arabe renforcé a également réussi. Ces reprises ne sont pas additionnées au total. Les suites complètes n’ont pas été relancées après la précision du texte sur les équivalences.

Sur une base temporaire, les deux comptes locaux se connectent simultanément. Les 20 fiches sont accessibles à l’administration. Le catalogue citoyen passe de 0 à 14 après validation groupée. Six fiches restent à confirmer. Aucun compte réel ni mot de passe n’est inclus. Les [preuves Idarati](PROVENANCE_IDARATI.md) documentent le relevé daté. Les 59 empreintes des originaux concordent.

## Ce que les parcours couvrent

- Les 20 fiches officielles et leurs **118 situations** : liste des pièces, vérification, pièces manquantes.
- Chaque ligne « Documents requis » du portail est structurée, à confirmer ou un intertitre.
- Aucun des 11 écrans n'affiche de contenu fictif.
- Comptes : inscription, mauvais mot de passe, expiration, rôles, isolement entre deux personnes.
- Citoyen : dossier complet, plusieurs dossiers, reprise, résumé, PDF, effacement.
- Administrateur : ajout interne, correction, conflit entre deux personnes, import, prérequis attesté, boucle.
- Le catalogue Idarati d'origine est inchangé : 59 empreintes conformes.

## Contrôles manuels antérieurs à la reprise

Connexion, tableau de bord, fiche « Permis de construire », preuve ligne par ligne, graphe M2, affichage mobile et
arabe de la connexion. Base de comptes temporaire, hors du projet.

## Non testé

- L'extraction M1 et l'assistant génératif avec un vrai modèle Ollama.
- De vrais documents administratifs : les PDF de test sont synthétiques.
- L'exactitude réglementaire des exigences, qui relève de l'administration.
