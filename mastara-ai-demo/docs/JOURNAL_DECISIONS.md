# Journal des décisions, Claude et Codex

## 20 décembre 2026 · Reprise par Codex

[Passage de relais de Claude](echanges/14-claude.md). Codex conserve la lecture hors verrou suivie d’une validation transactionnelle, les contrôles M2 explicitement comptabilisés et la séparation entre reconnaissance et vérification M3. Aucune modification du catalogue source ou de la branche principale.

Après le relais, Codex a ajusté le test M2 pour lire les entités HTML et a remplacé la mention d’admission des pièces équivalentes par une correspondance à confirmer, en français et en arabe. Claude n’a pas relu ces deux changements.

20 décembre 2026. Échange réel par `codex exec` (modèle `gpt-6.2-sol`), en lecture seule sur les deux
branches. Textes intégraux : [echanges/](echanges/).

## Questions ouvertes pour l'équipe

| Pour | Question | Bloque |
|---|---|---|
| Salma | Qu'est-ce qui permet de reconnaître la même source quand un PDF est extrait une seconde fois ? | La réextraction |
| Salma | Que faire d'une nouvelle extraction si un brouillon de la même source a déjà été relu ? | La réextraction |
| Hasnae | Quelle preuve minimale suffit pour attester un prérequis obligatoire ? | Le graphe réel de M2 |
| Hasnae | Quels indicateurs afficher quand une partie du catalogue n'a pas pu être analysée ? | L'affichage partiel |

## Décisions communes

| Sujet | Décision | Origine |
|---|---|---|
| M1, M2, contrat v2 | Version intégrée par Codex. La copie et le sous-processus de Claude disparaissent | Claude renonce |
| Accès administrateur | Comptes et rôles de Codex, contrôlés à chaque appel | Claude renonce |
| Interface | `ui/` remplace `backend/portal.py` | Codex renonce |
| Frontière | Une façade unique sans Streamlit, jeton obligatoire | Claude propose, Codex détaille |
| Fiches fictives | Même critère partout : 21 fiches réelles et non 22 | Erreur relevée par Claude |
| Validation impossible | 18 fiches sur 20 bloquées : il faut une résolution ligne par ligne | Relevé par Claude, amendé par Codex |
| Simulation des relations | Retirée de l'interface | Codex |
| Analyse partielle | Signalée par `partial` et `messages` | Claude propose, Codex étend |
| Modifications concurrentes | Révision opaque, refus d'un formulaire périmé | Codex |
| Sessions | Une heure d'inactivité, huit heures au plus, tentatives limitées | Claude propose, Codex fixe |
| Jeux fictifs, annexes, blocages | Ajoutés à la façade | Oublis relevés par Claude |

## Défauts trouvés par Codex dans l'interface

| Défaut | État |
|---|---|
| Importer un JSON remplaçait les brouillons du même fichier source | Corrigé, testé |
| Un import pouvait s'arrêter après une partie des lignes | Corrigé : une seule écriture |
| Deux créations dans la même seconde pouvaient s'écraser | Corrigé : identifiant aléatoire |
| Une erreur de lecture de M1 passait inaperçue dans l'analyse | Corrigé, testé |
| Une publication de même identifiant disparaissait en silence | Corrigé, testé |
| Le rapport PDF du tableau de bord pouvait décrire une ancienne fiche | Corrigé, testé |
| Écritures M1 sans verrou | Corrigé par la façade |
| Bilan calculé deux fois | Corrigé, testé |
| Tests d'accès manquants (citoyen refusé, expiration, isolation) | Corrigé, testé |

## Défauts reconnus par Codex chez lui

| Défaut | État |
|---|---|
| Fiche fictive comptée parmi les réelles | Corrigé, testé |
| Une seule fiche invalide bloque toute l'analyse | Corrigé, testé |
| Fonctions M1 sans contrôle du jeton | Corrigé, testé |
| Historique des liens attestés effacé au retrait | Corrigé, testé |
| Réextraire un PDF remplace les brouillons déjà relus | Corrigé : une nouvelle extraction s'ajoute, sans remplacer |

## Relecture croisée de l'application réunie

| Trouvé par | Défaut | État |
|---|---|---|
| Claude | Les connexions réussies comptaient comme des essais et pouvaient bloquer un compte | Corrigé, testé |
| Codex | Un rapport restait téléchargeable après l'expiration de la session | Corrigé, testé |
| Codex | Un clic sur « Retirer » après expiration supprimait le dossier | Corrigé, testé |
| Codex | Le délai de 30 minutes partait du mauvais moment | Corrigé, testé |
| Codex | Une suppression pouvait viser une version jamais affichée | Corrigé, testé |
| Codex | Un JSON mal formé pouvait bloquer la page des brouillons | Corrigé, testé |
| Codex | Un résumé semblait enregistré alors que la fiche avait changé | Corrigé |
| Codex | Une liste de relecture illisible s'affichait comme vide | Corrigé, testé |

## Passage aux seules données officielles, à la demande d'Aya

- Fiches et documents fictifs retirés des deux espaces. Ils ne servent plus qu'aux tests.
- Pièces complétées depuis le portail, en français et en arabe, dans `data/idarati_complements/`. Les quatre JSON
  d'origine sont inchangés. Lignes à confirmer : 62 avant, 9 après.
- Une pièce « de l'époux et de l'épouse » est séparée en deux : une seule carte ne peut plus satisfaire les deux.
- Les ajouts de M1 restent internes. Codex refuse d'enregistrer un bilan contenant un document marqué fictif.
- Échanges de cette étape : [05](echanges/05-codex.md) à [11](echanges/11-claude.md).
