"""Analyse des procédures avant toute agrégation administrative."""
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import networkx as nx

from backend.accounts import require, database
from backend.contracts import CatalogAnalysis, SampleInfo, StorageError
from modules.m2_analyse.analyzer import run_analysis
from modules.m2_analyse.condition_detector import get_interval, procedures_are_related
from modules.m3_verification.adapters import to_shared_procedure
from backend import official
from modules.m3_verification.presentation import kind
from shared.models import Anomaly, AnomalySeverity, AnomalyType, Procedure, Source


def summarize(result):
    graph = result.graph
    groups = defaultdict(list)
    cycles = []
    relations = nx.DiGraph()

    def agency(key):
        return graph.nodes[key]["procedure"].organism or None

    for left, right in graph.edges:
        a, b = agency(left), agency(right)
        if a and b:
            relations.add_edge(a, b)
            relations[a][b].setdefault("links", []).append((left, right))

    for anomaly in result.anomalies:
        if anomaly.type != AnomalyType.CIRCULAR_DEPENDENCY:
            continue
        ids = anomaly.procedure_ids
        path = ids + ids[:1]
        edges = list(zip(path, path[1:]))
        if not edges or not all(graph.has_edge(*e) for e in edges):
            raise ValueError("Cycle sans preuve dans le graphe.")
        known = sorted({agency(i) for i in ids if agency(i)})
        missing = [i for i in ids if not agency(i)]
        kind = ("interadministratif" if len(known) > 1 else
                "indéterminé" if missing else "interne")
        for name in known:
            groups[name].append(anomaly.id)
        cycles.append(dict(id=anomaly.id, type=kind, chemin=path, administrations=known,
                           sans_administration=missing, preuves=anomaly.evidence))
        for left, right in edges:
            a, b = agency(left), agency(right)
            if a and b:
                relations[a][b]["cycle"] = True
    return {"cycles": cycles, "par_administration": dict(groups)}, relations


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _items(catalog, messages):
    by_id = {}
    for item in catalog.procedures:
        if kind(item) == "fictional":
            continue
        try:
            proc = to_shared_procedure(item)
            documents = [d for d in item.documents if d.condition]
            for condition, document in zip(proc.conditions, documents, strict=True):
                if get_interval(condition):  # deux pièces au choix ne se contredisent pas
                    condition.field = f"{condition.field} ({document.document_id})"
            if item.source_url:
                proc.source.filename = str(item.source_url)
        except (TypeError, ValueError) as error:
            messages.append(f"Socle : {item.procedure_id} ignorée ({type(error).__name__}).")
            continue
        by_id[proc.id] = proc
    return by_id


def _condition_anomalies(items):
    """Une condition doit renvoyer à une question de sa fiche et à une réponse proposée."""
    found = []
    for item in items:
        questions = {q.id: q for q in item.questions}
        for document in item.documents:
            condition = document.condition
            if condition is None:
                continue
            question = questions.get(condition.field)
            values = condition.value if isinstance(condition.value, list) else [condition.value]
            unknown = question and question.options and not set(map(str, values)) <= set(map(str, question.options))
            if question and not unknown:
                continue
            found.append(Anomaly(
                id=f"ANOM_PIECE_{len(found) + 1:03d}", type=AnomalyType.CONDITION_CONFLICT,
                severity=AnomalySeverity.MEDIUM, procedure_ids=[item.procedure_id],
                description=(f"La pièce « {document.name} » dépend d'une "
                             + ("réponse que la question ne propose pas." if question else
                                "question absente de la fiche.")),
                evidence=[f"{condition.field} = {', '.join(map(str, values))}"],
                source=Source(filename=str(item.source_url)) if item.source_url else None))
    return found


def _controls(result, selected):
    """Ce que M2 a réellement pu contrôler, et pourquoi le reste est impossible.

    Un contrôle n'est « effectué » que si au moins une comparaison a eu lieu.
    """
    def control(name, count, done, impossible):
        return {"controle": name, "effectue": count > 0, "compares": count, "detail": done if count else impossible}

    graph, total = result.graph, len(selected)
    conditions = [c for p in selected for c in p.conditions]
    numeric = {p.id: sum(get_interval(c) is not None for c in p.conditions) for p in selected}
    pairs = sum(n * (n - 1) // 2 for n in numeric.values()) + sum(
        numeric[a.id] * numeric[b.id] for a, b in combinations(selected, 2)
        if numeric[a.id] and numeric[b.id] and procedures_are_related(graph, a.id, b.id))
    announced = sum(p.deadline_days is not None for p in selected)
    timed = sum(p.deadline_days is not None and p.processing_days is not None for p in selected)
    dated = [(p.id, d.id) for p in selected for d in p.required_documents if d.validity_days is not None]
    repeated = sum(n > 1 for n in Counter(dated).values())
    links = graph.number_of_edges() + len(result.unresolved_prerequisites)
    return [
        control("Boucles entre procédures", links, f"{links} prérequis suivi(s) de bout en bout.",
                "Aucune fiche ne déclare de prérequis : aucune boucle ne peut être cherchée."),
        control("Cohérence des conditions de pièces", len(conditions),
                f"{len(conditions)} condition(s) comparée(s) aux questions et aux réponses de leur fiche.",
                "Aucune pièce n'est soumise à une condition."),
        control("Conditions incompatibles", pairs, f"{pairs} comparaison(s) de valeurs chiffrées.",
                f"{len(conditions)} condition(s) reçue(s), mais aucune valeur chiffrée à comparer dans une même "
                "fiche ou entre des procédures liées."),
        control("Délais dépassés", timed, f"{timed} fiche(s) sur {total} avec un délai annoncé et une durée réelle.",
                f"{announced} délai(s) annoncé(s) sur {total}, mais aucune durée réelle de traitement n'est publiée."),
        control("Durées de validité contradictoires", repeated,
                f"{repeated} pièce(s) citée(s) plusieurs fois avec une durée.",
                f"{len(dated)} durée(s) relevée(s), mais aucune pièce n'est citée deux fois dans la même fiche."),
    ]


def _rapprochements(path, graph, by_id, messages):
    if path is None:
        return []
    metadata = path.with_name(path.name.replace("procedures", "metadata", 1))
    try:
        rows = _read_json(metadata)["relations"]
        if not isinstance(rows, list):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        messages.append(f"{metadata.name} : rapprochements indisponibles.")
        return []
    matches = []
    for row in rows:
        if not isinstance(row, dict):
            messages.append(f"{metadata.name} : rapprochement ignoré, format invalide.")
            continue
        left, right = row.get("related_procedure_id"), row.get("procedure_id")
        if not isinstance(left, str) or not isinstance(right, str):
            messages.append(f"{metadata.name} : rapprochement ignoré, identifiants invalides.")
            continue
        if left in graph and right in graph and row.get("evidence"):
            matches.append({
                **row, "origine": by_id[left].name, "destination": by_id[right].name,
                "administration_origine": by_id[left].organism,
                "administration_destination": by_id[right].organism,
            })
    return matches


def _analyze_catalog(validated_only=False):
    catalog = official.catalog()
    messages = list(catalog.messages)
    if catalog.path is None and not messages:
        messages.append("Catalogue principal indisponible.")
    by_id = _items(catalog, messages)
    if not by_id:
        raise ValueError(" ".join(["Aucune procédure analysable.", *messages]))
    with database() as db:
        links = [dict(row) for row in db.execute("SELECT * FROM links")]
    active = []
    for link in links:
        proc = by_id.get(link["dependent"])
        if proc is None or link["prerequisite"] not in by_id:
            continue
        active.append(link)
        if link["prerequisite"] not in proc.prerequisites:
            proc.prerequisites.append(link["prerequisite"])
    items = list(by_id.values())
    selected = [p for p in items if not validated_only or p.status.value == "validated"]
    result = run_analysis(selected, catalog=items)
    kept = {p.id for p in selected}
    result.anomalies.extend(_condition_anomalies([p for p in catalog.procedures if p.procedure_id in kept]))
    summary, relations = summarize(result)
    summary["controles"] = _controls(result, selected)
    summary["rapprochements"] = _rapprochements(catalog.path, result.graph, by_id, messages)
    summary["justificatifs"] = [link for link in active if link["dependent"] in result.graph]
    return CatalogAnalysis(result, summary, relations, messages, bool(messages), False)


def inspect_catalog(token, validated_only=False):
    """Adaptation du résultat pour le portail historique."""
    require(token, "admin")
    analysis = _analyze_catalog(validated_only)
    if analysis.partial:
        # Le portail historique n'affiche pas ces diagnostics.
        raise ValueError("Analyse partielle : " + " ".join(analysis.messages))
    return analysis.result, {
        **analysis.summary, "messages": analysis.messages, "partial": analysis.partial,
    }, analysis.relations


_SAMPLES = Path(__file__).resolve().parents[1] / "data" / "sample"
_SAMPLE_LABELS = {
    "procedures_cycle_test": "Démonstration : boucle entre deux procédures",
    "procedures_demo_integration": "Démonstration : délais et parcours",
    "procedures_missing_test": "Démonstration : prérequis introuvable",
    "procedures_test": "Démonstration : parcours sans anomalie",
}


def _list_samples() -> list[SampleInfo]:
    return [{"key": key, "label": label} for key, label in _SAMPLE_LABELS.items()
            if (_SAMPLES / f"{key}.json").is_file()]


def _inspect_sample(key: str) -> CatalogAnalysis:
    if key not in _SAMPLE_LABELS:
        raise KeyError(key)
    try:
        rows = _read_json(_SAMPLES / f"{key}.json")
    except FileNotFoundError:
        raise KeyError(key) from None
    except (OSError, ValueError) as error:
        raise StorageError("Jeu de démonstration illisible.") from error
    if not isinstance(rows, list) or not rows:
        raise ValueError("Jeu de démonstration vide ou invalide.")
    result = run_analysis([Procedure.model_validate(row) for row in rows])
    summary, relations = summarize(result)
    summary.update(rapprochements=[], justificatifs=[], controles=[])
    return CatalogAnalysis(result, summary, relations, [], False, True)


def record_link(token, dependent, prerequisite, reference, excerpt, withdraw=False):
    """Conserve l'historique des attestations, y compris après leur retrait."""
    author = require(token, "admin")["id"]
    if not withdraw:
        if dependent == prerequisite:
            raise ValueError("Une procédure ne peut pas être son propre prérequis.")
        reference, excerpt = reference.strip(), excerpt.strip()
        if not reference or not excerpt:
            raise ValueError("Une référence et un extrait sont nécessaires.")
        inspection = _analyze_catalog()
        if dependent not in inspection.result.graph or prerequisite not in inspection.result.graph:
            raise ValueError("Les deux procédures doivent être analysables.")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if withdraw:
            old = db.execute("SELECT reference,excerpt FROM links WHERE dependent=? AND prerequisite=?",
                             (dependent, prerequisite)).fetchone()
            if old is None:
                return
            reference, excerpt = old
            db.execute("DELETE FROM links WHERE dependent=? AND prerequisite=?", (dependent, prerequisite))
        else:
            db.execute("""INSERT OR REPLACE INTO links
                (dependent,prerequisite,reference,excerpt,author) VALUES(?,?,?,?,?)""",
                       (dependent, prerequisite, reference, excerpt, author))
        db.execute("""INSERT INTO link_events
            (dependent,prerequisite,action,reference,excerpt,author) VALUES(?,?,?,?,?,?)""",
                   (dependent, prerequisite, "withdraw" if withdraw else "attest", reference, excerpt, author))
