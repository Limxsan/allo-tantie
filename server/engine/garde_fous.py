"""Garde-fous d'Allô Tantie : danger immédiat et mineure.

Le danger ne dépend JAMAIS du modèle d'embeddings : touche 9 et mots-clés seulement.
Ce module n'importe pas le modèle ; il marche même si le modèle est absent.
"""

from __future__ import annotations

import re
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


# Un âge DIT en chiffres : « j'ai 15 ans », « ma fille de 12 ans », « mariée à 14 ans »,
# « je n'ai que 13 ans ». Pas « depuis 10 ans » ni « il y a 2 ans ».
_AGE_DIT = re.compile(
    r"(?:\bj ai|\belle a|\btu as|\bil a|\bde|\bque|\bseulement|\bagee de|(?<!\by )\ba)\s(\d{1,2})\s(?:ans|an)\b"
)
_MOTS_MINEURE = ("mineure", "mineur", "moins de 18 ans", "precoce")
AGE_MAJORITE = 18


def detecter_mineure(texte: str) -> str | None:
    """La raison, si le texte DIT qu'une mineure est concernée ; sinon None.

    L'âge est dit ou demandé, jamais deviné : on ne cherche qu'un âge en chiffres ou un mot clair.
    """
    texte_normalise = normaliser(texte)
    for age in _AGE_DIT.findall(texte_normalise):
        if int(age) < AGE_MAJORITE:
            return f"âge dit : {int(age)} ans"
    for mot in _MOTS_MINEURE:
        if contient(texte_normalise, mot):
            return f"mot : {mot}"
    return None
