"""Étape 3 : parcours d'un appel (touches, confirmation, délai, escalade, effacement, audio manquant).

Questions fictives uniquement.
"""

import dataclasses

import pytest

from moteur.audio import trouver_audio
from moteur.config import ParametresSelection
from moteur.moteur import Moteur
from moteur.selection import Selecteur
from moteur.transfert import MOTIF_MINEURE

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


def test_mot_de_danger_la_question_du_danger_d_abord(moteur, etat):
    """Script v2 : un mot de danger fait poser « Tu es en danger là, maintenant ? » ; 1 = transfert urgent."""
    d = moteur.decide("Il revient ce soir", "dioula", etat)
    assert (d.type, codes(d), d.fiche_id) == ("confirmer", ["P-EMO-PEUR", "P-CONF-U01"], "U-01")
    assert d.motif == "mot-clé : ce soir"
    d = moteur.on_key("1", etat)
    assert (d.type, codes(d)) == ("transfert_urgent", ["U-01", "P-TRF-URG"])
    assert d.transfert["motif_priorite"] == "danger confirmé (touche 1), mot-clé : ce soir"


def test_mot_de_danger_puis_non_la_fiche_trouvee_est_proposee(moteur, etat):
    """« Il a cassé mon bras » : la question du danger, puis J-01 (script v2)."""
    moteur.selecteur.reponses["Il a cassé mon bras"] = proposer("J-01")
    assert codes(moteur.decide("Il a cassé mon bras", "dioula", etat)) == ["P-EMO-PEUR", "P-CONF-U01"]
    assert codes(moteur.on_key("2", etat)) == ["P-CONF-J01"]
    assert codes(moteur.on_key("1", etat)) == ["P-EMO-NEUTRE", "J-01"]


def test_mot_de_danger_et_silence_transfert_urgent(moteur, etat):
    moteur.decide("Il revient ce soir", "dioula", etat)
    assert codes(moteur.on_timeout(etat)) == ["P-CONF-U01"]
    d = moteur.on_timeout(etat)
    assert d.type == "transfert_urgent" and codes(d) == ["P-TRF-URG"]
    assert d.transfert["motif_priorite"] == "question du danger sans réponse, mot-clé : ce soir"


def test_le_mot_de_danger_ne_depend_pas_du_modele(moteur, etat):
    # Le sélecteur factice ne comprend rien : la question du danger est posée quand même.
    d = moteur.decide("Il a un couteau", "dioula", etat)
    assert codes(d) == ["P-EMO-PEUR", "P-CONF-U01"] and etat.fiche_suivante is None


# ---------------------------------------------------------------- confirmation avant chaque fiche

def test_confirmation_puis_lecture(moteur, etat):
    d = moteur.decide(MARI, "dioula", etat)
    assert (d.type, codes(d), d.fiche_id) == ("confirmer", ["P-CONF-J01"], "J-01")
    assert d.touches_attendues == ["1", "2"]
    assert etat.fiches_donnees == []   # pas encore lue
    d = moteur.on_key("1", etat)
    assert (d.type, codes(d)) == ("fiche", ["P-EMO-NEUTRE", "J-01"])
    assert "2021-894" in d.source
    assert etat.fiches_donnees == ["J-01"]


@pytest.mark.parametrize("question, confirmation, avant_la_fiche, fiche", [
    (MARI, "P-CONF-J01", [], "J-01"), (ARGENT, "P-CONF-J04", [], "J-04"), (MARIAGE, "P-CONF-A01", ["P-AGE"], "A-01"),
])
def test_les_3_cas_de_demo(moteur, etat, question, confirmation, avant_la_fiche, fiche):
    assert codes(moteur.decide(question, "dioula", etat)) == [confirmation]
    d = moteur.on_key("1", etat)
    if avant_la_fiche:
        assert codes(d) == avant_la_fiche
        d = moteur.on_key("2", etat)
    assert codes(d) == ["P-EMO-NEUTRE", fiche]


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


@pytest.mark.parametrize("touche, avant_la_fiche, fiche", [("1", [], "J-01"), ("2", [], "J-04"), ("3", ["P-AGE"], "A-01")])
def test_menu_de_secours_p_inc_2(moteur, etat, touche, avant_la_fiche, fiche):
    moteur.decide(HORS_SUJET, "dioula", etat)
    d = moteur.decide(HORS_SUJET, "dioula", etat)
    assert codes(d) == ["P-INC-2"] and d.touches_attendues == ["0", "1", "2", "3"]
    d = moteur.on_key(touche, etat)               # la touche est déjà un choix clair : pas de P-CONF
    if avant_la_fiche:
        assert codes(d) == avant_la_fiche         # mais l'âge est toujours demandé avant A-01
        d = moteur.on_key("1", etat)
    assert codes(d) == ["P-EMO-NEUTRE", fiche]


def test_pas_de_raccourci_1_2_3_juste_apres_l_accueil(moteur, etat):
    """Une touche que la femme n'entend pas n'existe pas : P-ACC-1 n'annonce ni 1, ni 2, ni 3."""
    for touche in "123":
        assert moteur.on_key(touche, etat).type == "relance"
    assert etat.fiches_donnees == []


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


# ---------------------------------------------------------------- l'âge est demandé (P-AGE), jamais deviné

@pytest.mark.parametrize("reponse, priorite", [("1", "urgente"), ("2", "normale")])
def test_l_age_est_demande_avant_a01(moteur, etat, reponse, priorite):
    question = "On veut me marier, j'ai 15 ans"
    moteur.selecteur.reponses[question] = proposer("A-01")
    moteur.decide(question, "dioula", etat)
    d = moteur.on_key("1", etat)
    assert (d.type, codes(d), d.touches_attendues) == ("age", ["P-AGE"], ["1", "2"])
    assert etat.mineure is None                   # rien n'est déduit de « j'ai 15 ans »
    d = moteur.on_key(reponse, etat)
    assert codes(d) == ["P-EMO-NEUTRE", "A-01"]
    moteur.on_key("0", etat)
    d = moteur.on_key("2", etat)
    assert d.transfert["priorite_suggeree"] == priorite
    if reponse == "1":
        assert d.transfert["motif_priorite"] == MOTIF_MINEURE


def test_l_age_n_est_demande_qu_une_fois_par_appel(moteur, etat):
    moteur.decide(MARIAGE, "dioula", etat)
    moteur.on_key("1", etat)
    moteur.on_key("2", etat)                      # 18 ans ou plus
    moteur.decide(MARIAGE, "dioula", etat)
    assert codes(moteur.on_key("1", etat)) == ["P-EMO-NEUTRE", "A-01"]


def test_silence_a_la_question_d_age(moteur, etat):
    moteur.decide(MARIAGE, "dioula", etat)
    moteur.on_key("1", etat)
    assert codes(moteur.on_timeout(etat)) == ["P-AGE"]
    d = moteur.on_timeout(etat)
    assert d.type == "transfert" and d.fin_appel is False


# ---------------------------------------------------------------- langues (codes ISO) et menu à touches

def test_codes_de_langue_iso_et_correspondance(moteur):
    assert moteur.nouvel_appel("dioula").langue == "dyu"
    assert moteur.nouvel_appel("dyu").langue == "dyu"
    e = moteur.nouvel_appel("bci")
    d = moteur.accueil(e, menu_a_touches=True)    # baoulé : pas de reconnaissance vocale
    assert codes(d) == ["P-ACC-1", "P-INC-2"] and e.etape == "menu_secours"
    assert moteur.on_key("9", e).transfert["langue"] == "baoule"


def test_voix_sans_reconnaissance_menu_a_touches(moteur, etat):
    d = moteur.menu_a_touches(etat, "voix en dioula : reconnaissance pas encore branchée")
    assert codes(d) == ["P-INC-2"]
    assert codes(moteur.on_key("2", etat)) == ["P-EMO-NEUTRE", "J-04"]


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

@pytest.fixture
def dossier_audio(tmp_path):
    """Un dossier audio vide, au rangement du serveur : audio/dyu/ et audio/fr/."""
    for langue in ("dyu", "fr"):
        (tmp_path / "audio" / langue).mkdir(parents=True)
    return tmp_path / "audio"


def moteur_avec_audio(dossier):
    return Moteur(environ={"ALLO_TANTIE_MODE": "demo"}, selecteur=SelecteurFactice(REPONSES), afficher=False,
                  dossier_audio=dossier)


def test_audio_manquant_sans_erreur(dossier_audio):
    moteur = moteur_avec_audio(dossier_audio)
    e = moteur.nouvel_appel("dyu")
    d = moteur.decide(MARI, "dyu", e)
    assert d.audio is None and d.audio_manquant is True
    assert d.a_jouer[0].bandeaux == ["audio dioula à venir"]
    d = moteur.on_key("1", e)
    assert d.audio_manquant and "audio dioula à venir" in d.a_jouer[1].bandeaux
    assert d.sous_titre_fr.startswith("Non... ça, ce n'est pas normal")


def test_repli_sur_le_francais_avec_le_bandeau_audio_dioula_a_venir(dossier_audio):
    (dossier_audio / "fr" / "P-CONF-J01.wav").write_bytes(b"RIFF faux audio de test")
    moteur = moteur_avec_audio(dossier_audio)
    e = moteur.nouvel_appel("dyu")
    d = moteur.decide(MARI, "dyu", e)
    assert d.audio == "fr/P-CONF-J01.wav" and d.a_jouer[0].langue_audio == "fr"
    assert d.audio_manquant is True and d.a_jouer[0].bandeaux == ["audio dioula à venir"]


def test_deposer_un_audio_dioula_suffit_sans_redemarrer(dossier_audio):
    moteur = moteur_avec_audio(dossier_audio)
    e = moteur.nouvel_appel("dyu")
    assert moteur.decide(MARI, "dyu", e).audio is None
    (dossier_audio / "dyu" / "P-CONF-J01.mp3").write_bytes(b"ID3 faux audio de test")
    d = moteur.on_timeout(e)                      # même appel, sans redémarrer
    assert d.audio == "dyu/P-CONF-J01.mp3" and d.audio_manquant is False
    assert d.a_jouer[0].bandeaux == []


def test_appel_en_francais_avec_l_audio_francais_pas_de_bandeau(dossier_audio):
    (dossier_audio / "fr" / "P-ACC-1.wav").write_bytes(b"RIFF faux audio de test")
    moteur = moteur_avec_audio(dossier_audio)
    d = moteur.accueil(moteur.nouvel_appel("fr"))
    assert (d.audio, d.audio_manquant, d.a_jouer[0].bandeaux) == ("fr/P-ACC-1.wav", False, [])


def test_le_resolveur_refuse_les_codes_bizarres(dossier_audio):
    assert trouver_audio("../secret", "dyu", dossier_audio) == (None, None)
    assert trouver_audio("J-01", "anglais", dossier_audio) == (None, None)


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
