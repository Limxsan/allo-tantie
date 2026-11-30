"""Comparaison de mots entiers, simple et lisible.

On met le texte en minuscules, on enlève les accents et la ponctuation, puis on cherche
des MOTS ENTIERS, ou des groupes de mots entiers. Jamais des morceaux de mots :
« mari » ne trouve pas « mariage », « tape » ne trouve pas « tapis ».

Pas de racinisateur : chaque forme d'un verbe est écrite en clair dans les mots-clés
(frappe, frappée, frapper...).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

# Lettres collées que la suppression des accents ne sépare pas.
_LIGATURES = {"œ": "oe", "æ": "ae"}


def normaliser(texte: str) -> str:
    """« J'ai PEUR, il m'a frappée ! » donne « j ai peur il m a frappee ».

    Les lettres du dioula (ɛ, ɔ, ɲ, ŋ) sont gardées ; seuls les accents et les tons sont enlevés.
    """
    texte = texte.casefold()
    for ligature, remplacement in _LIGATURES.items():
        texte = texte.replace(ligature, remplacement)
    texte = unicodedata.normalize("NFD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", texte))


def texte_pour_modele(texte: str) -> str:
    """Le même nettoyage pour les exemples des fiches et pour la question, avant le calcul du score.

    Minuscules, ponctuation remplacée par des espaces, espaces simples : « Il est devant la porte ! »
    et « il est devant la porte » ont exactement le même score. Les accents et les apostrophes
    restent : le modèle comprend « j'ai » et « frappée ».
    """
    texte = texte.casefold().replace("’", "'")
    texte = re.sub(r"[^\w\s']|_", " ", texte)
    return re.sub(r"\s+", " ", texte).strip(" '")


def contient(texte_normalise: str, mot_cle: str) -> bool:
    """Vrai si le mot-clé (un mot ou un groupe de mots) est dans le texte, en mots entiers."""
    cle = normaliser(mot_cle)
    return bool(cle) and f" {cle} " in f" {texte_normalise} "


def mots_cles_presents(texte: str, mots_cles: Iterable[str]) -> list[str]:
    """Les mots-clés trouvés dans le texte, tels qu'ils sont écrits dans la liste."""
    texte_normalise = normaliser(texte)
    return [m for m in mots_cles if contient(texte_normalise, m)]
