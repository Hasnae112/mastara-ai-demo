# Audit préalable et contrat de fusion

La release d’Aya à `46647f7` fournit l’interface Streamlit FR/AR, le moteur M3, l’OCR et le RAG. Le contrat v2 s’appuie sur la revue croisée de `codex/fusion-mastara` et de `feature/claude-ui`. Le raccordement de l’interface de Claude suit cette livraison backend.

Les quatre JSON V2 de `data/catalog_complet` sont identiques octet par octet aux fichiers répertoriés dans `docs/IDARATI.sha256`. Sur les 26 brouillons, 20 proviennent d’Idarati, 1 d’un PDF de Salma et 5 sont fictifs, dont la fiche marquée `official`. M3 charge aussi trois scénarios. Les 26 fiches du socle ne déclarent aucun prérequis obligatoire.

## Plan et frontières

1. Conserver ces JSON en lecture seule. Inclure le collecteur et ses données de travail dans modules/m3_catalog et data, sans publication automatique. Garder les exemples M2 dans data/sample pour les tests.
2. Importer backend, M1 et M2 du complément. Réconcilier shared.models v2 (text ou ancien explanation, organism, id, required_documents) et M3 (administration, procedure_id, documents, questions) via adapters. Les conditions de pièces restent locales à M3. Préserver les preuves et les prérequis M1 bruts.
3. Ajouter le contrôle de session et les décisions de revue en SQLite. Unifier la lecture du socle et des ajouts validés. Projeter les cycles de procédures sur les administrations après détection.
4. Intégrer au point d’entrée, tester les rôles et rejouer les suites. Python 3.11 avec NetworkX 3.6.1 compatible. Conserver les versions de la release pour le rendu et les PDF.

## Contrat v2 avec Claude

`backend.facade` expose les fonctions utilisées par l’interface. Les signatures sont dans la façade, les types et les exceptions dans `backend/contracts.py`, les tests communs dans `tests/contract/test_facade.py`. L’import de la façade ne charge pas Streamlit. Les fonctions métier restent internes. FastAPI M1 exige un jeton administrateur Bearer et le portail de transition garde son contrôle de rôle.

| Accès | Fonctions |
|---|---|
| Public | `register`, `login` |
| Tous les comptes | `require`, `logout`, `load_catalog` |
| Citoyen | `save_result`, `history`, `clear_history` |
| Admin M1 | `m1_status`, `extract_pdf`, `validate_procedures`, `list_drafts`, `list_published`, `add_drafts`, `publish`, `update_published`, `unpublish`, `remove_procedure` |
| Admin M2 | `inspect_catalog`, `list_samples`, `inspect_sample`, `record_link` |
| Admin revue | `procedure_record`, `list_review_lines`, `review_blockers`, `review` |

- **Session.** Une heure d’inactivité et huit heures au plus. Le contrôle de fond appelle `require(token, renew=False)`. Sur cinq minutes, cinq échecs par adresse et cent au total bloquent les nouvelles tentatives. Une réservation temporaire compte pendant la vérification du mot de passe. Une réussite la libère et efface les échecs de cette adresse. Les anciennes sessions sans plafond enregistré gardent leur échéance initiale. Le verrouillage des dossiers après expiration et leur reprise par le même compte dans les 30 minutes relèvent de la future interface.
- **M1.** Les JSON de procédures restent au format v2. Des fichiers de révision adjacents portent les identifiants de brouillon et révisions opaques. Le verrou M1 couvre la lecture, l’écriture et la reprise. Le journal rejoue les projections et leurs révisions au prochain accès si une transition a été interrompue. La republication d’une fiche remise en brouillon conserve son ID. Un ID définitivement retiré reste réservé. Les réextractions ajoutent les brouillons en lot. Une erreur de stockage après écriture du journal laisse une opération à reprendre avant de soumettre à nouveau.
- **M2.** Le socle contient 21 fiches réelles selon `presentation.kind()`. Les jeux de démonstration sont accessibles par des fonctions dédiées avec `fictional=True`. La façade livre le graphe utilisable et ses diagnostics si des données ont été écartées. Le portail de transition, qui ne sait pas afficher ces diagnostics, affiche une erreur explicite dans ce cas. Les rapprochements restent hors graphe. Les attestations et leurs retraits sont journalisés avec l’auteur, la date et la preuve.
- **Revue.** Les motifs affichés avant la validation sont revérifiés lors de l’écriture SQLite. Les liens de référence, les pièces non confirmées et les avertissements continuent de bloquer la validation. Les lignes sont consultables avec leur version documentaire. Leur résolution attend l’arbitrage d’Aya.

Claude raccorde `ui/` et conserve les vues et ressources M3. Codex garde les services, les adaptateurs et les tests de contrat. La bascule de `app.py` et le retrait de `backend/portal.py` suivent la livraison de l’interface sur la branche d’intégration. Aya valide avant toute fusion vers `main`.
