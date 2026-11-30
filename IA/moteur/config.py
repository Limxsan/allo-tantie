"""Réglages du moteur : mode demo ou production, délai sans touche, seuil de sélection.

- Le mode et le délai viennent de variables d'environnement (fichier .env, ignoré par git).
- Le seuil et la marge viennent de data/config_moteur.yaml, écrit par scripts/tune_threshold.py.
  On ne les invente pas : sans ce fichier, aucune fiche n'est proposée par le texte
  (tout part vers « incertain », puis le menu à touches et la conseillère).
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .donnees import RACINE, RACINE_DEPOT

log = logging.getLogger("allo_tantie.moteur")

VARIABLE_MODE = "ALLO_TANTIE_MODE"
VARIABLE_DELAI = "ALLO_TANTIE_DELAI_S"
VARIABLE_MODELE = "ALLO_TANTIE_MODELE"
MODES = ("demo", "production")
MODE_PAR_DEFAUT = "production"   # choix sûr : sans réglage, une fiche non relue n'est jamais lue
DELAI_PAR_DEFAUT_S = 8.0
FICHIER_CONFIG = RACINE / "data" / "config_moteur.yaml"
DOSSIER_MODELE_PAR_DEFAUT = RACINE.parent / "models" / "multilingual-e5-small"


def charger_env(dossier: Path = RACINE_DEPOT) -> None:
    """Lit le fichier .env (un seul, à la racine du dépôt) s'il existe. Une variable déjà définie n'est pas écrasée."""
    load_dotenv(dossier / ".env", override=False)


def _valeur(environ: Mapping[str, str] | None, nom: str) -> str | None:
    environ = os.environ if environ is None else environ
    valeur = environ.get(nom)
    return None if valeur is None else valeur.strip()


def lire_mode(environ: Mapping[str, str] | None = None) -> str:
    """« demo » ou « production ». Absent ou inconnu : production."""
    valeur = (_valeur(environ, VARIABLE_MODE) or "").lower()
    return valeur if valeur in MODES else MODE_PAR_DEFAUT


def lire_delai(environ: Mapping[str, str] | None = None) -> float:
    """Secondes sans touche avant de reposer la question (8 par défaut, entre 3 et 60)."""
    valeur = _valeur(environ, VARIABLE_DELAI)
    if not valeur:
        return DELAI_PAR_DEFAUT_S
    try:
        delai = float(valeur.replace(",", "."))
    except ValueError:
        delai = math.nan
    if not 3 <= delai <= 60:
        log.warning("%s invalide : délai de %s s utilisé", VARIABLE_DELAI, DELAI_PAR_DEFAUT_S)
        return DELAI_PAR_DEFAUT_S
    return delai


def lire_dossier_modele(environ: Mapping[str, str] | None = None) -> Path:
    valeur = _valeur(environ, VARIABLE_MODELE)
    if not valeur:
        return DOSSIER_MODELE_PAR_DEFAUT
    chemin = Path(valeur)
    return chemin if chemin.is_absolute() else RACINE / chemin


def banniere_mode(environ: Mapping[str, str] | None = None) -> str:
    """Le grand cadre affiché au démarrage, pour que personne ne se trompe de mode le jour J."""
    valeur_lue = _valeur(environ, VARIABLE_MODE)
    mode = lire_mode(environ)
    if mode == "demo":
        lignes = [
            "ALLÔ TANTIE : MODE DÉMO",
            "Les fiches non relues sont lues, avec la mention « fiche de démonstration ».",
        ]
    else:
        lignes = [
            "ALLÔ TANTIE : MODE PRODUCTION",
            "Les fiches non relues sont REFUSÉES : l'appelante est passée à une conseillère.",
        ]
        if not valeur_lue:
            lignes.append(f"{VARIABLE_MODE} absent : production par défaut.")
            lignes.append(f"Pour la démo, mettre {VARIABLE_MODE}=demo dans le fichier .env")
        elif valeur_lue.lower() != "production":
            lignes.append(f"Valeur inconnue « {valeur_lue} » : production par défaut (valeurs : demo, production).")
    largeur = max(len(ligne) for ligne in lignes)
    cadre = "#" * (largeur + 4)
    return "\n".join([cadre, *(f"# {ligne.ljust(largeur)} #" for ligne in lignes), cadre])


def afficher_banniere(environ: Mapping[str, str] | None = None) -> None:
    print(banniere_mode(environ), flush=True)


# ---------------------------------------------------------------- seuil de sélection (écrit par tune_threshold.py)

@dataclass(frozen=True)
class ParametresSelection:
    """Réglages de la sélection de fiche. Valeurs réglées sur le jeu reglage, jamais sur le jeu mesure."""

    version: str              # « modele_seul » ou « modele_plus_mots_cles »
    seuil: float              # score minimum pour proposer une fiche
    marge: float              # écart minimum avec la 2e fiche
    bonus_mot_cle: float      # ajouté au score quand un mot-clé fort de la fiche est présent
    seuil_mots_cles: int      # repli sans modèle : nombre minimum de mots-clés forts
    marge_mots_cles: int      # repli sans modèle : écart minimum avec la 2e fiche
    regle: bool = True        # False = pas de fichier de réglage : rien n'est proposé par le texte
    regle_le: str | None = None
    # Seuil propre à la question du danger (U-01), plus bas que les autres : on préfère demander
    # « Tu es en danger ? » à tort plutôt que rater un danger. Infini = pas de seuil propre.
    seuil_danger: float = math.inf


# Sans réglage : un seuil impossible à atteindre. Rien n'est proposé par le texte ;
# les touches, le danger et la conseillère marchent quand même.
PARAMETRES_NON_REGLES = ParametresSelection(
    version="non_reglee", seuil=math.inf, marge=0.0, bonus_mot_cle=0.0,
    seuil_mots_cles=10**6, marge_mots_cles=0, regle=False,
)


def lire_parametres_selection(fichier: Path = FICHIER_CONFIG) -> ParametresSelection:
    """Lit data/config_moteur.yaml. Absent ou illisible : PARAMETRES_NON_REGLES (et un avertissement)."""
    try:
        contenu = yaml.safe_load(fichier.read_text(encoding="utf-8"))
        s = contenu["selection"]
        return ParametresSelection(
            version=str(s["version"]),
            seuil=float(s["seuil"]),
            marge=float(s["marge"]),
            bonus_mot_cle=float(s["bonus_mot_cle"]),
            seuil_mots_cles=int(s["seuil_mots_cles"]),
            marge_mots_cles=int(s["marge_mots_cles"]),
            regle_le=str((contenu.get("reglage") or {}).get("date", "")) or None,
            seuil_danger=float(s.get("seuil_danger", math.inf)),
        )
    except FileNotFoundError:
        log.warning("config_moteur.yaml absent : seuil non réglé, aucune fiche proposée par le texte")
    except (yaml.YAMLError, KeyError, TypeError, ValueError):
        log.warning("config_moteur.yaml illisible : seuil non réglé, aucune fiche proposée par le texte")
    return PARAMETRES_NON_REGLES
