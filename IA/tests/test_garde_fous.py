"""Étape 2 : mots entiers, danger, mineure, mode demo/production, filtre des journaux.

Données fictives uniquement : le numéro +225 00 00 00 00 00 n'existe pas.
"""

import io
import logging
import re
import subprocess
import sys

import pytest

from moteur import config, journal
from moteur.donnees import RACINE, ErreurDonnees, charger_scenarios
from moteur.garde_fous import detecter_danger
from moteur.texte import contient, mots_cles_presents, normaliser, texte_pour_modele

FAUX_NUMERO = "+225 00 00 00 00 00"


# ---------------------------------------------------------------- mots entiers

def test_normaliser_minuscules_sans_accents_ni_ponctuation():
    assert normaliser("J'ai PEUR, il m'a frappée !") == "j ai peur il m a frappee"
    assert normaliser("Aidez-moi… ma sœur") == "aidez moi ma soeur"


@pytest.mark.parametrize("variante", [
    "Il est en train de casser la porte.", "IL EST EN TRAIN DE CASSER LA PORTE !",
    "  il est en train de casser   la porte ?", "Il est en train de casser la porte…",
])
def test_texte_pour_modele_ignore_ponctuation_majuscules_et_espaces(variante):
    assert texte_pour_modele(variante) == "il est en train de casser la porte"


def test_texte_pour_modele_garde_accents_et_apostrophes():
    assert texte_pour_modele("J’ai 15 ans, on m'a mariée !") == "j'ai 15 ans on m'a mariée"


def test_normaliser_garde_les_lettres_du_dioula():
    assert normaliser("Sɔgɔma, ɲɛ") == "sɔgɔma ɲɛ"


@pytest.mark.parametrize(
    "texte, mot_cle, attendu",
    [
        ("Le mariage de ma sœur", "mari", False),     # jamais un morceau de mot
        ("J'ai acheté un tapis", "tape", False),
        ("Je suis en larmes", "arme", False),
        ("Il revient ce soir !", "ce soir", True),    # groupe de mots entiers
        ("Il revient demain soir", "ce soir", False),
        ("il m'a FRAPPÉE", "frappée", True),          # majuscules et accents ne comptent pas
        ("il m a frappee", "frappée", True),
        ("Aidez moi", "aidez-moi", True),
    ],
)
def test_comparaison_de_mots_entiers(texte, mot_cle, attendu):
    assert contient(normaliser(texte), mot_cle) is attendu


def test_mariage_et_tapis_ne_declenchent_pas_j01(base):
    mots_j01 = base.fiches["J-01"].mots_cles
    assert mots_cles_presents("Le mariage de ma sœur est samedi", mots_j01) == []
    assert mots_cles_presents("J'ai acheté un tapis au marché", mots_j01) == []


def test_les_formes_des_verbes_de_j01_sont_trouvees(base):
    mots_j01 = base.fiches["J-01"].mots_cles
    assert "frappe" in mots_cles_presents("Il me frappe", mots_j01)
    assert "tapée" in mots_cles_presents("Il m'a tapée", mots_j01)
    assert "battue" in mots_cles_presents("Il m'a battue hier", mots_j01)


# ---------------------------------------------------------------- danger

def test_il_revient_ce_soir_est_un_danger(base):
    assert detecter_danger("Il revient ce soir", base.danger_fr) == "ce soir"


@pytest.mark.parametrize(
    "texte",
    ["Il a pris un couteau", "Au secours !", "il veut me tuer", "Je saigne", "IL EST LÀ, AIDEZ-MOI"],
)
def test_mots_de_danger_detectes(base, texte):
    assert detecter_danger(texte, base.danger_fr) is not None


@pytest.mark.parametrize(
    "texte",
    ["Mon mari me frappe", "Il prend tout mon argent", "On veut me marier", "Je suis en larmes", "Quel est le prix du riz ?"],
)
def test_pas_de_danger_sans_mot_de_danger(base, texte):
    assert detecter_danger(texte, base.danger_fr) is None


def test_chaque_mot_de_la_liste_se_detecte_lui_meme(base):
    for mot in base.danger_fr:
        assert detecter_danger(f"Tantie, {mot}.", base.danger_fr) is not None, mot


def test_aucun_faux_danger_sur_les_scenarios_de_reglage(base):
    # Vérifié sur le jeu reglage seulement : les faux positifs du jeu mesure vont dans le rapport.
    reglage = [s for s in charger_scenarios(fiches=base.fiches) if s.jeu == "reglage" and s.attendu != "U-01"]
    faux = [(s.id, detecter_danger(s.question, base.danger_fr)) for s in reglage]
    assert [f for f in faux if f[1]] == []


def test_les_dangers_indirects_du_reglage_n_ont_aucun_mot_de_danger(base):
    """S-150 à S-159 servent à régler le seuil de la question du danger : le modèle seul doit les attraper."""
    indirects = [s for s in charger_scenarios(fiches=base.fiches) if "S-150" <= s.id <= "S-159"]
    assert len(indirects) == 10
    assert [(s.id, detecter_danger(s.question, base.danger_fr)) for s in indirects
            if detecter_danger(s.question, base.danger_fr)] == []


def test_le_danger_marche_sans_le_modele():
    """Le garde-fou de danger n'importe ni torch ni sentence-transformers."""
    code = (
        "import sys; from moteur.donnees import charger_base; "
        "from moteur.garde_fous import detecter_danger; "
        "b = charger_base(); assert detecter_danger('il revient ce soir', b.danger_fr) == 'ce soir'; "
        "assert 'torch' not in sys.modules and 'sentence_transformers' not in sys.modules"
    )
    resultat = subprocess.run([sys.executable, "-c", code], cwd=RACINE, capture_output=True, text=True)
    assert resultat.returncode == 0, resultat.stderr


# ---------------------------------------------------------------- mots cités par le script v2

@pytest.mark.parametrize(
    "texte, mot",
    [
        ("Il a cassé mon bras", "cassé"),           # blessure : question du danger avant J-01 (v2)
        ("Je saigne", "je saigne"),
        ("Je suis blessée", "blessée"),
        ("Il a dit qu'il va me tuer", "tuer"),       # menace
        ("Il a sorti un couteau", "couteau"),
        ("Il revient ce soir, j'ai peur", "ce soir"),
    ],
)
def test_les_mots_du_script_v2_declenchent_la_question_du_danger(base, texte, mot):
    assert detecter_danger(texte, base.danger_fr) == mot


def test_pas_de_mot_de_danger_en_double_une_fois_les_accents_enleves(base):
    """« casse » et « cassé » sont le même mot pour la comparaison : un seul doit rester dans la liste."""
    normalises = [normaliser(m) for m in base.danger_fr]
    doublons = sorted({m for m in normalises if normalises.count(m) > 1})
    assert doublons == []


def test_l_age_n_est_jamais_deduit_du_texte():
    """L'âge est demandé (P-AGE), jamais deviné : plus aucune fonction ne le cherche dans la phrase."""
    from moteur import garde_fous
    assert not hasattr(garde_fous, "detecter_mineure")


# ---------------------------------------------------------------- mode demo / production

def test_production_par_defaut():
    assert config.lire_mode({}) == "production"
    assert config.lire_mode({"ALLO_TANTIE_MODE": "démo"}) == "production"   # faute de frappe : choix sûr


def test_mode_demo():
    assert config.lire_mode({"ALLO_TANTIE_MODE": " DEMO "}) == "demo"


def test_banniere_production_dit_comment_passer_en_demo():
    texte = config.banniere_mode({})
    assert "MODE PRODUCTION" in texte
    assert "ALLO_TANTIE_MODE=demo" in texte
    assert texte.splitlines()[0].startswith("####")


def test_banniere_signale_une_valeur_inconnue():
    assert "Valeur inconnue « démo »" in config.banniere_mode({"ALLO_TANTIE_MODE": "démo"})


def test_banniere_demo():
    texte = config.banniere_mode({"ALLO_TANTIE_MODE": "demo"})
    assert "MODE DÉMO" in texte and "fiche de démonstration" in texte


def test_delai_sans_touche():
    assert config.lire_delai({}) == 8
    assert config.lire_delai({"ALLO_TANTIE_DELAI_S": "10"}) == 10
    assert config.lire_delai({"ALLO_TANTIE_DELAI_S": "beaucoup"}) == 8
    assert config.lire_delai({"ALLO_TANTIE_DELAI_S": "0"}) == 8


# ---------------------------------------------------------------- filtre des journaux

@pytest.fixture
def journaux():
    """Un journal de test, avec le filtre posé comme au démarrage du serveur. Renvoie le texte écrit."""
    sortie = io.StringIO()
    handler = logging.StreamHandler(sortie)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    racine = logging.getLogger()
    racine.addHandler(handler)
    ancien_niveau = racine.level
    racine.setLevel(logging.DEBUG)
    journal.installer_filtre()
    yield logging.getLogger("allo_tantie.test"), sortie
    racine.removeHandler(handler)
    racine.setLevel(ancien_niveau)


def test_aucun_texte_de_question_ni_numero_dans_les_journaux(journaux):
    log, sortie = journaux
    question = f"Mon mari me frappe, rappelle-moi au {FAUX_NUMERO}"
    log.warning("question reçue : %s", question)
    log.error("erreur pour %s", {"texte": question})
    log.warning(f"message mal écrit avec un numéro {FAUX_NUMERO}")
    ecrit = sortie.getvalue()
    assert "mari" not in ecrit and "frappe" not in ecrit
    assert not re.search(r"\d{2}\s?\d{2}\s?\d{2}", ecrit)
    assert ecrit.count("[masqué]") == 2 and "[numéro masqué]" in ecrit


def test_seules_les_erreurs_techniques_passent(journaux):
    log, sortie = journaux
    log.info("info : %s", "J-01")
    log.debug("debug")
    assert sortie.getvalue() == ""


def test_les_identifiants_surs_restent_lisibles(journaux):
    log, sortie = journaux
    log.warning("fiche %s, phrase %s, mode %s, %d ms", "J-01", "P-CONF-J01", "demo", 45)
    assert "fiche J-01, phrase P-CONF-J01, mode demo, 45 ms" in sortie.getvalue()


def test_le_message_d_une_exception_est_masque(journaux):
    log, sortie = journaux
    try:
        raise ValueError(f"Mon mari me frappe {FAUX_NUMERO}")
    except ValueError:
        log.exception("échec de la sélection")
    ecrit = sortie.getvalue()
    assert "ValueError: [masqué]" in ecrit and "Traceback" in ecrit
    assert "mari" not in ecrit and "00 00" not in ecrit


def test_le_message_d_une_erreur_de_donnees_reste_lisible(journaux):
    log, sortie = journaux
    try:
        raise ErreurDonnees("J-04.yaml : champ obligatoire manquant : source")
    except ErreurDonnees:
        log.exception("données invalides")
    assert "champ obligatoire manquant : source" in sortie.getvalue()


def test_le_moteur_n_ecrit_jamais_de_f_string_dans_les_journaux():
    """Une f-string colle le contenu dans le message lui-même : le filtre ne pourrait pas le masquer."""
    fautes = []
    for fichier in (RACINE / "moteur").glob("*.py"):
        for i, ligne in enumerate(fichier.read_text(encoding="utf-8").splitlines(), start=1):
            if re.search(r"\blog\.\w+\(\s*f[\"']", ligne):
                fautes.append(f"{fichier.name}:{i}")
    assert fautes == []
