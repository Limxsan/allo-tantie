"""Convertit les données de départ en fichiers YAML lisibles par le moteur.

Sources (jamais modifiées) :
- script_voix_maman_demo_v2.txt : les TEXTES (phrases P-* et réponses des fiches), version 2 du script,
                                  au tutoiement, J-02 en version prudente ; et les questions types ;
- fiches_demo.json              : titres, exemples de départ, mots-clés, cas de démo.
Résultat :
- data/fiches/<id>.yaml   (une fiche par fichier)
- data/phrases.yaml       (les phrases du parcours, mot pour mot)

Un fichier YAML qui existe déjà n'est pas écrasé (il a peut-être été relu ou corrigé à la main),
sauf avec --force.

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
SOURCE_SCRIPT = RACINE / "script_voix_maman_demo_v2.txt"
DOSSIER_FICHES = RACINE / "data" / "fiches"
FICHIER_PHRASES = RACINE / "data" / "phrases.yaml"

DATE_REDACTION = dt.date(2026, 11, 30)   # passage à la version 2 du script

# Lien avec la numérotation de la fiche projet (les id d'origine restent ceux des audios).
ID_FICHE_PROJET = {"J-01": "J-01", "J-02": "J-02", "J-04": "J-08", "A-01": "J-06", "U-01": None, "X-00": None}
THEME = {"J-01": "droits", "J-02": "demarches", "J-04": "droits", "A-01": "droits", "U-01": "urgence", "X-00": "secours"}
# Quand une question mélange deux cas, la fiche la plus grave gagne (décision d'équipe du 29/11).
GRAVITE = {"U-01": 4, "J-01": 3, "A-01": 2, "J-04": 1}
CONFIRMATION = {"J-01": "P-CONF-J01", "J-04": "P-CONF-J04", "A-01": "P-CONF-A01", "U-01": "P-CONF-U01"}
# Fiches que le modèle peut proposer à partir du texte, toujours avec une confirmation.
# U-01 : le modèle (ou un mot de danger) fait seulement poser P-CONF-U01 ; la touche 1 déclenche le transfert urgent.
# J-02 : jamais par le texte, seulement par la touche 1 après J-01.
SELECTION_PAR_TEXTE = {"J-01", "J-04", "A-01", "U-01"}
# Fiches avant lesquelles on DEMANDE l'âge (P-AGE). L'âge n'est jamais deviné (script v2).
DEMANDE_AGE = {"A-01"}

# Sources, telles que la version 2 du script les donne. « À VÉRIFIER » tant qu'un juriste n'a pas relu.
SOURCES = {
    "J-01": "À VÉRIFIER : loi n° 2021-894 du 21 décembre 2021 et Code pénal (loi n° 2019-574), articles exacts à confirmer",
    "J-02": "À VÉRIFIER : loi n° 2021-894 du 21 décembre 2021 (article 2, à confirmer)",
    "J-04": "Statistiques 2024 du MFFE (4 394 cas de déni de ressources sur 9 607 cas de VBG), citées par l'AIP le 27 novembre 2025",
    "A-01": "À VÉRIFIER : Code pénal (mariage forcé), âge légal du mariage (18 ans), service exact du 116",
    "U-01": "Consignes générales de sécurité, à faire valider par l'expert VBG",
    "X-00": "Règle de sécurité d'Allô Tantie : pas de fiche fiable, relais humain",
}
A_VERIFIER = {
    "J-02": "Version prudente. La version longue (24 heures, « pas besoin de plainte », « pas besoin de certificat ») "
            "n'est utilisée que si un juriste confirme chaque phrase.",
    "A-01": "Faire confirmer : l'article qui punit le mariage forcé, l'âge légal du mariage (18 ans), le service exact du 116.",
}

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
    "P-LANG": {"1": "fr", "2": "dyu"},
    "P-VERIF": {"1": "oui"},
    "P-CONF-J01": MENU_OUI_NON,
    "P-CONF-J04": MENU_OUI_NON,
    "P-CONF-A01": MENU_OUI_NON,
    "P-CONF-U01": MENU_OUI_NON,
    "P-AGE": MENU_OUI_NON,
    "P-CONS": MENU_OUI_NON,
    "P-INC-2": {"1": "J-01", "2": "J-04", "3": "A-01", "0": "transfert"},
}

# Phrases du serveur (rôle 1), qui ne sont pas dans le script de maman : audio français seulement.
# P-VERIF : rappel neutre, retiré de la démo, joué seulement avec ALLO_TANTIE_RAPPEL=1.
# P-ATTENTE : pendant la recherche.
PHRASES_SERVEUR = [
    {"code": "P-VERIF", "ton": "voix normale, neutre, comme une pub",
     "texte_fr": "Bonjour, ici le service client. Vous nous avez appelés tout à l'heure. Si c'est bien vous, tapez 1."},
    {"code": "P-ATTENTE", "ton": None, "texte_fr": "Je cherche pour vous, un petit instant."},
]

ENTETE_FICHE = """\
# Fiche Allô Tantie, créée par scripts/import_fiches.py (textes : script v2 ; mots-clés : fiches_demo.json).
# Schéma vérifié par moteur/donnees.py : un champ manquant bloque le démarrage.
# relu_par: null = fiche de démonstration non relue (refusée en mode production).
"""

ENTETE_PHRASES = """\
# Phrases du parcours d'Allô Tantie, reprises MOT POUR MOT de la version 2 du script de la locutrice
# (script_voix_maman_demo_v2.txt) par scripts/import_fiches.py, plus P-VERIF et P-ATTENTE (serveur).
# P-LANG (en tête) est bilingue : audio/fr/P-LANG (partie française), puis audio/dyu/P-LANG.mp3
# (partie dioula, voix de maman). P-VERIF ne sert qu'avec ALLO_TANTIE_RAPPEL=1.
# texte_fr : ce que la locutrice a reçu à dire (sert au moteur et au sous-titre).
# sous_titre_dioula_fr : à remplir après l'enregistrement, avec ce qu'elle a VRAIMENT dit.
# menu : les touches que la phrase annonce.
"""

# Une ligne du script : « P-CONF-J01  [ton]  « texte » » ou « J-01  [ton]  « texte » »
LIGNE_TEXTE = re.compile(r"^([A-Z]-\d{2}|P-[A-Z0-9-]+)\s+(?:\[([^\]]*)\]\s*)?«\s*(.+?)\s*»\s*$")
# Une ligne de questions types : « J-01 : phrase | phrase | ... »
LIGNE_QUESTIONS = re.compile(r"^([A-Z]-\d{2}) : (.+)$")


def lire_script(chemin: Path = SOURCE_SCRIPT) -> dict[str, dict]:
    """Tous les textes du script, par code : {"P-ACC-1": {"ton": ..., "texte_fr": ...}, "J-01": {...}}."""
    textes = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        m = LIGNE_TEXTE.match(ligne.strip())
        if m:
            code, ton, texte = m.groups()
            textes[code] = {"ton": ton, "texte_fr": texte}
    return textes


def lire_phrases_script(chemin: Path = SOURCE_SCRIPT) -> list[dict]:
    """Les phrases P-* du script, dans l'ordre : [{"code", "ton", "texte_fr"}]."""
    return [{"code": code, **t} for code, t in lire_script(chemin).items() if code.startswith("P-")]


def lire_questions_types(chemin: Path = SOURCE_SCRIPT) -> dict[str, list[str]]:
    """Les questions types, lues SEULEMENT dans la section « QUESTIONS TYPES » du script."""
    questions = {}
    dans_la_section = False
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("QUESTIONS TYPES"):
            dans_la_section = True
            continue
        m = LIGNE_QUESTIONS.match(ligne.strip())
        if dans_la_section and m:
            questions[m.group(1)] = [q.strip() for q in m.group(2).split("|") if q.strip()]
    return questions


def ajouter_sans_doublon(depart: list[str], ajouts: list[str]) -> list[str]:
    return depart + [x for x in ajouts if x not in depart]


def convertir_fiche(source: dict, textes: dict[str, dict], questions: dict[str, list[str]]) -> dict:
    """Une fiche au format du moteur : texte de la v2, mots-clés et exemples du JSON (+ questions types)."""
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
        "demande_age": id_fiche in DEMANDE_AGE,
        "texte_fr": textes[id_fiche]["texte_fr"],
        "sous_titre_dioula_fr": None,
        "exemples": ajouter_sans_doublon(source["exemples"], questions.get(id_fiche, [])),
        "mots_cles": ajouter_sans_doublon(source["mots_cles"], MOTS_CLES_AJOUTES.get(id_fiche, [])),
        "mots_cles_dioula": source["mots_cles_dioula"],
        "source": SOURCES.get(id_fiche) or source["source"] or "À VÉRIFIER",
        "date_redaction": DATE_REDACTION,
        "date_revue": None,
        "relu_par": None,
        "action": source["action"],
        "menu": source.get("menu", {}),
        "audio_fr": f"audio/fr/{id_fiche}.mp3",
        "audio_dioula": f"audio/dyu/{id_fiche}.mp3",
        **({"note": source["note"]} if source.get("note") else {}),
        **({"a_verifier": A_VERIFIER[id_fiche]} if id_fiche in A_VERIFIER else {}),
    }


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

    textes = lire_script()
    questions = lire_questions_types()
    print(f"Fiches depuis {SOURCE_FICHES.name} et {SOURCE_SCRIPT.name}")
    DOSSIER_FICHES.mkdir(parents=True, exist_ok=True)
    for source in json.loads(SOURCE_FICHES.read_text(encoding="utf-8")):
        fiche = convertir_fiche(source, textes, questions)
        ecrire_yaml(DOSSIER_FICHES / f"{source['id']}.yaml", ENTETE_FICHE, fiche, args.force)

    print(f"Phrases depuis {SOURCE_SCRIPT.name}")
    phrases = [
        {
            "code": p["code"],
            "texte_fr": p["texte_fr"],
            "ton": p["ton"],
            "audio_dioula": f"audio/dyu/{p['code']}.mp3",
            "sous_titre_dioula_fr": None,
            "menu": MENUS_PHRASES.get(p["code"], {}),
        }
        for p in [*lire_phrases_script(), *PHRASES_SERVEUR]
    ]
    print(f"  {len(phrases)} phrases trouvées")
    ecrire_yaml(FICHIER_PHRASES, ENTETE_PHRASES, {"phrases": phrases}, args.force)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
