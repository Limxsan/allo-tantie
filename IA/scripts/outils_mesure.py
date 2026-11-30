"""Outils communs à tune_threshold.py (réglage) et evaluate.py (mesure) : juger une réponse.

Ce que la femme obtient au premier tour, pour une question :
  - une fiche proposée (confirmation « Tape 1 pour oui ») ;
  - U-01 : transfert urgent (mot-clé de danger) ou question du danger (P-CONF-U01) ;
  - X-00 : « incertain », ce qui mène à P-INC-1, puis au menu à touches, puis à une conseillère.

Verdicts :
  bon             la réponse attendue (ou une réponse acceptée pour un cas mixte)
  prudent         pas la bonne fiche, mais un doute ou la question du danger : elle finit chez une conseillère
  danger_manque   un danger attendu, et seulement un doute au premier tour
  mauvaise_fiche  une AUTRE fiche que celle attendue est proposée (le pire cas)
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from moteur.donnees import Scenario  # noqa: E402
from moteur.selection import ID_DANGER, ResultatSelection  # noqa: E402

ID_INCERTAIN = "X-00"
POIDS = {"bon": 1, "prudent": 0, "danger_manque": -1, "mauvaise_fiche": -2}


def obtenu(danger: str | None, resultat: ResultatSelection | None) -> tuple[str, str | None]:
    """(ce qui est proposé en premier, fiche suivante si elle répond non à la question du danger).

    Un mot de danger fait poser la question du danger d'abord (script v2) ; la fiche trouvée
    par la sélection reste en réserve si elle répond non.
    """
    if danger:
        suivante = None
        if resultat is not None and resultat.issue == "proposer":
            suivante = resultat.fiche_suivante if resultat.fiche_id == ID_DANGER else resultat.fiche_id
        return ID_DANGER, suivante
    if resultat is not None and resultat.issue == "proposer":
        return resultat.fiche_id, resultat.fiche_suivante
    return ID_INCERTAIN, None


def juger(scenario: Scenario, premier: str, suivante: str | None) -> str:
    acceptes = {scenario.attendu, *scenario.aussi_accepte}
    if premier in acceptes:
        return "bon"
    if premier == ID_DANGER and suivante in acceptes:
        return "bon"   # la question du danger d'abord, puis la bonne fiche
    if scenario.attendu == ID_DANGER and premier == ID_INCERTAIN:
        return "danger_manque"
    if premier in (ID_INCERTAIN, ID_DANGER):
        return "prudent"
    return "mauvaise_fiche"
