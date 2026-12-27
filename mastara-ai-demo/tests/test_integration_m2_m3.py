"""Test d'integration M2 <-> M3 : les procedures du catalogue M3 passent par M2.

Ignore automatiquement si le module M3 n'est pas present dans le depot.
"""

import pytest

pytest.importorskip("modules.m3_verification.adapters")

from modules.m2_analyse.analyzer import run_analysis  # noqa: E402
from modules.m3_verification.adapters import to_shared_procedure  # noqa: E402
from modules.m3_verification.catalog import load_demo  # noqa: E402
from shared.models import Procedure  # noqa: E402


def test_m3_catalog_procedures_respect_the_shared_contract():
    procedures = [to_shared_procedure(p) for p in load_demo().procedures]

    assert procedures
    assert all(isinstance(p, Procedure) for p in procedures)


def test_m2_can_analyse_the_m3_catalog():
    procedures = [to_shared_procedure(p) for p in load_demo().procedures]

    result = run_analysis(procedures)

    assert result.graph.number_of_nodes() == len(procedures)
    # M3 ne fournit pas de prerequis : aucune arete, aucun cycle
    assert result.graph.number_of_edges() == 0
    assert result.unresolved_prerequisites == []
