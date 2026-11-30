"""Filtre de journalisation : aucun texte de question, aucun numéro, aucun contenu dans les journaux.

Règles, dans l'ordre :
1. Seules les erreurs techniques passent (niveau WARNING et plus). Le reste est jeté.
2. Les valeurs texte glissées dans un message (« %s ») sont remplacées par [masqué],
   sauf les identifiants sûrs du moteur (J-01, P-CONF-J01, demo, dioula...).
3. Toute suite de 6 chiffres ou plus (un numéro de téléphone) devient [numéro masqué].
4. Le message d'une exception est masqué (il peut contenir des données). On garde son type
   et l'endroit du code (fichier, ligne, fonction), sans recopier les lignes de code source.
   Seule exception : ErreurDonnees, dont le message ne parle que des fichiers.

Installation : appeler installer_filtre() une fois au démarrage, APRÈS la configuration
des journaux (uvicorn compris).
"""

from __future__ import annotations

import logging
import re
import traceback

from .donnees import ErreurDonnees

MASQUE = "[masqué]"
MASQUEMOTIF_NUMERO = "[numéro masqué]"

MOTIF_NUMERO = re.compile(r"\+?\d(?:[\s.\-]?\d){5,}")
_JETON_SUR = re.compile(
    r"^(?:[A-Z]-\d{2}|P-[A-Z0-9]+(?:-[A-Z0-9]+)*|S-\d{3}"
    r"|demo|production|fr|dioula|embeddings|mots_cles|urgente|normale"
    r"|[A-Z][A-Za-z]*(?:Error|Exception|Exit))$"   # nom d'une exception, sans son message
)


def masquer_numeros(texte: str) -> str:
    return MOTIF_NUMERO.sub(MASQUEMOTIF_NUMERO, texte)


def _valeur_sure(valeur: object) -> object:
    if valeur is None or isinstance(valeur, (bool, int, float)):
        return valeur  # les nombres longs sont masqués ensuite, comme des numéros
    if isinstance(valeur, str) and _JETON_SUR.match(valeur):
        return valeur
    return MASQUE


class FiltreConfidentialite(logging.Filter):
    """À poser sur chaque handler de journaux. Modifie le message avant qu'il soit écrit."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno < logging.WARNING:
            return False
        args = record.args
        if isinstance(args, dict):
            args = {cle: _valeur_sure(v) for cle, v in args.items()}
        elif isinstance(args, tuple):
            args = tuple(_valeur_sure(v) for v in args)
        try:
            message = str(record.msg) % args if args else str(record.msg)
        except (TypeError, ValueError, KeyError):
            message = str(record.msg)
        record.msg = masquer_numeros(message)
        record.args = None
        if record.exc_info and record.exc_info[0] is not None:
            type_exception, exception, pile = record.exc_info
            detail = str(exception) if isinstance(exception, ErreurDonnees) else MASQUE
            endroits = "".join(
                f'  File "{e.filename}", line {e.lineno}, in {e.name}\n' for e in traceback.extract_tb(pile)
            )
            record.exc_text = masquer_numeros(
                f"Traceback (most recent call last):\n{endroits}{type_exception.__name__}: {detail}"
            )
            record.exc_info = None
        record.stack_info = None
        return True


def installer_filtre() -> FiltreConfidentialite:
    """Pose le filtre sur tous les handlers existants (racine, uvicorn, dernier recours)."""
    filtre = FiltreConfidentialite()
    handlers = set(logging.getLogger().handlers)
    for journal in logging.Logger.manager.loggerDict.values():
        if isinstance(journal, logging.Logger):
            handlers.update(journal.handlers)
    if logging.lastResort is not None:
        handlers.add(logging.lastResort)
    for handler in handlers:
        if not any(isinstance(f, FiltreConfidentialite) for f in handler.filters):
            handler.addFilter(filtre)
    return filtre
