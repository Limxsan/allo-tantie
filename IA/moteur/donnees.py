"""Chargement et validation des données du moteur d'Allô Tantie.

Données lues :
- data/fiches/*.yaml           une fiche par fichier
- data/phrases.yaml            les petites phrases du parcours (accueil, confirmation, transfert...)
- data/danger_keywords_*.txt   les mots-clés de danger
- tests/scenarios.yaml         les questions de test (pour l'évaluation)

Règle : une donnée mal formée arrête le chargement AU DÉMARRAGE, avec un message
qui dit quel fichier et quel champ corriger. Jamais d'erreur surprise pendant un appel.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]   # le dossier IA/
RACINE_DEPOT = RACINE.parent                    # la racine du dépôt : .env, models/, app-web/
DOSSIER_DATA = RACINE / "data"
FICHIER_SCENARIOS = RACINE / "tests" / "scenarios.yaml"

THEMES = {"droits", "demarches", "urgence", "orientation", "secours"}
ACTIONS = {"menu", "transfert", "transfert_urgent"}

# 9 = danger et # = sortie rapide marchent partout : aucun menu ne peut les redéfinir.
# 0 = conseillère peut apparaître dans un menu, mais seulement vers « transfert ».
TOUCHES_RESERVEES = {"9", "#"}
TOUCHES_DE_MENU = {"0", "1", "2", "3", "4", "5", "6", "7", "8"}

# Fiches dont le moteur a besoin pour ses garde-fous.
FICHES_OBLIGATOIRES = ("U-01", "X-00")

# Phrases du parcours, toutes nécessaires : les 18 du script de la locutrice (version 2, avec
# P-LANG bilingue en tête ; P-VERIF retiré le 30/11), plus P-ATTENTE, jouée par le serveur.
CODES_PHRASES = (
    "P-LANG", "P-ACC-1", "P-ECO-1", "P-ECO-2", "P-EMO-PEUR", "P-EMO-NEUTRE",
    "P-CONF-J01", "P-CONF-J04", "P-CONF-A01", "P-AGE", "P-CONF-U01",
    "P-INC-1", "P-INC-2", "P-CONS", "P-TRF-1", "P-TRF-URG", "P-FIN-1", "P-SORTIE",
    "P-ATTENTE",
)
# Le seul menu où 0 ne mène pas à la conseillère : le choix de la langue (0 français, 1 dioula).
MENU_DE_LANGUE = "P-LANG"

# Codes de langue : la norme ISO 639-3, comme le serveur et les dossiers d'audio (audio/dyu/...).
LANGUES = ("fr", "dyu", "bci")
NOMS_LANGUES = {"fr": "français", "dyu": "dioula", "bci": "baoulé"}
_ALIAS_LANGUES = {"dioula": "dyu", "baoule": "bci", "baoulé": "bci", "francais": "fr", "français": "fr"}


def code_langue(langue: str) -> str:
    """« dioula » ou « dyu » donnent « dyu ». Une langue inconnue donne « fr » (avec repli audio sûr)."""
    langue = (langue or "").strip().lower()
    langue = _ALIAS_LANGUES.get(langue, langue)
    return langue if langue in LANGUES else "fr"

# Formats des identifiants : ils servent aussi à construire les noms des audios,
# donc rien d'autre que des lettres, des chiffres et des tirets.
MOTIF_ID_FICHE = re.compile(r"^[A-Z]-\d{2}$")
MOTIF_CODE_PHRASE = re.compile(r"^P-[A-Z0-9]+(-[A-Z0-9]+)*$")
MOTIF_ID_SCENARIO = re.compile(r"^S-\d{3}$")
# commun : un audio qui ne dépend pas de la langue (P-LANG, bilingue).
MOTIF_CHEMIN_AUDIO = re.compile(r"^audio/(fr|dyu|bci|commun)/[A-Za-z0-9-]+\.(mp3|wav)$")

LANGUES_SCENARIO = {"fr", "dyu"}
TYPES_SCENARIO = {"droits", "danger", "hors_sujet", "mixte", "mineure"}
AUTEURS = {"equipe", "externe"}
JEUX = {"reglage", "mesure"}

NUL = type(None)

# Schéma d'une fiche : nom du champ -> types acceptés. TOUS ces champs doivent être présents
# (une valeur peut être null quand c'est permis, mais le champ ne peut pas manquer).
CHAMPS_FICHE: dict[str, tuple[type, ...]] = {
    "id": (str,),
    "id_fiche_projet": (str, NUL),
    "titre": (str,),
    "theme": (str,),
    "cas_demo": (int,),
    "danger": (bool,),
    "gravite": (int,),
    "selection_par_texte": (bool,),
    "phrase_confirmation": (str, NUL),
    "demande_age": (bool,),
    "texte_fr": (str,),
    "sous_titre_dioula_fr": (str, NUL),
    "exemples": (list,),
    "mots_cles": (list,),
    "mots_cles_dioula": (list,),
    "source": (str,),
    "date_redaction": (dt.date,),
    "date_revue": (dt.date, NUL),
    "relu_par": (str, NUL),
    "action": (str,),
    "menu": (dict,),
    "audio_fr": (str,),
    "audio_dioula": (str,),
}
CHAMPS_FICHE_FACULTATIFS: dict[str, tuple[type, ...]] = {"note": (str,), "a_verifier": (str,)}

CHAMPS_PHRASE: dict[str, tuple[type, ...]] = {
    "code": (str,),
    "texte_fr": (str,),
    "ton": (str, NUL),
    "audio_dioula": (str,),
    "sous_titre_dioula_fr": (str, NUL),
    "menu": (dict,),
}

CHAMPS_SCENARIO: dict[str, tuple[type, ...]] = {
    "id": (str,),
    "langue": (str,),
    "question": (str,),
    "attendu": (str,),
    "type": (str,),
    "auteur": (str,),
    "jeu": (str,),
}
CHAMPS_SCENARIO_FACULTATIFS: dict[str, tuple[type, ...]] = {
    "origine": (str,),
    "aussi_accepte": (list,),
    "aveugle": (bool,),   # false = une donnée du moteur a été écrite après lecture de ce scénario
    "note": (str,),
}


class ErreurDonnees(Exception):
    """Une fiche, une phrase ou un scénario est mal formé. Le message dit où et pourquoi."""


@dataclass(frozen=True)
class Fiche:
    """Une fiche relue (ou de démonstration) : la seule chose que Tantie peut dire en réponse."""

    id: str
    id_fiche_projet: str | None
    titre: str
    theme: str
    cas_demo: int                  # 0 = garde-fou ou secours
    danger: bool
    gravite: int                   # sert quand une question mélange deux cas : la plus grave gagne
    selection_par_texte: bool      # False = jamais choisie par le modèle (seulement par touche ou garde-fou)
    phrase_confirmation: str | None
    demande_age: bool              # True : Tantie DEMANDE l'âge (P-AGE) avant de lire la fiche
    texte_fr: str
    sous_titre_dioula_fr: str | None
    exemples: tuple[str, ...]      # pour les embeddings, JAMAIS pour mesurer
    mots_cles: tuple[str, ...]
    mots_cles_dioula: tuple[str, ...]
    source: str
    date_redaction: dt.date
    date_revue: dt.date | None
    relu_par: str | None           # None = fiche de démonstration non relue
    action: str
    menu: dict[str, str]
    audio_fr: str
    audio_dioula: str
    note: str | None = None
    a_verifier: str | None = None

    @property
    def relue(self) -> bool:
        return self.relu_par is not None


@dataclass(frozen=True)
class Phrase:
    """Une petite phrase du parcours, enregistrée par la locutrice."""

    code: str
    texte_fr: str
    ton: str | None
    audio_dioula: str
    sous_titre_dioula_fr: str | None
    menu: dict[str, str]


@dataclass(frozen=True)
class Base:
    """Tout ce que le moteur a le droit de dire, chargé et vérifié."""

    fiches: dict[str, Fiche]
    phrases: dict[str, Phrase]
    danger_fr: tuple[str, ...]
    danger_dioula: tuple[str, ...]
    mots_vagues: tuple[str, ...] = ()   # mots-clés qui ne comptent pas comme indice (data/mots_vagues.txt)


@dataclass(frozen=True)
class Scenario:
    """Une question de test et la fiche attendue."""

    id: str
    langue: str
    question: str
    attendu: str
    type: str
    auteur: str
    jeu: str
    origine: str | None = None
    aussi_accepte: tuple[str, ...] = ()
    aveugle: bool = True   # False : le moteur a été ajusté après lecture de ce scénario (dit dans le rapport)
    note: str | None = None


# ---------------------------------------------------------------- outils de vérification

_NOMS_TYPES = {
    str: "texte", int: "nombre entier", bool: "true ou false", list: "liste",
    dict: "menu {touche: valeur}", dt.date: "date AAAA-MM-JJ", NUL: "null",
}


def _bon_type(valeur: object, types: tuple[type, ...]) -> bool:
    # En Python, True est aussi un entier : on refuse true là où on attend un nombre.
    if isinstance(valeur, bool) and bool not in types:
        return False
    return isinstance(valeur, types)


def _verifier_champs(
    donnees: object,
    obligatoires: dict[str, tuple[type, ...]],
    facultatifs: dict[str, tuple[type, ...]],
    ou: str,
) -> list[str]:
    """Renvoie les erreurs de structure : champ manquant, champ inconnu, mauvais type."""
    if not isinstance(donnees, dict):
        return [f"{ou} : le contenu doit être une suite de champs « nom: valeur »"]
    erreurs = []
    tous = {**obligatoires, **facultatifs}
    for nom in obligatoires:
        if nom not in donnees:
            erreurs.append(f"{ou} : champ obligatoire manquant : {nom}")
    for nom, valeur in donnees.items():
        if nom not in tous:
            erreurs.append(f"{ou} : champ inconnu : {nom} (faute de frappe ?)")
        elif not _bon_type(valeur, tous[nom]):
            attendu = " ou ".join(_NOMS_TYPES.get(t, t.__name__) for t in tous[nom])
            erreurs.append(f"{ou} : le champ {nom} a un mauvais type (attendu : {attendu})")
    return erreurs


def _verifier_liste_de_textes(donnees: dict, nom: str, ou: str) -> list[str]:
    if all(isinstance(x, str) and x.strip() for x in donnees[nom]):
        return []
    return [f"{ou} : {nom} doit être une liste de textes non vides"]


def _verifier_menu(menu: dict, ou: str, zero_conseillere: bool = True) -> list[str]:
    """zero_conseillere=False : seulement le menu de langue P-LANG (0 = français, avant l'accueil)."""
    erreurs = []
    for touche, cible in menu.items():
        if not isinstance(touche, str):
            erreurs.append(f"{ou} : dans le menu, écrire la touche entre guillemets : '{touche}'")
        elif touche in TOUCHES_RESERVEES:
            erreurs.append(f"{ou} : la touche {touche} est réservée (9 = danger, # = sortie) et ne peut pas être dans un menu")
        elif touche not in TOUCHES_DE_MENU:
            erreurs.append(f"{ou} : touche de menu inconnue : {touche}")
        elif touche == "0" and cible != "transfert" and zero_conseillere:
            erreurs.append(f"{ou} : la touche 0 mène toujours à « transfert » (conseillère)")
        if not isinstance(cible, str):
            erreurs.append(f"{ou} : la cible de la touche {touche} doit être un texte")
    return erreurs


def _verifier_chemin_audio(chemin: str, nom: str, ou: str) -> list[str]:
    if MOTIF_CHEMIN_AUDIO.match(chemin):
        return []
    return [f"{ou} : {nom} doit ressembler à audio/<langue>/CODE.mp3 (reçu : {chemin})"]


def _lire_yaml(fichier: Path) -> object:
    try:
        with fichier.open(encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        raise ErreurDonnees(f"fichier introuvable : {fichier}") from None
    except yaml.YAMLError as e:
        raise ErreurDonnees(f"{fichier.name} : YAML illisible ({e})") from None


# ---------------------------------------------------------------- fiches

def _verifier_fiche(d: dict, ou: str) -> list[str]:
    """Vérifie les valeurs d'une fiche dont la structure est déjà correcte."""
    erreurs = []
    if not MOTIF_ID_FICHE.match(d["id"]):
        erreurs.append(f"{ou} : id invalide : {d['id']} (format attendu : J-01)")
    if d["theme"] not in THEMES:
        erreurs.append(f"{ou} : theme inconnu : {d['theme']} (possibles : {', '.join(sorted(THEMES))})")
    if d["action"] not in ACTIONS:
        erreurs.append(f"{ou} : action inconnue : {d['action']} (possibles : {', '.join(sorted(ACTIONS))})")
    if d["danger"] != (d["action"] == "transfert_urgent"):
        erreurs.append(f"{ou} : danger: true va toujours avec action: transfert_urgent, et inversement")
    if not d["texte_fr"].strip():
        erreurs.append(f"{ou} : texte_fr est vide")
    for nom in ("exemples", "mots_cles", "mots_cles_dioula"):
        erreurs += _verifier_liste_de_textes(d, nom, ou)
    if d["selection_par_texte"] and (not d["exemples"] or d["phrase_confirmation"] is None):
        erreurs.append(f"{ou} : une fiche choisie par le texte doit avoir des exemples et une phrase_confirmation")
    erreurs += _verifier_menu(d["menu"], ou)
    erreurs += _verifier_chemin_audio(d["audio_fr"], "audio_fr", ou)
    erreurs += _verifier_chemin_audio(d["audio_dioula"], "audio_dioula", ou)
    return erreurs


def charger_fiches(dossier: Path = DOSSIER_DATA / "fiches") -> dict[str, Fiche]:
    """Lit toutes les fiches YAML du dossier. Lève ErreurDonnees avec la liste des problèmes."""
    fichiers = sorted(dossier.glob("*.yaml"))
    if not fichiers:
        raise ErreurDonnees(f"aucune fiche trouvée dans {dossier}")
    fiches: dict[str, Fiche] = {}
    erreurs: list[str] = []
    for fichier in fichiers:
        d = _lire_yaml(fichier)
        e = _verifier_champs(d, CHAMPS_FICHE, CHAMPS_FICHE_FACULTATIFS, fichier.name)
        if not e:
            e = _verifier_fiche(d, fichier.name)
        if not e and fichier.stem != d["id"]:
            e = [f"{fichier.name} : le fichier doit s'appeler {d['id']}.yaml, comme l'id de la fiche"]
        if not e and d["id"] in fiches:
            e = [f"{fichier.name} : id en double : {d['id']}"]
        if e:
            erreurs += e
            continue
        fiches[d["id"]] = Fiche(
            **{
                **d,
                "exemples": tuple(d["exemples"]),
                "mots_cles": tuple(d["mots_cles"]),
                "mots_cles_dioula": tuple(d["mots_cles_dioula"]),
                "menu": dict(d["menu"]),
            }
        )
    if erreurs:
        raise ErreurDonnees("\n".join(erreurs))
    return fiches


# ---------------------------------------------------------------- phrases

def charger_phrases(fichier: Path = DOSSIER_DATA / "phrases.yaml") -> dict[str, Phrase]:
    """Lit data/phrases.yaml. Toutes les phrases de CODES_PHRASES doivent y être."""
    contenu = _lire_yaml(fichier)
    if not isinstance(contenu, dict) or not isinstance(contenu.get("phrases"), list):
        raise ErreurDonnees(f"{fichier.name} : il faut une liste sous la clé « phrases: »")
    phrases: dict[str, Phrase] = {}
    erreurs: list[str] = []
    for i, d in enumerate(contenu["phrases"], start=1):
        ou = f"{fichier.name}, phrase n° {i}"
        e = _verifier_champs(d, CHAMPS_PHRASE, {}, ou)
        if not e:
            ou = f"{fichier.name}, {d['code']}"
            if not MOTIF_CODE_PHRASE.match(d["code"]):
                e.append(f"{ou} : code invalide (format attendu : P-XXX-1)")
            if d["code"] in phrases:
                e.append(f"{ou} : code en double")
            if not d["texte_fr"].strip():
                e.append(f"{ou} : texte_fr est vide")
            e += _verifier_menu(d["menu"], ou, zero_conseillere=d["code"] != MENU_DE_LANGUE)
            e += _verifier_chemin_audio(d["audio_dioula"], "audio_dioula", ou)
        if e:
            erreurs += e
            continue
        phrases[d["code"]] = Phrase(**{**d, "menu": dict(d["menu"])})
    manquantes = [c for c in CODES_PHRASES if c not in phrases]
    if manquantes and not erreurs:
        erreurs.append(f"{fichier.name} : phrases manquantes : {', '.join(manquantes)}")
    if erreurs:
        raise ErreurDonnees("\n".join(erreurs))
    return phrases


# ---------------------------------------------------------------- mots-clés de danger

def charger_mots_cles(fichier: Path) -> tuple[str, ...]:
    """Un mot-clé (ou groupe de mots) par ligne. Les lignes vides et les # commentaires sont ignorés.

    Le fichier doit exister, mais il peut être vide (cas du dioula pour l'instant).
    """
    try:
        lignes = fichier.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        raise ErreurDonnees(f"fichier introuvable : {fichier}") from None
    return tuple(l.strip() for l in lignes if l.strip() and not l.strip().startswith("#"))


# ---------------------------------------------------------------- tout ensemble

def charger_base(dossier_data: Path = DOSSIER_DATA) -> Base:
    """Charge fiches, phrases et mots-clés, puis vérifie qu'ils se tiennent entre eux."""
    fiches = charger_fiches(dossier_data / "fiches")
    phrases = charger_phrases(dossier_data / "phrases.yaml")
    danger_fr = charger_mots_cles(dossier_data / "danger_keywords_fr.txt")
    danger_dioula = charger_mots_cles(dossier_data / "danger_keywords_dioula.txt")
    mots_vagues = charger_mots_cles(dossier_data / "mots_vagues.txt")

    erreurs = []
    for id_fiche in FICHES_OBLIGATOIRES:
        if id_fiche not in fiches:
            erreurs.append(f"fiche obligatoire absente : {id_fiche}")
    if not danger_fr:
        erreurs.append("danger_keywords_fr.txt est vide : le garde-fou de danger ne peut pas marcher")
    for f in fiches.values():
        if f.phrase_confirmation is not None and f.phrase_confirmation not in phrases:
            erreurs.append(f"{f.id} : phrase_confirmation inconnue : {f.phrase_confirmation}")
        for touche, cible in f.menu.items():
            if cible != "transfert" and cible not in fiches:
                erreurs.append(f"{f.id} : la touche {touche} mène à une fiche inconnue : {cible}")
    for p in phrases.values():
        for touche, cible in p.menu.items():
            if cible not in {"oui", "non", "transfert", *LANGUES} and cible not in fiches:
                erreurs.append(f"{p.code} : la touche {touche} mène à une cible inconnue : {cible}")
    if erreurs:
        raise ErreurDonnees("\n".join(erreurs))
    return Base(fiches=fiches, phrases=phrases, danger_fr=danger_fr, danger_dioula=danger_dioula,
                mots_vagues=mots_vagues)


# ---------------------------------------------------------------- scénarios de test

def charger_scenarios(fichier: Path = FICHIER_SCENARIOS, fiches: dict[str, Fiche] | None = None) -> list[Scenario]:
    """Lit tests/scenarios.yaml. Si `fiches` est donné, vérifie que chaque fiche attendue existe."""
    contenu = _lire_yaml(fichier)
    if not isinstance(contenu, dict) or not isinstance(contenu.get("scenarios"), list):
        raise ErreurDonnees(f"{fichier.name} : il faut une liste sous la clé « scenarios: »")
    scenarios: list[Scenario] = []
    ids: set[str] = set()
    questions: set[str] = set()
    erreurs: list[str] = []
    for i, d in enumerate(contenu["scenarios"], start=1):
        ou = f"{fichier.name}, scénario n° {i}"
        e = _verifier_champs(d, CHAMPS_SCENARIO, CHAMPS_SCENARIO_FACULTATIFS, ou)
        if not e:
            ou = f"{fichier.name}, {d['id']}"
            if not MOTIF_ID_SCENARIO.match(d["id"]):
                e.append(f"{ou} : id invalide (format attendu : S-001)")
            if d["id"] in ids:
                e.append(f"{ou} : id en double")
            if not d["question"].strip():
                e.append(f"{ou} : question vide")
            elif d["question"].strip().casefold() in questions:
                e.append(f"{ou} : question en double")
            for nom, possibles in (("langue", LANGUES_SCENARIO), ("type", TYPES_SCENARIO), ("auteur", AUTEURS), ("jeu", JEUX)):
                if d[nom] not in possibles:
                    e.append(f"{ou} : {nom} inconnu : {d[nom]} (possibles : {', '.join(sorted(possibles))})")
            if d.get("aveugle") is False and not d.get("note"):
                e.append(f"{ou} : aveugle: false demande une note qui explique ce qui a été ajusté")
            if fiches is not None:
                for cible in [d["attendu"], *d.get("aussi_accepte", [])]:
                    if cible not in fiches:
                        e.append(f"{ou} : fiche attendue inconnue : {cible}")
            # On note l'id et la question même si le scénario a une autre erreur,
            # pour repérer aussi les doublons de scénarios mal remplis.
            ids.add(d["id"])
            questions.add(d["question"].strip().casefold())
        if e:
            erreurs += e
            continue
        scenarios.append(Scenario(**{**d, "aussi_accepte": tuple(d.get("aussi_accepte", ()))}))
    if erreurs:
        raise ErreurDonnees("\n".join(erreurs))
    return scenarios
