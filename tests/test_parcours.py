"""Étape 3 : parcours d'un appel (touches, confirmation, délai, escalade, effacement, audio manquant).

Questions fictives uniquement.
"""

import dataclasses
import shutil

import pytest

from server.engine.audio import trouver_audio
from server.engine.config import ParametresSelection
from server.engine.donnees import RACINE
from server.engine.moteur import Moteur
from server.engine.selection import Selecteur
from server.engine.transfert import MOTIF_MINEURE

from .aides import PRODUCTION, SelecteurFactice, codes, moteur_demo, proposer

MARI = "Mon mari me frappe"
ARGENT = "Il prend tout mon argent"
MARIAGE = "On veut me marier"
DOUTE = "Il me frappe et je ne sais plus quoi faire"
HORS_SUJET = "Quel est le prix du riz ?"

REPONSES = {
    MARI: proposer("J-01"),
    ARGENT: proposer("J-04"),
    MARIAGE: proposer("A-01"),
    DOUTE: proposer("U-01", suivante="J-01"),
}


@pytest.fixture
def moteur():
    return moteur_demo(REPONSES)


@pytest.fixture
def etat(moteur):
    e = moteur.nouvel_appel("dioula")
    moteur.accueil(e)
    return e


# ---------------------------------------------------------------- accueil et danger

def test_accueil(moteur):
    e = moteur.nouvel_appel("dioula")
    d = moteur.accueil(e)
    assert (d.type, codes(d), d.attend) == ("accueil", ["P-ACC-1"], "parole")


def test_touche_9_des_l_accueil(moteur, etat):
    d = moteur.on_key("9", etat)
    assert d.type == "transfert_urgent"
    assert codes(d) == ["U-01", "P-TRF-URG"]
    assert d.motif == "touche 9"
    assert d.transfert["priorite_suggeree"] == "urgente"
    assert d.transfert["motif_priorite"] == "touche 9"
    assert d.transfert["consentement_resume"] is False and d.transfert["resume"] is None


@pytest.mark.parametrize("avant", [[], ["texte:" + MARI], ["texte:" + HORS_SUJET, "texte:" + HORS_SUJET],
                                   ["texte:" + MARI, "1"], ["0"]])
def test_touche_9_a_tout_moment(moteur, etat, avant):
    for action in avant:
        if action.startswith("texte:"):
            moteur.decide(action[6:], "dioula", etat)
        else:
            moteur.on_key(action, etat)
    assert moteur.on_key("9", etat).type == "transfert_urgent"


def test_il_revient_ce_soir_passe_avant_la_selection(moteur, etat):
    d = moteur.decide("Il revient ce soir", "dioula", etat)
    assert d.type == "transfert_urgent"
    assert d.motif == "mot-clé : ce soir"
    assert moteur.selecteur.appels == 0   # aucune recherche de fiche


# ---------------------------------------------------------------- confirmation avant chaque fiche

def test_confirmation_puis_lecture(moteur, etat):
    d = moteur.decide(MARI, "dioula", etat)
    assert (d.type, codes(d), d.fiche_id) == ("confirmer", ["P-CONF-J01"], "J-01")
    assert d.touches_attendues == ["1", "2"]
    assert etat.fiches_donnees == []   # pas encore lue
    d = moteur.on_key("1", etat)
    assert (d.type, codes(d)) == ("fiche", ["P-EMO-NEUTRE", "J-01"])
    assert d.source == "Loi n° 2021-894 du 21 décembre 2021"
    assert etat.fiches_donnees == ["J-01"]


@pytest.mark.parametrize("question, confirmation, fiche", [
    (MARI, "P-CONF-J01", "J-01"), (ARGENT, "P-CONF-J04", "J-04"), (MARIAGE, "P-CONF-A01", "A-01"),
])
def test_les_3_cas_de_demo(moteur, etat, question, confirmation, fiche):
    assert codes(moteur.decide(question, "dioula", etat)) == [confirmation]
    assert codes(moteur.on_key("1", etat)) == ["P-EMO-NEUTRE", fiche]


def test_non_a_la_confirmation_compte_comme_un_echec(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    d = moteur.on_key("2", etat)
    assert (d.type, codes(d)) == ("incertain", ["P-INC-1"])


def test_doute_sur_le_danger_question_du_danger_d_abord(moteur, etat):
    d = moteur.decide(DOUTE, "dioula", etat)
    assert codes(d) == ["P-CONF-U01"]
    d = moteur.on_key("2", etat)          # non, pas en danger
    assert codes(d) == ["P-CONF-J01"]     # alors l'autre fiche
    d = moteur.on_key("1", etat)
    assert codes(d) == ["P-EMO-NEUTRE", "J-01"]


def test_danger_confirme_par_la_touche_1(moteur, etat):
    moteur.decide(DOUTE, "dioula", etat)
    d = moteur.on_key("1", etat)
    assert d.type == "transfert_urgent"
    assert d.motif == "danger confirmé (touche 1)"


def test_une_touche_non_prevue_repose_la_question_sans_compter_d_echec(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    d = moteur.on_key("5", etat)
    assert (d.type, codes(d)) == ("relance", ["P-CONF-J01"])
    assert etat.echecs == 0


# ---------------------------------------------------------------- touches 0, #, menus

def test_touche_0_conseillere_avec_resume_si_elle_accepte(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    moteur.on_key("1", etat)
    d = moteur.on_key("0", etat)
    assert (d.type, codes(d)) == ("consentement", ["P-CONS"])
    d = moteur.on_key("1", etat)
    assert (d.type, codes(d)) == ("transfert", ["P-TRF-1"])
    assert d.transfert["consentement_resume"] is True
    assert "J-01" in d.transfert["resume"]
    assert d.transfert["motif_priorite"] == "demande de la femme (touche 0)"


def test_touche_0_sans_resume_si_elle_refuse(moteur, etat):
    moteur.on_key("0", etat)
    d = moteur.on_key("2", etat)
    assert d.transfert["consentement_resume"] is False and d.transfert["resume"] is None


def test_sortie_rapide_sans_trace(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    moteur.on_key("1", etat)
    d = moteur.on_key("#", etat)
    assert (d.type, codes(d), d.fin_appel) == ("fin_neutre", ["P-SORTIE"], True)
    assert d.statistique is None and d.transfert is None
    assert etat.fiches_donnees == [] and etat.theme is None


@pytest.mark.parametrize("touche, fiche", [("1", "J-01"), ("2", "J-04"), ("3", "A-01")])
def test_menu_de_secours_p_inc_2(moteur, etat, touche, fiche):
    moteur.decide(HORS_SUJET, "dioula", etat)
    d = moteur.decide(HORS_SUJET, "dioula", etat)
    assert codes(d) == ["P-INC-2"] and d.touches_attendues == ["0", "1", "2", "3"]
    d = moteur.on_key(touche, etat)
    assert codes(d) == ["P-EMO-NEUTRE", fiche]   # la touche est déjà un choix clair


def test_apres_j01_la_touche_1_donne_j02(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    moteur.on_key("1", etat)
    d = moteur.on_key("1", etat)
    assert codes(d) == ["P-EMO-NEUTRE", "J-02"]
    assert etat.fiches_donnees == ["J-01", "J-02"]


def test_apres_j04_la_touche_1_ne_mene_nulle_part(moteur, etat):
    moteur.decide(ARGENT, "dioula", etat)
    moteur.on_key("1", etat)
    assert moteur.on_key("1", etat).type == "relance"


# ---------------------------------------------------------------- escalade

def test_escalade_p_inc_1_puis_p_inc_2_puis_x00_et_conseillere(moteur, etat):
    assert codes(moteur.decide(HORS_SUJET, "dioula", etat)) == ["P-INC-1"]
    assert codes(moteur.decide(HORS_SUJET, "dioula", etat)) == ["P-INC-2"]
    d = moteur.decide(HORS_SUJET, "dioula", etat)
    assert codes(d) == ["X-00", "P-CONS"]
    d = moteur.on_key("1", etat)
    assert d.type == "transfert"
    assert d.transfert["motif_priorite"] == "pas de réponse sûre après 3 essais"
    assert d.transfert["fiches_donnees"] == ["X-00"]


def test_une_fiche_lue_remet_le_compteur_a_zero(moteur, etat):
    moteur.decide(HORS_SUJET, "dioula", etat)
    moteur.decide(MARI, "dioula", etat)
    moteur.on_key("1", etat)
    assert etat.echecs == 0
    assert codes(moteur.decide(HORS_SUJET, "dioula", etat)) == ["P-INC-1"]


def test_texte_vide_est_incertain(moteur, etat):
    assert moteur.decide(None, "dioula", etat).type == "incertain"


# ---------------------------------------------------------------- délai de 8 s sans touche

def test_le_delai_est_donne_au_serveur(moteur, etat):
    d = moteur.decide(MARI, "dioula", etat)
    assert d.delai_s == 8


def test_silence_on_repose_une_fois_puis_conseillere(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    d = moteur.on_timeout(etat)
    assert (d.type, codes(d)) == ("relance", ["P-CONF-J01"])
    d = moteur.on_timeout(etat)
    assert (d.type, codes(d)) == ("transfert", ["P-TRF-1"])
    assert d.transfert["resume"] is None
    assert d.fin_appel is False


def test_silence_a_la_question_du_danger_transfert_urgent(moteur, etat):
    moteur.decide(DOUTE, "dioula", etat)
    assert codes(moteur.on_timeout(etat)) == ["P-CONF-U01"]
    d = moteur.on_timeout(etat)
    assert d.type == "transfert_urgent"
    assert codes(d) == ["P-TRF-URG"]
    assert d.transfert["motif_priorite"] == "question du danger sans réponse"


def test_p_cons_sans_reponse_pas_de_resume(moteur, etat):
    moteur.on_key("0", etat)
    assert codes(moteur.on_timeout(etat)) == ["P-CONS"]
    d = moteur.on_timeout(etat)
    assert d.type == "transfert"
    assert d.transfert["consentement_resume"] is False and d.transfert["resume"] is None


def test_une_touche_remet_le_compte_des_silences_a_zero(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    moteur.on_timeout(etat)
    moteur.on_key("5", etat)
    assert moteur.on_timeout(etat).type == "relance"


def test_jamais_de_raccrochage_automatique(moteur):
    for depart in ([], [MARI], [HORS_SUJET], [HORS_SUJET, HORS_SUJET], [DOUTE]):
        e = moteur.nouvel_appel("dioula")
        moteur.accueil(e)
        for question in depart:
            moteur.decide(question, "dioula", e)
        for _ in range(6):
            assert moteur.on_timeout(e).fin_appel is False


# ---------------------------------------------------------------- mineure

def test_mineure_dite_priorite_urgente_suggeree(moteur, etat):
    moteur.selecteur.reponses["On veut me marier, j'ai 15 ans"] = proposer("A-01")
    moteur.decide("On veut me marier, j'ai 15 ans", "dioula", etat)
    moteur.on_key("1", etat)
    moteur.on_key("0", etat)
    d = moteur.on_key("2", etat)
    assert d.transfert["priorite_suggeree"] == "urgente"
    assert d.transfert["motif_priorite"] == MOTIF_MINEURE


# ---------------------------------------------------------------- effacement du texte

def tout_le_texte(objet) -> str:
    return repr(dataclasses.asdict(objet)) if dataclasses.is_dataclass(objet) else repr(vars(objet))


# Des questions qui n'apparaissent nulle part dans les fiches ni dans les phrases.
QUESTIONS_INEDITES = [
    "Mon mari me cogne tous les jours au réveil",
    "Il prend l'argent de la tontine du quartier",
    "Il revient ce soir avec ses deux frères",
    "J'ai 15 ans et on veut me marier de force à Korhogo",
    "Quel temps fera-t-il à Odienné ?",
]


def test_les_questions_du_test_sont_bien_inedites(base):
    tout = repr(base).lower()
    assert not [q for q in QUESTIONS_INEDITES if q.lower() in tout]


@pytest.mark.parametrize("question", QUESTIONS_INEDITES)
def test_le_texte_de_la_question_n_est_garde_nulle_part(base, question):
    selecteur = Selecteur(base, ParametresSelection("mots_cles", 1, 0, 0, 1, 1))
    moteur = Moteur(environ={"ALLO_TANTIE_MODE": "demo"}, afficher=False, selecteur=selecteur)
    e = moteur.nouvel_appel("dioula")
    avant = tout_le_texte(selecteur)
    decisions = [moteur.decide(question, "dioula", e)]
    decisions.append(moteur.on_key("1", e))
    assert tout_le_texte(selecteur) == avant            # le sélecteur n'a rien retenu
    for objet in (e, *decisions):
        contenu = tout_le_texte(objet).lower()
        assert question.lower() not in contenu


# ---------------------------------------------------------------- audio manquant et mode production

def test_audio_manquant_sans_erreur(moteur, etat):
    d = moteur.decide(MARI, "dioula", etat)
    assert d.audio is None and d.audio_manquant is True
    assert d.a_jouer[0].bandeaux == ["audio à venir"]
    d = moteur.on_key("1", etat)
    assert d.audio_manquant and "audio à venir" in d.a_jouer[1].bandeaux
    assert d.sous_titre_fr.startswith("Ce n'est pas normal")


@pytest.fixture
def racine_avec_audio(tmp_path):
    shutil.copytree(RACINE / "data", tmp_path / "data", ignore=shutil.ignore_patterns("cache"))
    (tmp_path / "audio").mkdir()
    return tmp_path


def test_deposer_un_audio_suffit_sans_redemarrer(racine_avec_audio):
    moteur = Moteur(racine=racine_avec_audio, environ={"ALLO_TANTIE_MODE": "demo"},
                    selecteur=SelecteurFactice(REPONSES), afficher=False)
    e = moteur.nouvel_appel("dioula")
    assert moteur.decide(MARI, "dioula", e).audio is None
    (racine_avec_audio / "audio" / "P-CONF-J01_dioula.mp3").write_bytes(b"ID3 faux audio de test")
    d = moteur.on_timeout(e)                      # même appel, sans redémarrer
    assert d.audio == "audio/P-CONF-J01_dioula.mp3" and d.audio_manquant is False
    assert d.a_jouer[0].bandeaux == []


def test_le_resolveur_refuse_les_codes_bizarres(racine_avec_audio):
    assert trouver_audio("../secret", "dioula", racine_avec_audio) is None
    assert trouver_audio("J-01", "baoule", racine_avec_audio) is None


def test_mode_demo_affiche_fiche_de_demonstration(moteur, etat):
    moteur.decide(MARI, "dioula", etat)
    d = moteur.on_key("1", etat)
    assert d.est_demo_non_relue is True
    assert "fiche de démonstration" in d.a_jouer[1].bandeaux


def test_mode_production_refuse_une_fiche_non_relue():
    moteur = moteur_demo(REPONSES, environ=PRODUCTION)
    e = moteur.nouvel_appel("dioula")
    d = moteur.decide(MARI, "dioula", e)
    assert (d.type, codes(d)) == ("consentement", ["P-CONS"])
    assert "non relue" in d.motif
    d = moteur.on_key("1", e)
    assert d.type == "transfert" and d.transfert["fiches_donnees"] == []


def test_mode_production_le_menu_a_touches_ne_lit_pas_non_plus():
    moteur = moteur_demo(REPONSES, environ=PRODUCTION)
    e = moteur.nouvel_appel("dioula")
    moteur.decide(HORS_SUJET, "dioula", e)
    moteur.decide(HORS_SUJET, "dioula", e)
    assert moteur.on_key("1", e).type == "consentement"


def test_mode_production_le_danger_marche_toujours():
    moteur = moteur_demo(REPONSES, environ=PRODUCTION)
    e = moteur.nouvel_appel("dioula")
    d = moteur.on_key("9", e)
    assert d.type == "transfert_urgent"
    assert codes(d) == ["P-TRF-URG"]        # U-01 non relue n'est pas lue, le transfert part quand même
    assert d.transfert["priorite_suggeree"] == "urgente"


def test_statistique_seulement_theme_langue_heure(moteur, etat):
    moteur.decide(ARGENT, "dioula", etat)
    moteur.on_key("1", etat)
    moteur.on_key("0", etat)
    d = moteur.on_key("1", etat)
    assert set(d.statistique) == {"theme", "langue", "heure"}
    assert d.statistique["theme"] == "droits" and d.statistique["langue"] == "dioula"
