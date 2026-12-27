# Validation locale · 20 décembre 2026

Windows, Python 3.11.8, environnement isolé créé depuis requirements-dev.txt. Le contrôle pip check ne signale aucune incompatibilité.

| Exécution | Réussis | Ignorés |
|---|---:|---:|
| Avant fusion, release Aya | 324 | 1 |
| Avant fusion, collecteur et contrôles Codex | 50 | 0 |
| Avant fusion, complément M1/M2/M3 | 427 | 3 |
| Fusion, suite complète avec pytest tests -ra | 498 | 1 |
| Dernière régression hors tests/unit, incluant deux nouveaux tests | 175 | 1 |

Les exécutions se recouvrent et leurs totaux ne s’additionnent pas. La suite complète a duré 286 secondes. La dernière régression a duré 78 secondes. Elle couvre les tests du portail, les intégrations, les anciennes pages M1/M2 et le collecteur. Les deux nouveaux tests portent sur l’inscription Streamlit et la protection d’un fichier M1 endommagé contre l’écrasement. Les tests unitaires M3 de la suite complète portent sur le moteur, le questionnaire, les écrans, les téléchargements, le RAG, les scans et les 26 procédures.

Le seul test ignoré dans les deux dernières exécutions est test_real_llm_extraction_end_to_end. Ollama ou son modèle M1 était indisponible. Le traitement PDF natif, le scan Tesseract et le comportement en cas d’arrêt du modèle ont été testés. Deux avertissements concernent les anciennes interfaces Python fitz et TestClient avec httpx.

## Points corrigés pendant la fusion

- Conservation des alertes et autres détails M3 dans le JSON exporté, en complément du contrat d’équipe.
- Conservation du PDF arabe nécessaire aux tests hors ligne. Les tests FastAPI ouvrent une session administrateur dans la même base temporaire que le serveur de test.
- Isolation des identifiants de la base d’Aya et des publications M1. Les tests de stockage isolés utilisent un catalogue initial vide.
- Les lectures historiques de M1 tolèrent un catalogue illisible. Toute écriture échoue tant que le fichier reste endommagé.
- Les écrans historiques M3 sont exercés séparément par tests/unit/m3_app.py. Les tests du portail utilisent directement app.py avec authentification.
- Le contrôle de chemins privés, les tests d’alertes et les tests corrigés ont été rejoués.

## Graphe et confidentialité

Sur la base initiale, 22 fiches hors démonstration, 10 rapprochements en brouillon, aucun prérequis explicite et aucun cycle établi. Des tests fictifs couvrent les boucles internes, les cycles entre organismes, une administration absente, une chaîne qui repasse par un organisme et une dépendance manquante. Les tests vérifient les preuves, les rôles, le refus HTTP 403, l’expiration, la révocation et l’isolation des historiques.

Les 59 fichiers répertoriés dans [IDARATI.sha256](IDARATI.sha256) ont été comparés octet par octet à l’archive principale, dont les quatre JSON actifs. Les fichiers du collecteur sont des copies de travail. Une collecte ultérieure peut en modifier les empreintes. Aucune consultation en ligne des démarches ni certification de leur validité réglementaire n’a été effectuée.

La branche UI indépendante indiquée dans la demande était absente. Le portail réutilise les vues M3 de la release. Le contrat proposé est dans [FUSION.md](FUSION.md). Ce contrôle local ne constitue pas un audit de sécurité ni une validation graphique par Claude.
