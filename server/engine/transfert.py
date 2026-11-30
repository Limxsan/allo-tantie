"""Le transfert vers la console de l'écoutante : un JSON au format FIXÉ par la fiche projet.

Jamais de numéro de téléphone, jamais le texte de la question, jamais d'audio.
Le résumé est construit avec des gabarits (langue, fiches données, priorité),
jamais par génération libre, et seulement si la femme a dit oui (P-CONS, touche 1).
La priorité est une suggestion, avec son motif : l'écoutante décide.
"""

from __future__ import annotations

import datetime as dt

from .donnees import Base
from .modeles import EtatAppel

# L'ordre et les noms des clés sont fixés avec le rôle 3 (console) : ne pas changer.
CLES_TRANSFERT = (
    "id_appel", "langue", "region_dite", "theme", "priorite_suggeree", "motif_priorite",
    "fiches_donnees", "consentement_resume", "resume", "horodatage",
)
MOTIF_MINEURE = "mineure signalée : orienter aussi vers le 116"
NOMS_LANGUES = {"dioula": "dioula", "fr": "français"}


def priorite_et_motif(etat: EtatAppel) -> tuple[str, str]:
    """Priorité suggérée et son motif, à partir de ce qui s'est passé pendant l'appel."""
    if etat.priorite == "urgente":
        return "urgente", etat.motif_priorite or "danger signalé"
    if etat.mineure:
        return "urgente", MOTIF_MINEURE
    return "normale", etat.motif_transfert or "demande de transfert"


def construire_resume(etat: EtatAppel, base: Base, priorite: str, motif: str) -> str:
    """Au plus 5 lignes, toutes écrites à partir de gabarits fixes."""
    if etat.fiches_donnees:
        fiches = ", ".join(f"{i} ({base.fiches[i].titre})" for i in etat.fiches_donnees)
    else:
        fiches = "aucune"
    lignes = [
        f"Langue de l'appel : {NOMS_LANGUES.get(etat.langue, etat.langue)}.",
        f"Fiches déjà écoutées : {fiches}.",
        f"Priorité suggérée : {priorite} ({motif}).",
    ]
    if etat.mineure:
        lignes.append("Une mineure est concernée : penser au 116.")
    lignes.append("Elle a accepté que ce résumé vous soit transmis.")
    return "\n".join(lignes)


def construire_transfert(etat: EtatAppel, base: Base, consentement: bool, maintenant: dt.datetime | None = None) -> dict:
    """Le JSON envoyé à la console. resume vaut None si la femme n'a pas dit oui."""
    priorite, motif = priorite_et_motif(etat)
    maintenant = maintenant or dt.datetime.now().astimezone()
    return {
        "id_appel": etat.id_appel,
        "langue": etat.langue,
        "region_dite": etat.region_dite,
        "theme": etat.theme or "inconnu",
        "priorite_suggeree": priorite,
        "motif_priorite": motif,
        "fiches_donnees": list(etat.fiches_donnees),
        "consentement_resume": bool(consentement),
        "resume": construire_resume(etat, base, priorite, motif) if consentement else None,
        "horodatage": maintenant.isoformat(timespec="seconds"),
    }
