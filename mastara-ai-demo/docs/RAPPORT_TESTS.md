# Rapport des tests

Exécution du 19/12/2026 sous Windows 10, Python 3.11, environnement isolé créé avec `requirements-dev.txt`.
Les tests ont tourné sur **le contenu de l'archive de livraison**, extraite hors du projet.

**324 tests réussis, 1 ignoré, 0 échec.**

| Domaine | Fichier de `tests/unit/` | Réussis |
|---|---|---|
| Vérification documentaire, scénarios, PDF et JSON | `test_verification.py` | 48 |
| Alertes, croisement, extraction, explications | `test_ai_documents.py` | 35 |
| Lecture des PDF, dates, identités | `test_extraction.py` | 25 |
| OCR avec Tesseract 5.5 | `test_ocr.py` | 19 |
| Catalogue de 26 fiches et 14 scénarios d'acceptation | `test_full_catalog.py` | 31 |
| Chaque fiche, du questionnaire au bilan | `test_full_catalog_interface.py` | 3 |
| Chargement du catalogue et conditions | `test_catalog_conditions.py` | 29 |
| Navigation, démonstration, dépôt, langues | `test_ui.py` | 23 |
| Assistant, garde-fous, pannes (modèle simulé) | `test_ai_assistant.py` | 52 |
| Interface de l'assistant sans Ollama | `test_ai_interface.py` | 9 |
| Verdicts, priorités, rendu | `test_presentation.py` | 8 |
| Mode cloud, sessions, portabilité | `test_cloud.py` | 42 |

Le test ignoré lit un formulaire PDF arabe qui n'est pas livré avec le projet.

## Autres contrôles exécutés

| Contrôle | Résultat |
|---|---|
| Indépendance | Aucun fichier des dossiers d'origine ni d'un autre disque ouvert pendant les tests (accès surveillés) |
| Lancement Streamlit en mode cloud | Réussi depuis une copie autonome ; assistant : 0,8 s |
| Lancement avec `start_local.ps1` | Réussi ; écoute limitée à `127.0.0.1` |
| Mode local avec le vrai Ollama | Qwen3 et EmbeddingGemma 2 utilisés ; recherche de 0,2 à 3,7 s, explication en 13,7 s |
| Mémoire, 6 sessions dont 2 avec OCR, sans modèle | Pic de 217 Mo |
| Lectures simultanées | 6 fils d'exécution, aucune erreur |
| Rapport et documents avec la seule police DejaVu | Arabe lisible, contrôlé à l'œil |
| Paquets Linux pour Python 3.11 | Tous disponibles (résolution par pip, sans exécution) |
| Secrets, coordonnées, chemins privés | Aucun, avec `scripts/check_release.py` |

## Défauts corrigés pendant la préparation

- Configuration limitée à `localhost`, qui aurait empêché le déploiement.
- Textes « vos documents restent sur ce poste », faux en ligne.
- Absence de verrou autour de PyMuPDF, risqué avec plusieurs utilisateurs.
- Police Windows obligatoire pour l'arabe.

## Ce qui n'a pas été testé

- L'exécution sous Linux et avec Tesseract 4.1. Elle se fera avec GitHub Actions au premier envoi.
- Le déploiement réel et l'accès privé sur Streamlit Community Cloud.
- De vrais documents administratifs.
