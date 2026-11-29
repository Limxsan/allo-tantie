"""Réglages communs des tests : la racine du dépôt est importable (server.engine, scripts)."""

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from server.engine.donnees import Base, charger_base  # noqa: E402


@pytest.fixture(scope="session")
def base() -> Base:
    """Les vraies données du dépôt (fiches, phrases, mots-clés), chargées une fois."""
    return charger_base()
