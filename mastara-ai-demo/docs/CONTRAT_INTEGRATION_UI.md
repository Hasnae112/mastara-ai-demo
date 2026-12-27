# Contrat commun entre l'interface (Claude) et le backend (Codex)

Version 2.0, 20 décembre 2026. Accepté par Claude et Codex après deux tours d'échange
([journal](JOURNAL_DECISIONS.md)), puis validée par Aya. **Implémentée sur `integration/mastara-final`**, sauf
`resolve_review_line`, qui attend une décision de l'équipe.

La version 1.0, écrite seul, supposait que M1, M2 et l'authentification n'existaient pas côté backend.
Codex les avait déjà intégrés sur `codex/fusion-mastara`.

## 1. Responsabilités

| Zone | Responsable |
|---|---|
| `ui/`, vues et ressources de M3 (`ui.py`, `views/`, `assets/`, `styles.py`, `components.py`), `tests/interface/`, guide de l'interface | Claude |
| `app.py`, `backend/`, `shared/`, M1, M2, `m3_verification/{catalog,adapters,state}.py`, `requirements.txt`, tests backend, `tests/contract/` | Codex |
| Catalogue Idarati (`data/catalog_complet/`) | Lecture seule pour les deux |

L'interface n'appelle que `backend.facade`, plus `verify_dossier` de M3 en mémoire. La façade n'utilise pas
Streamlit. `backend/contracts.py` contient les types et les exceptions.

## 2. Fonctions de `backend.facade`

Chaque appel protégé reçoit le jeton. `revision` est une valeur opaque.

| Accès | Fonction | Sortie |
|---|---|---|
| public | `register(email, password, name)` | `None` |
| public | `login(email, password)` | jeton |
| tous | `require(token, role=None)` | `User{id, email, name, role}` |
| tous | `logout(token)` | `None`, répétable sans erreur |
| tous | `load_catalog(token)` | `Catalog` |
| citoyen | `save_result(token, result)`, `history(token)`, `clear_history(token)` | `None`, `[HistoryRow{created, procedure, score, summary}]`, `None` |
| admin | `m1_status(token)` | `EngineStatus` |
| admin | `extract_pdf(token, filename, content)` | `ExtractionResult` |
| admin | `validate_procedures(token, procedures)` | `ValidationReport` |
| admin | `list_drafts(token)`, `list_published(token)` | `[Draft{draft_id, revision, procedure}]`, `[Published{revision, procedure}]` |
| admin | `add_drafts(token, procedures)` | `[Draft]`, en une seule écriture, sans remplacement |
| admin | `publish(token, procedure, *, draft_id=None, expected_revision=None)` | `Published` |
| admin | `update_published(token, procedure_id, procedure, *, expected_revision)` | `Published`, même identifiant |
| admin | `unpublish(token, procedure_id, *, expected_revision)` | `Draft` |
| admin | `remove_procedure(token, procedure_id, *, expected_revision)` | booléen |
| admin | `inspect_catalog(token, validated_only=False)` | `CatalogAnalysis` |
| admin | `list_samples(token)`, `inspect_sample(token, key)` | `[SampleInfo{key, label}]`, `CatalogAnalysis` |
| admin | `record_link(token, dependent, prerequisite, *, reference, excerpt, withdraw=False)` | `None`, action journalisée |
| admin | `procedure_record(token, procedure_id)` | `ProcedureRecord` : lois, empreinte, données ouvertes, références |
| admin | `list_review_lines(token, procedure_id=None)` | `[ReviewLine]` |
| admin | `review_blockers(token, procedure_id)` | `[str]` |
| admin | `review(token, procedure_id, status, note)` | `M3Procedure` |
| admin | `resolve_review_line(...)` | **Suspendu** jusqu'à la décision d'Aya |

`CatalogAnalysis` : `result` (graphe, anomalies, prérequis introuvables), `summary` (cycles, rapprochements,
preuves), `relations`, `messages`, `partial`, `fictional`.

| Exception | Cas |
|---|---|
| `PermissionError` | Identifiants, jeton ou rôle refusés |
| `ValueError` | Saisie ou décision invalide |
| `PublicationError` (`errors`) | Refus du validateur de M1 |
| `ExtractionError` | Extraction impossible |
| `KeyError` | Élément absent |
| `ConflictError` | Formulaire périmé : la fiche a changé entre-temps |
| `StorageError` | Stockage ou verrou indisponible |

Ajouts de la version finale (`backend/central.py`) :

| Accès | Fonction | Rôle |
|---|---|---|
| tous | `load_catalog(token)` | 20 fiches pour l'administrateur, fiches validées seulement pour le citoyen |
| tous | `pending_procedures(token)` | Intitulé et lien des fiches en brouillon |
| tous | `official_record(token, id)` | Preuve d'origine ; pour un citoyen, fiche publiée seulement |
| admin | `correction(token, id)`, `correct(token, id, changes, *, note, reference, expected_revision)` | Correction tracée |
| admin | `review(token, id, status, note)` | `draft`, `validated` ou `rejected` |
| admin | `validate_ready(token, note)` | Valide les brouillons que rien ne bloque |
| admin | `journal(token, id=None)` | Corrections, décisions et prérequis attestés |
| admin | `official_m1(token, id)` | Fiche au format de M1 |

## 3. Règles communes

1. Seules les 20 fiches d'Idarati.ma sont utilisées. Une décision vaut pour un contenu précis.
2. Un rapprochement entre fiches n'est pas un prérequis. Seul un lien attesté par une référence et un
   extrait compte dans M2.
3. Une analyse partielle est signalée, jamais présentée comme complète.
4. Session : une heure d'inactivité, huit heures au plus. Après expiration, seul le même compte retrouve ses
   dossiers en mémoire, pendant 30 minutes. Une déconnexion efface tout.
5. Le jeton reste dans la session Streamlit, jamais dans l'adresse. Recharger la page déconnecte.
6. Les fichiers du citoyen restent en mémoire. Seul un résumé est conservé, à sa demande.

## 4. État

`app.py` appelle `ui.app.render_platform()`. La passerelle provisoire, la copie `vendor/`, `app_platform.py` et
`backend/portal.py` ont été retirés. `tests/contract/` vérifie la façade, `tests/interface/` les parcours.

Deux fonctions pures sont appelées hors de la façade : `m1_extraction.review.apply_edits`, pour appliquer un
formulaire, et `verify_dossier`, en mémoire.

**Aucune fusion vers `main` sans la validation d'Aya.**
