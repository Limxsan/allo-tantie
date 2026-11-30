"""Garde-fous d'Allô Tantie : touches réservées et mots de danger.

Le danger ne dépend JAMAIS du modèle d'embeddings : touche 9 et mots-clés seulement.
Ce module n'importe pas le modèle ; il marche même si le modèle est absent.

L'âge, lui, n'est jamais deviné ni déduit de la phrase : il est DEMANDÉ (P-AGE, script v2).
"""

from __future__ import annotations

from collections.abc import Iterable

from .texte import contient, normaliser

TOUCHE_DANGER = "9"
TOUCHE_CONSEILLERE = "0"
TOUCHE_SORTIE = "#"


def detecter_danger(texte: str, mots_danger: Iterable[str]) -> str | None:
    """Le premier mot-clé de danger trouvé (tel qu'écrit dans la liste), ou None.

    Exemple : « Il revient ce soir » donne « ce soir ».
    """
    texte_normalise = normaliser(texte)
    for mot in mots_danger:
        if contient(texte_normalise, mot):
            return mot
    return None
