"""Convertit les données de départ en fichiers YAML lisibles par le moteur.

- fiches_demo.json             -> data/fiches/<id>.yaml   (une fiche par fichier)
- script_voix_maman_demo.txt   -> data/phrases.yaml       (les 16 phrases P-*, mot pour mot)

Les fichiers d'origine ne sont jamais modifiés. Un fichier YAML qui existe déjà
n'est pas écrasé (il a peut-être été relu ou corrigé à la main), sauf avec --force.

Usage :
    .venv\\Scripts\\python scripts/import_fiches.py           # crée ce qui manque
    .venv\\Scripts\\python scripts/import_fiches.py --force   # réécrit tout
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent
SOURCE_FICHES = RACINE / "fiches_demo.json"
SOURCE_PHRASES = RACINE / "script_voix_maman_demo.txt"
DOSSIER_FICHES = RACINE / "data" / "fiches"
FICHIER_PHRASES = RACINE / "data" / "phrases.yaml"

DATE_REDACTION = dt.date(2026, 11, 29)

# Lien avec la numérotation de la fiche projet (les id d'origine restent ceux des audios).
ID_FICHE_PROJET = {"J-01": "J-01", "J-02": "J-02", "J-04": "J-08", "A-01": "J-06", "U-01": None, "X-00": None}
THEME = {"J-01": "droits", "J-02": "demarches", "J-04": "droits", "A-01": "droits", "U-01": "urgence", "X-00": "secours"}
# Quand une question mélange deux cas, la fiche la plus grave gagne (décision d'équipe du 29/11).
GRAVITE = {"U-01": 4, "J-01": 3, "A-01": 2, "J-04": 1}
CONFIRMATION = {"J-01": "P-CONF-J01", "J-04": "P-CONF-J04", "A-01": "P-CONF-A01", "U-01": "P-CONF-U01"}
# Fiches que le modèle peut proposer à partir du texte, toujours avec une confirmation.
# U-01 : le modèle peut seulement faire poser P-CONF-U01 (« Tu es en danger là, maintenant ? ») ;
#        le transfert urgent vient de la touche 1, de la touche 9 ou d'un mot-clé (décision du 29/11).
# J-02 : jamais par le texte, seulement par la touche 1 après J-01.
SELECTION_PAR_TEXTE = {"J-01", "J-04", "A-01", "U-01"}
# Mots-clés ajoutés par l'équipe, absents du JSON d'origine (le JSON reste intact).
#
# Règle (29/11) : la recherche compare des MOTS ENTIERS, en minuscules et sans accents, jamais des
# morceaux de mots (« mari » ne trouve pas « mariage »). Donc chaque forme d'un verbe est écrite en clair.
# Pour J-04 et A-01, on n'ajoute que des formes de mots DÉJÀ dans la fiche, pour ne pas recopier
# le vocabulaire du jeu mesure. Ces ajouts ont été faits après lecture de ce jeu : le rapport le dit.
MOTS_CLES_AJOUTES = {
    "J-01": [
        "époux",  # ajouté après lecture du scénario S-001 du jeu mesure (signalé dans scenarios.yaml)
        "frappe", "frappé", "frappée", "frapper", "frappes",
        "tape", "tapé", "tapée", "taper",
        "bat", "bats", "battu", "battue", "battre",
        "cogne", "cogné", "cognée", "cogner",
        "gifle", "gifles", "giflé", "giflée", "gifler",
        "corrige", "corrigé", "corrigée", "corriger",
    ],
    "J-04": [
        "paye", "paie", "payé", "payée",            # payer
        "travaille", "travailles", "travaillé",     # travailler
        "mange", "mangé",                           # manger
        "vend", "vends", "vendre", "vendue",        # vendu
        "dépense", "papier", "salaires", "champs", "boutiques",
        "commerces", "écoles", "permissions", "ressource",
    ],
    "A-01": [
        "marie", "maries", "marié", "mariés", "mariées", "mariages",   # marier, mariée, mariage
        # Pas « épouse » : c'est aussi le nom (« son épouse »), fréquent quand une femme parle de coups.
        "épousé", "épousée",
        "fiancée", "fiancer",                       # fiancé
        "forcé", "forcée", "forcer",                # force
        "parent", "jeunes", "villages",
    ],
}

# Touches proposées par les phrases (le texte dit « Tape 1 pour oui, 2 pour non », etc.).
MENU_OUI_NON = {"1": "oui", "2": "non"}
MENUS_PHRASES = {
    "P-CONF-J01": MENU_OUI_NON,
    "P-CONF-J04": MENU_OUI_NON,
    "P-CONF-A01": MENU_OUI_NON,
    "P-CONF-U01": MENU_OUI_NON,
    "P-CONS": MENU_OUI_NON,
    "P-INC-2": {"1": "J-01", "2": "J-04", "3": "A-01", "0": "transfert"},
}

ENTETE_FICHE = """\
# Fiche Allô Tantie, créée par scripts/import_fiches.py depuis fiches_demo.json.
# Schéma vérifié par server/engine/donnees.py : un champ manquant bloque le démarrage.
# relu_par: null = fiche de démonstration non relue (refusée en mode production).
"""

ENTETE_PHRASES = """\
# Petites phrases du parcours d'Allô Tantie, reprises MOT POUR MOT du script
# de la locutrice (script_voix_maman_demo.txt) par scripts/import_fiches.py.
# texte_fr : ce que la locutrice a reçu à dire (sert au moteur et au sous-titre).
# sous_titre_dioula_fr : à remplir après l'enregistrement, avec ce qu'elle a VRAIMENT dit.
# menu : les touches que la phrase annonce.
"""

# Une ligne du script : « P-CONF-J01  [ton]  « texte » »
LIGNE_PHRASE = re.compile(r"^(P-[A-Z0-9-]+)\s+(?:\[([^\]]*)\]\s*)?«\s*(.+?)\s*»\s*$")


def convertir_fiche(source: dict) -> dict:
    """Transforme une fiche du JSON d'origine en fiche au format du moteur."""
    id_fiche = source["id"]
    if id_fiche not in THEME:
        print(f"  ATTENTION {id_fiche} : fiche nouvelle, vérifier theme, gravite et confirmation à la main")
    return {
        "id": id_fiche,
        "id_fiche_projet": ID_FICHE_PROJET.get(id_fiche),
        "titre": source["titre"],
        "theme": THEME.get(id_fiche, "droits"),
        "cas_demo": source["cas_demo"],
        "danger": source["danger"] == "oui",
        "gravite": GRAVITE.get(id_fiche, 0),
        "selection_par_texte": id_fiche in SELECTION_PAR_TEXTE,
        "phrase_confirmation": CONFIRMATION.get(id_fiche),
        "texte_fr": source["reponse_fr"],
        "sous_titre_dioula_fr": None,
        "exemples": source["exemples"],
        "mots_cles": source["mots_cles"] + [m for m in MOTS_CLES_AJOUTES.get(id_fiche, []) if m not in source["mots_cles"]],
        "mots_cles_dioula": source["mots_cles_dioula"],
        "source": source["source"] or "À VÉRIFIER",
        "date_redaction": DATE_REDACTION,
        "date_revue": None,
        "relu_par": None,
        "action": source["action"],
        "menu": source.get("menu", {}),
        "audio_fr": f"audio/{id_fiche}_fr.mp3",
        "audio_dioula": f"audio/{source['audio']}",
        **({"note": source["note"]} if source.get("note") else {}),
        **({"a_verifier": source["a_verifier"]} if source.get("a_verifier") else {}),
    }


def lire_phrases_script(chemin: Path = SOURCE_PHRASES) -> list[dict]:
    """Extrait les phrases P-* du script de la locutrice, texte exact entre « »."""
    phrases = []
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        m = LIGNE_PHRASE.match(ligne.strip())
        if m:
            code, ton, texte = m.groups()
            phrases.append({"code": code, "ton": ton, "texte_fr": texte})
    return phrases


def ecrire_yaml(chemin: Path, entete: str, contenu: object, force: bool) -> bool:
    if chemin.exists() and not force:
        print(f"  déjà là, non modifié : {chemin.relative_to(RACINE)}")
        return False
    texte = yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False, width=1000)
    chemin.write_text(entete + texte, encoding="utf-8")
    print(f"  écrit : {chemin.relative_to(RACINE)}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="réécrire les fichiers YAML qui existent déjà")
    args = parser.parse_args()

    print(f"Fiches depuis {SOURCE_FICHES.name}")
    DOSSIER_FICHES.mkdir(parents=True, exist_ok=True)
    for source in json.loads(SOURCE_FICHES.read_text(encoding="utf-8")):
        ecrire_yaml(DOSSIER_FICHES / f"{source['id']}.yaml", ENTETE_FICHE, convertir_fiche(source), args.force)

    print(f"Phrases depuis {SOURCE_PHRASES.name}")
    phrases = [
        {
            "code": p["code"],
            "texte_fr": p["texte_fr"],
            "ton": p["ton"],
            "audio_dioula": f"audio/{p['code']}_dioula.mp3",
            "sous_titre_dioula_fr": None,
            "menu": MENUS_PHRASES.get(p["code"], {}),
        }
        for p in lire_phrases_script()
    ]
    print(f"  {len(phrases)} phrases trouvées")
    ecrire_yaml(FICHIER_PHRASES, ENTETE_PHRASES, {"phrases": phrases}, args.force)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
