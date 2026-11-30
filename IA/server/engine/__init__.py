"""Moteur de réponse et garde-fous d'Allô Tantie (rôle 2).

Le moteur ne génère jamais de texte : il choisit une fiche relue ou une phrase
enregistrée, et passe la main à une conseillère en cas de danger ou de doute.

Utilisation par le serveur : voir server/engine/moteur.py.
"""

from .modeles import Decision, Element, EtatAppel
from .moteur import Moteur

__all__ = ["Decision", "Element", "EtatAppel", "Moteur"]
