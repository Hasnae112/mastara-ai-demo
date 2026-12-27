# Compatibilité avec Streamlit Community Cloud

Contraintes relevées le 19/12/2026 dans la documentation de Streamlit :
[ressources](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app),
[système](https://docs.streamlit.io/deploy/streamlit-community-cloud/status),
[partage](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app).

| Contrainte | Constat | État |
|---|---|---|
| Mémoire : de 690 Mo à 2,7 Go environ | Pic de 217 Mo avec 6 sessions, dont 2 avec OCR | Compatible, mesuré sous Windows |
| Processeur : de 0,078 à 2 cœurs | OCR limité à un cœur ; lectures en file | L'OCR peut être lent |
| Debian 11, Python maintenu | Paquets Linux disponibles pour Python 3.11, résolution vérifiée avec pip | Exécution Linux à confirmer |
| Tesseract 4.1 (Debian 11) | Développé avec Tesseract 5.5 ; modèles prévus pour les deux | À confirmer en ligne |
| Chemins | Aucun chemin Windows nécessaire ; police DejaVu fournie | Testé avec cette seule police |
| Adresse d'écoute | `address = localhost` retiré de la configuration | Corrigé |
| Une application privée par compte | À vérifier sur votre compte | À faire au déploiement |
| Statistiques d'usage | Activées d'office par Streamlit | Signalé dans l'application |

**Ce qui n'a pas été exécuté :** aucun test n'a encore tourné sous Linux. Le fichier
`.github/workflows/tests.yml` lance toute la suite sur Debian 11 au premier envoi sur GitHub.

## Un petit modèle sur le serveur ?

| Option | Mémoire | Conclusion |
|---|---|---|
| Qwen3 1.7B | 1,8 Go mesurés | Non : dépasse la mémoire garantie, et processeur partagé |
| LFM3 1.7B | 1,1 Go mesuré | Non, pour les mêmes raisons |
| EmbeddingGemma 2 270M | 0,5 Go mesuré avec Ollama | Non : ne laisse pas assez de marge |
| Petit modèle de vecteurs ONNX | Non mesuré | Piste possible, demande un téléchargement et une évaluation |

Retenu : règles et lexique trilingue, complétés par une comparaison de fragments de mots, sans modèle.

| Recherche, 25 demandes non utilisées pour les réglages du modèle | Justes |
|---|---|
| Règles seules | 18 |
| Version en ligne | 19 |
| Version locale avec EmbeddingGemma 2 | 21 |

L'apport de la comparaison de mots est donc faible, et son seuil a été choisi après lecture de ces
résultats : c'est une estimation plutôt favorable. Elle n'a accepté aucune des demandes hors catalogue, et
son hypothèse est toujours soumise à confirmation.

## Si les ressources manquent

1. Supprimer `packages.txt` : l'application fonctionne sans OCR et l'annonce.
2. Réduire `max_files` et `limit_megabytes` dans `modules/m3_verification/settings.py`.
