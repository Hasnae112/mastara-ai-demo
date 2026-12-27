# Évaluation de l'IA locale, module M3

Mesures du 19/12/2026 sur le poste de démonstration : Intel i7-8550U (4 cœurs), 16 Go de mémoire,
sans carte graphique utile. Ollama 0.40.24, cloud désactivé. Coût : 0 €.

## Ce qu'il faut retenir

- Une recherche courante prend **environ 0,4 s** de calcul, 1 à 2 s jusqu'à l'affichage dans le
  navigateur (mesuré en français, arabe et darija : 0,6 à 2 s). L'objectif de 5 s est tenu, parce que le modèle génératif n'y participe pas.
- L'explication du modèle génératif prend **7 à 8 s** (12 s au plus). Elle est donc facultative,
  lancée par un bouton et arrêtée après 20 s.
- La toute première explication après un démarrage est plus lente : 19,8 s mesurées dans l'application,
  modèles en cours de chargement. Avant la soutenance, demandez une explication pour « chauffer » le
  modèle.
- **Qwen3 1.7B est retenu** : il est environ 1,5 fois plus rapide. LFM3 1.7B consomme 0,7 Go de moins
  et se défend aussi bien en français : c'est le choix de repli si la mémoire manque.
- **Aucun des deux n'est fiable en arabe.** Dans cette langue, l'application affiche la fiche, sans
  explication générée.

## Comparaison des deux modèles génératifs (exécutés réellement)

Mêmes questions, mêmes consignes, l'un après l'autre, sans autre calcul en cours.

| Critère | Qwen3 1.7B | LFM3 1.7B |
|---|---|---|
| Compréhension seule, 14 demandes difficiles | 3 justes (79 % d'erreurs) | 6 justes (57 % d'erreurs) |
| dont français / darija / arabe | 2 sur 7 / 1 sur 4 / 0 sur 3 | 5 sur 7 / 1 sur 4 / 0 sur 3 |
| Temps de compréhension (médiane) | 1,9 s | 6,4 s |
| Explication : premier mot (médiane) | 3,3 s | 7,8 s |
| Explication : durée totale (médiane, maximum) | 7,5 s, 12,1 s | 10,8 s, 14,5 s |
| Explications acceptables, français et darija | 5 sur 5 | 5 sur 5 |
| Explications acceptables, arabe | 0 sur 3 | 0 sur 3 |
| Extraction : 10 informations attendues | 10 trouvées, 1 fausse | 10 trouvées, 0 fausse |
| Temps d'extraction par document | 13,6 s | 17,5 s |
| Mémoire occupée | 1,8 Go | 1,1 Go |
| Chargement à froid | 6,5 s | 7,1 s |

« Acceptable » est un jugement de lecture humaine, fait par l'assistant de développement et non par un
locuteur natif. En darija, la réponse générée est en français simple. Les textes complets sont dans
`tests/ai_evaluation/resultats_*.json`.

### Ce que les mesures ont changé

1. **Première version** : le modèle rédigeait toute la réponse, pièces comprises. Environ 50 s, et un
   mélange entre pièces certaines et pièces conditionnelles. Abandonné.
2. **Deuxième version** : le modèle explique seulement. Il inventait encore (« via le site
   officiel ») ou parlait à la place du citoyen : 0 réponse sur 8 gardée pour LFM3, 2 sur 8 pour Qwen3.
3. **Version actuelle** : le début de la phrase est imposé (« Cette démarche vous correspond, car »),
   une seule phrase est demandée, et le contrôle est plus strict.

## Recherche de la procédure

Le modèle EmbeddingGemma 2 270M compare la demande à des phrases types, dont des exemples hors
catalogue. Il n'intervient que si les règles ne reconnaissent rien, et son hypothèse est toujours
soumise à confirmation (« Votre demande concerne-t-elle… ? »).

| Jeu de questions | Règles seules | Règles et EmbeddingGemma 2 |
|---|---|---|
| Réglage (37), a servi à mettre au point | 27 justes | 34 justes |
| Réservé 1 (30), avant amélioration | 17 justes | 22 justes |
| Réservé 1 (30), après amélioration | 20 justes | 27 justes |
| **Réservé 2 (25), jamais utilisé pour régler** | **18 justes** | **21 justes (84 %)** |
| Temps médian | 3 ms | environ 400 ms |

Seul le réservé 2 donne une estimation honnête. Ses 4 erreurs : deux demandes hors catalogue
rapprochées à tort (« visa pour les États-Unis » vers passeport, « bghit nsift colis » vers
immatriculation consulaire), une confusion et une demande non reconnue. Les règles seules n'ont
jamais accepté une demande hors catalogue.

## Classification des documents sans titre reconnaissable

Textes fictifs, en français et en arabe, que les règles ne savent pas classer.

| Jeu | Justes | Types faux |
|---|---|---|
| Réglage (11) | 10 | 0 |
| **Réservé (7)** | **7** | **0** |

Le jeu est petit. Le résultat est affiché comme une proposition : la pièce reste « non vérifiable »
tant que le citoyen ne choisit pas lui-même le type, et les contrôles continuent de s'appliquer.

## Réponses sans source

Aucune proposition de procédure n'est affichée sans sa fiche : le lien est ajouté par le code, jamais
par le modèle. Sur les demandes hors catalogue, la réponse est « Je ne trouve pas… » ou une question de
confirmation.

## Tableau par fonctionnalité

| Fonctionnalité | Technologie | Modèle réellement exécuté | Coût | Limites | Statut |
|---|---|---|---|---|---|
| Assistant guidé | Règles, lexique fr/ar/darija | Aucun | 0 € | Vocabulaire du lexique | Opérationnel |
| Recherche par le sens | Vecteurs, phrases types | EmbeddingGemma 2 270M | 0 € | 84 % sur le jeu réservé | Opérationnel |
| Explication de la démarche | RAG, réponse contrôlée | Qwen3 1.7B | 0 € | 7 à 8 s, pas en arabe | Opérationnel, facultatif |
| Classification | Règles, puis vecteurs | EmbeddingGemma 2 270M | 0 € | Proposition à confirmer | Opérationnel |
| Extraction | Règles, OCR Tesseract | Qwen3 1.7B, sur demande | 0 € | Environ 14 s par document | Opérationnel |
| Vérification croisée | Comparaison de textes | Aucun | 0 € | Une ressemblance n'est pas une preuve | Opérationnel |
| Diagnostic explicable | Python | Qwen3 1.7B pour reformuler | 0 € | Reformulation rejetée si infidèle | Opérationnel |
| Alertes d'expiration | Calcul de dates | Aucun | 0 € | Dépend de la date lue | Opérationnel |

Tout est local. Aucune donnée n'est envoyée à un service externe.

## Tests simulés et tests réels

- `tests/unit/test_ai_*.py` : le modèle est **simulé**. Ces tests vérifient le code autour de l'IA
  (pannes, JSON invalide, réponse fausse, délai dépassé, refus du cloud).
- `tests/ai_evaluation/` : les modèles sont **réels**. Les chiffres de ce rapport en viennent.

Pour refaire les mesures, fermez l'application, gardez Ollama démarré, puis :

```powershell
.\.venv\Scripts\python.exe tests/ai_evaluation/evaluer_recherche.py
```

```powershell
.\.venv\Scripts\python.exe tests/ai_evaluation/evaluer_generation.py qwen3:1.7b
```

```powershell
.\.venv\Scripts\python.exe tests/ai_evaluation/comparer.py
```

## Limites de cette évaluation

- Les échantillons sont petits : ce sont des ordres de grandeur, pas des garanties.
- Les demandes sont écrites par l'assistant de développement. Des phrases de vrais utilisateurs, surtout
  en darija, donneraient probablement des résultats plus faibles.
- Les traductions arabes et la darija doivent être relues par un locuteur natif.
- Les temps dépendent de la charge du poste. Fermez le navigateur Brave pendant la démonstration : il
  occupait 6,6 Go de mémoire.
- Après les mesures, deux contrôles d'extraction ont été ajoutés pour écarter les confusions
  observées (adresse prise pour un numéro, administration prise pour une adresse).

## Expliquer l'IA à l'oral

> « Nous utilisons trois niveaux. Python applique les règles et calcule les dates : c'est lui qui
> décide. Un petit modèle de vecteurs comprend le sens des demandes et des documents. Un modèle de
> langage explique la démarche avec des mots simples. Si le modèle se trompe ou tarde, sa réponse est
> écartée et la fiche du catalogue suffit. Tout tourne sur cet ordinateur : aucun document ne sort. »
