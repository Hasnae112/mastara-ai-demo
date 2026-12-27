# Fonctionnalités terminées et limites restantes

## Portée des contrôles du 20 décembre

M2 analyse 65 conditions sur les 20 fiches. Les délais annoncés ne suffisent pas à mesurer les retards. Les neuf durées de validité ne permettent pas de comparer plusieurs valeurs pour la même pièce dans une fiche. Les conditions numériques comparables et les prérequis attestés manquent également. Ces limites sont visibles dans l’espace administrateur.

M3 distingue reconnaissance et contrôle de contenu. Un intitulé seul, une photo ou une confirmation personnelle ne suffit pas à établir la conformité. Les correspondances de types sont des suggestions techniques sans valeur réglementaire.

## Espace citoyen

| Fonction | État |
|---|---|
| Inscription, connexion, déconnexion, expiration de session | Terminé |
| Catalogue des fiches validées, recherche, filtres, fiche détaillée avec source | Terminé |
| Fiches en attente listées à part, avec le seul lien officiel | Terminé |
| Questionnaire adapté à la situation | Terminé |
| Dépôt de PDF, JPG et PNG, lecture optique des scans | Terminé, avec Tesseract |
| Vérification : pièces conformes, manquantes, expirées, non vérifiables, incohérentes | Terminé |
| Taux de complétude, rapport PDF, export JSON | Terminé |
| Plusieurs dossiers, reprise, historique facultatif, effacement des données | Terminé |
| Assistant en français, arabe et darija, réponses sourcées | Terminé sans modèle génératif |
| Interface arabe de droite à gauche | Terminé, à faire relire par un locuteur natif |

## Espace administrateur

| Fonction | État |
|---|---|
| Tableau de bord : indicateurs, tâches, services, activité récente | Terminé |
| Catalogue central des 20 fiches, par administration et par statut | Terminé |
| Correction d'une fiche avec référence, justification et retour à l'original | Terminé |
| Validation, rejet, brouillon ; publication automatique | Terminé |
| Validation groupée des 14 fiches prêtes | Terminé |
| Preuve d'origine ligne par ligne et historique signé | Terminé |
| M1 : fiches officielles au format commun, import JSON, brouillons, ajouts internes | Terminé |
| M1 : extraction d'un PDF par modèle | Développé, **non testé avec un vrai modèle** |
| M2 : graphe, anomalies, boucles par administration, prérequis attestés | Terminé |
| M3 : qualité, conditions, lignes à relire, export CSV | Terminé |

## Limites

1. **Six fiches restent en attente.** Le portail coupe ou laisse ambiguës neuf de leurs lignes. Rien n'est inventé.
   L'application ne permet pas encore d'enregistrer la réponse de l'administration sur ces lignes.
2. **M2 n'affiche aucune boucle au départ**, car aucune fiche officielle ne déclare de prérequis. Un administrateur
   peut en attester un avec sa référence et son extrait.
3. **Reconnaissance des pièces.** Un document inhabituel n'est reconnu que si son titre ressemble à l'intitulé
   officiel. Sinon il est « non vérifiable ». L'authenticité n'est jamais contrôlée.
4. **Session.** Recharger la page déconnecte et efface les fichiers déposés. Les résumés enregistrés restent.
5. **Usage local.** Les données ne sont pas chiffrées sur le disque. Les comptes de démonstration ne conviennent pas à
   une mise en ligne.
6. **Droits.** Les mentions légales d'Idarati interdisent de reproduire ses textes sans autorisation écrite.
   L'application garde des libellés courts et des liens.
7. **Arabe.** Seuls les titres officiels viennent du portail. Les pièces sont libellées en français.
