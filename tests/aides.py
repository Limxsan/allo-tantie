"""Outils communs aux tests du parcours : un sélecteur factice et un moteur prêt à l'emploi."""

from __future__ import annotations

from server.engine.moteur import Moteur
from server.engine.selection import ResultatSelection

DEMO = {"ALLO_TANTIE_MODE": "demo"}
PRODUCTION = {"ALLO_TANTIE_MODE": "production"}


def proposer(fiche_id: str, suivante: str | None = None, score: float = 0.9) -> ResultatSelection:
    return ResultatSelection("proposer", fiche_id, suivante, score, "une fiche nettement devant", "embeddings")


INCERTAIN = ResultatSelection("incertain", None, None, 0.5, "sous le seuil", "embeddings")


class SelecteurFactice:
    """Renvoie un résultat préparé pour chaque question ; sinon « incertain ». Compte les appels."""

    mode = "embeddings"

    def __init__(self, reponses: dict[str, ResultatSelection] | None = None):
        self.reponses = reponses or {}
        self.appels = 0

    def selectionner(self, texte: str) -> ResultatSelection:
        self.appels += 1
        return self.reponses.get(texte, INCERTAIN)


def moteur_demo(reponses: dict | None = None, environ: dict | None = None, **kwargs) -> Moteur:
    return Moteur(environ=environ or DEMO, selecteur=SelecteurFactice(reponses), afficher=False, **kwargs)


def codes(decision) -> list[str]:
    """Les codes joués, dans l'ordre : ['P-EMO-NEUTRE', 'J-01']."""
    return [e.code for e in decision.a_jouer]
