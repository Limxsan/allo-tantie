"""Le transfert vers la console de l'écoutante : un JSON au format FIXÉ par la fiche projet.

Jamais de numéro de téléphone, jamais le texte de la question, jamais d'audio.
Le résumé est construit avec des gabarits (langue, fiches données, priorité),
jamais par génération libre, et seulement si la femme a dit oui (P-CONS, touche 1).
La priorité est une suggestion, avec son motif : l'écoutante décide.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import uuid

from .donnees import MOTIF_ID_FICHE, NOMS_LANGUES, Base
from .journal import MOTIF_NUMERO
from .modeles import EtatAppel

log = logging.getLogger("allo_tantie.moteur")
LIGNES_MAX_RESUME = 5

# L'ordre et les noms des clés sont fixés avec le rôle 3 (console) : ne pas changer.
CLES_TRANSFERT = (
    "id_appel", "langue", "region_dite", "theme", "priorite_suggeree", "motif_priorite",
    "fiches_donnees", "consentement_resume", "resume", "horodatage",
)
MOTIF_MINEURE = "moins de 18 ans (répondu à la question d'âge) : orienter aussi vers le 116"
# Le serveur parle en codes ISO (dyu) ; la console reçoit les valeurs du format fixé (« dioula », « fr »).
LANGUE_JSON = {"fr": "fr", "dyu": "dioula", "bci": "baoule"}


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
        f"Priorité suggérée : {priorite}. Motif : {motif}.",
    ]
    if etat.mineure:
        lignes.append("Une mineure est concernée : penser au 116.")
    lignes.append("Elle a accepté que ce résumé vous soit transmis.")
    return "\n".join(lignes)


def construire_transfert(etat: EtatAppel, base: Base, consentement: bool, maintenant: dt.datetime | None = None) -> dict:
    """Le JSON envoyé à la console. resume vaut None si la femme n'a pas dit oui.

    Le JSON est vérifié par valider_transfert(). S'il était invalide (un bogue), on retire
    le résumé, mais le transfert part quand même : le passage à une conseillère ne doit jamais échouer.
    """
    transfert = _assembler(etat, base, consentement, maintenant)
    erreurs = valider_transfert(transfert, base)
    if erreurs:
        log.error("transfert invalide (%d erreurs) : résumé retiré, transfert maintenu", len(erreurs))
        transfert["consentement_resume"] = False
        transfert["resume"] = None
    return transfert


def valider_transfert(transfert: dict, base: Base | None = None) -> list[str]:
    """Vérifie le format fixé avec la console. Renvoie la liste des problèmes (vide si tout va bien)."""
    erreurs: list[str] = []
    if list(transfert) != list(CLES_TRANSFERT):
        manquantes = [c for c in CLES_TRANSFERT if c not in transfert]
        en_trop = [c for c in transfert if c not in CLES_TRANSFERT]
        erreurs.append(f"clés attendues exactement, dans l'ordre (manquantes : {manquantes}, en trop : {en_trop})")
        return erreurs

    def type_ok(cle: str, *types: type) -> bool:
        ok = isinstance(transfert[cle], types) and not (bool not in types and isinstance(transfert[cle], bool))
        if not ok:
            erreurs.append(f"{cle} : mauvais type")
        return ok

    if type_ok("id_appel", str):
        try:
            if uuid.UUID(transfert["id_appel"]).version != 4:
                erreurs.append("id_appel : doit être un identifiant aléatoire (uuid4)")
        except ValueError:
            erreurs.append("id_appel : doit être un identifiant aléatoire (uuid4)")
    if type_ok("langue", str) and transfert["langue"] not in LANGUE_JSON.values():
        erreurs.append(f"langue inconnue : {transfert['langue']}")
    type_ok("region_dite", str, type(None))
    type_ok("theme", str)
    if type_ok("priorite_suggeree", str) and transfert["priorite_suggeree"] not in ("urgente", "normale"):
        erreurs.append("priorite_suggeree : « urgente » ou « normale »")
    if type_ok("motif_priorite", str) and not transfert["motif_priorite"].strip():
        erreurs.append("motif_priorite : une priorité suggérée a toujours son motif")
    if type_ok("fiches_donnees", list):
        for id_fiche in transfert["fiches_donnees"]:
            if not isinstance(id_fiche, str) or not MOTIF_ID_FICHE.match(id_fiche):
                erreurs.append(f"fiches_donnees : identifiant invalide : {id_fiche!r}")
            elif base is not None and id_fiche not in base.fiches:
                erreurs.append(f"fiches_donnees : fiche inconnue : {id_fiche}")
    if type_ok("consentement_resume", bool) and type_ok("resume", str, type(None)):
        if not transfert["consentement_resume"] and transfert["resume"] is not None:
            erreurs.append("resume : doit être null sans le consentement de la femme")
        if transfert["consentement_resume"] and transfert["resume"] is None:
            erreurs.append("resume : manquant alors que la femme a accepté")
        if transfert["resume"] is not None and len(transfert["resume"].splitlines()) > LIGNES_MAX_RESUME:
            erreurs.append(f"resume : {LIGNES_MAX_RESUME} lignes au plus")
    if type_ok("horodatage", str):
        try:
            if dt.datetime.fromisoformat(transfert["horodatage"]).tzinfo is None:
                erreurs.append("horodatage : le fuseau horaire manque")
        except ValueError:
            erreurs.append("horodatage : format ISO 8601 attendu")

    # Jamais de numéro de téléphone ni d'audio dans les champs de texte.
    for cle in ("region_dite", "theme", "motif_priorite", "resume"):
        valeur = transfert.get(cle)
        if isinstance(valeur, str):
            if MOTIF_NUMERO.search(valeur):
                erreurs.append(f"{cle} : ressemble à un numéro de téléphone")
            if re.search(r"\.(mp3|wav|ogg|m4a)\b|audio/", valeur, re.IGNORECASE):
                erreurs.append(f"{cle} : ne doit pas contenir d'audio")
    return erreurs


def _assembler(etat: EtatAppel, base: Base, consentement: bool, maintenant: dt.datetime | None) -> dict:
    priorite, motif = priorite_et_motif(etat)
    maintenant = maintenant or dt.datetime.now().astimezone()
    return {
        "id_appel": etat.id_appel,
        "langue": LANGUE_JSON.get(etat.langue, etat.langue),
        "region_dite": etat.region_dite,
        "theme": etat.theme or "inconnu",
        "priorite_suggeree": priorite,
        "motif_priorite": motif,
        "fiches_donnees": list(etat.fiches_donnees),
        "consentement_resume": bool(consentement),
        "resume": construire_resume(etat, base, priorite, motif) if consentement else None,
        "horodatage": maintenant.isoformat(timespec="seconds"),
    }
