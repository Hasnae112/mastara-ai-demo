# Composants tiers

## Fichiers fournis avec le projet

| Fichier | Origine | Licence |
|---|---|---|
| `data/ocr_models/*.traineddata` | [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) | Apache 2.0, texte dans `data/ocr_models/LICENSE-APACHE-2.0.txt` |
| `data/fonts/DejaVuSans*.ttf` | Polices DejaVu, reprises du paquet matplotlib | Bitstream Vera et domaine public, texte dans `data/fonts/LICENSE_DEJAVU` |

## Bibliothèques installées par `requirements.txt`

| Bibliothèque | Licence |
|---|---|
| Streamlit, requests | Apache 2.0 |
| Pydantic, arabic-reshaper | MIT |
| ReportLab | BSD |
| Pillow | MIT-CMU |
| python-bidi | LGPL 3.0 |
| **PyMuPDF** | **AGPL 3.0** ou licence commerciale Artifex |

## Conséquence de l'AGPL

L'AGPL impose d'offrir le code source correspondant aux personnes qui utilisent l'application à distance. La
page « À propos » de la version en ligne indique donc que le code est disponible sur demande : remettez
l'archive du projet à toute utilisatrice qui la réclame. Pour un produit fermé, il faudrait une licence
commerciale ou une autre bibliothèque.

## Modèles d'IA

Les modèles ne sont pas fournis. En local, Ollama les télécharge ; leurs conditions sont sur la page de
chaque modèle.
