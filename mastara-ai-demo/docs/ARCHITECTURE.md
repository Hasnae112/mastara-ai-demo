# Architecture

## Vue d'ensemble

```mermaid
flowchart TD
    U[Navigateur] --> APP[app.py]
    APP --> UI[ui.py et views/]
    UI --> ST[state.py : session isolée par utilisateur]
    UI --> CHAT[ai/chatbot.py : assistant]
    UI --> SVC[service.py : verify_dossier]
    CHAT --> CAT[catalog.py]
    SVC --> CAT
    CAT --> DATA[(data/ : fiches et exemples)]
    SVC --> ENG[engine.py : lecture, un fichier à la fois]
    ENG --> PDF[extractor.py : texte PDF]
    ENG --> OCR[m3_ocr : Tesseract]
    SVC --> RULES[classifier, validator, scoring]
    SVC --> XAI[ai/ : croisement, alertes, explications]
    SVC --> OUT[pdf_generator.py : rapport PDF et JSON]
    SET[settings.py : mode local ou cloud] -.-> UI
    SET -.-> CHAT
    SET -.-> ENG
```

## Deux modes

```mermaid
flowchart LR
    Q[Demande] --> R{Sujet reconnu par les règles ?}
    R -- oui --> F[Fiche du catalogue]
    R -- non, local --> E[EmbeddingGemma 2 : sens proche]
    R -- non, cloud --> L[Comparaison de fragments de mots]
    E --> C{Confirmation par la personne}
    L --> C
    C -- oui --> F
    F --> T[Réponse recopiée de la fiche par Python]
    T -- local, sur demande --> G[Qwen3 : explication contrôlée]
```

| | Local | Cloud |
|---|---|---|
| Détection | Par défaut | Dossier `/mount/src/` de Streamlit, ou `MASTARA_MODE=cloud` |
| Modèles | Ollama, adresse de bouclage obligatoire | Aucun, et aucun appel réseau vers un modèle |
| Fichiers | 25 au plus, 12 ou 15 Mo | 8 au plus, 5 Mo |
| Dépôt | Direct | Après avoir confirmé que les documents sont fictifs |
| Textes de confidentialité | « Sur ce poste » | « Sur le serveur de test, aux États-Unis » |

## RAG

1. **Recherche** : mots (BM25), lexique français, arabe et darija, puis vecteurs en local.
2. **Contexte** : le nom, la description et les bénéficiaires de la fiche, traités comme une donnée et
   jamais comme une instruction.
3. **Génération** : une phrase expliquant pourquoi la démarche convient. Pièces, frais et délais sont
   recopiés par Python, pas par le modèle.
4. **Contrôle** : la phrase est rejetée si elle contient un nombre, un lien, une pièce ou un nom absent de
   la fiche, ou si elle dépasse 20 secondes.
5. **Source** : le lien est ajouté par le code.

## Décision sur une pièce

Le statut vient seulement des règles. Une valeur proposée par l'IA ou corrigée à la main peut révéler un
problème, mais ne rend jamais une pièce conforme.

| Statut | Signification |
|---|---|
| `valid` | Tous les contrôles applicables sont satisfaits |
| `missing` | Aucun fichier ne correspond |
| `expired` | Date dépassée, ou pièce plus ancienne que la durée admise |
| `inconsistent` | Identité ou dates contradictoires |
| `unverifiable` | Illisible, date non lue ou type non confirmé |

Complétude = pièces obligatoires conformes / pièces obligatoires applicables. Une pièce ambiguë ou une
question sans réponse empêche toujours le verdict « complet ».

## Sécurité et données

- Documents, réponses et conversation vivent dans la session Streamlit, en mémoire.
- Rien de personnel n'est écrit sur disque ni journalisé. `data/ai_index/` ne contient que des vecteurs de
  textes publics.
- Les textes affichés sont échappés. Le nom d'un fichier ne sert jamais à reconnaître une pièce.
- PyMuPDF n'étant pas prévu pour des appels simultanés, un verrou met les lectures en file.

## Structure retenue

`services/`, `components/` et `assets/` de la structure indicative existent à l'intérieur de
`modules/m3_verification/`. Le module garde ainsi une seule frontière et s'intègre dans l'application
commune de M1 et M2 sans conflit de noms.
