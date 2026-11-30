"""Étape 5 : la démo du jury, avec le vrai modèle et le seuil réglé, avec et sans les audios.

Phrases du script de démo (version 2), pas du jeu mesure :
  cas 1 « Mon mari me frappe », cas 2 « Il prend tout mon argent », cas 3 « On veut me marier, j'ai 15 ans »
  (l'âge est demandé), danger : touche 9 et « il revient ce soir » (question du danger d'abord),
  hors sujet : une question de cuisine.
"""

import shutil

import pytest
import yaml

from moteur.config import FICHIER_CONFIG, lire_parametres_selection
from moteur.donnees import RACINE, CODES_PHRASES, charger_scenarios
from moteur.moteur import Moteur

from .aides import codes

DOSSIER_MODELE = RACINE.parent / "models" / "multilingual-e5-small"
pytestmark = pytest.mark.skipif(not (DOSSIER_MODELE / "config.json").is_file(),
                                reason="modèle absent : lancer scripts/telecharger_modele.py")


def racine_de_demo(dossier, avec_audios: bool):
    shutil.copytree(RACINE / "data", dossier / "data", ignore=shutil.ignore_patterns("cache"))
    (dossier / "audio" / "dyu").mkdir(parents=True)
    if avec_audios:
        for code in [*CODES_PHRASES, "J-01", "J-02", "J-04", "A-01", "U-01", "X-00"]:
            (dossier / "audio" / "dyu" / f"{code}.mp3").write_bytes(b"ID3 faux audio de test")
    return dossier


@pytest.fixture(scope="module", params=[False, True], ids=["sans_audios", "avec_audios"])
def moteur(request, tmp_path_factory):
    racine = racine_de_demo(tmp_path_factory.mktemp("demo"), avec_audios=request.param)
    m = Moteur(racine=racine, environ={"ALLO_TANTIE_MODE": "demo"}, afficher=False, dossier_audio=racine / "audio")
    assert m.selecteur.attendre_modele(180), "le modèle ne s'est pas chargé"
    m.avec_audios = request.param
    return m


def nouvel_appel(moteur):
    e = moteur.nouvel_appel("dyu")
    moteur.accueil(e)
    return e


def verifier_audio(moteur, decision):
    for element in decision.a_jouer:
        assert element.audio_manquant is (not moteur.avec_audios)
        assert ("audio dioula à venir" in element.bandeaux) is (not moteur.avec_audios)


def test_seuil_regle_sur_le_jeu_reglage():
    p = lire_parametres_selection()
    assert p.regle and p.version in ("modele_seul", "modele_plus_mots_cles")
    contenu = yaml.safe_load(FICHIER_CONFIG.read_text(encoding="utf-8"))
    reglage = [s for s in charger_scenarios() if s.jeu == "reglage"]
    assert contenu["reglage"]["jeu"] == "reglage"
    # Si des scénarios de réglage sont ajoutés, il faut relancer scripts/tune_threshold.py.
    assert contenu["reglage"]["scenarios"] == len(reglage)


def test_le_seuil_du_danger_est_regle_et_plus_bas_que_celui_des_fiches():
    p = lire_parametres_selection()
    assert p.seuil_danger < p.seuil + 0.05 and p.seuil_danger != float("inf")


def test_le_script_de_reglage_ne_lit_que_le_jeu_reglage():
    source = (RACINE / "scripts" / "tune_threshold.py").read_text(encoding="utf-8")
    assert 'if s.jeu == "reglage"' in source
    assert '"mesure"' not in source


def confirmer_la_fiche(moteur, etat, question, confirmation):
    """Pose la question et arrive à la confirmation de la fiche attendue.

    Règle validée par l'équipe : en cas de doute avec U-01, Tantie demande d'abord
    « Tu es en danger là, maintenant ? ». La femme répond 2 (non), puis on propose la fiche.
    """
    d = moteur.decide(question, "dioula", etat)
    assert d.type == "confirmer" and d.mode_selection == "embeddings"
    if codes(d) == ["P-CONF-U01"]:
        d = moteur.on_key("2", etat)
    assert codes(d) == [confirmation]
    return d


def test_cas_1_mon_mari_me_frappe_puis_j02(moteur):
    e = nouvel_appel(moteur)
    d = confirmer_la_fiche(moteur, e, "Mon mari me frappe", "P-CONF-J01")
    verifier_audio(moteur, d)
    d = moteur.on_key("1", e)
    assert codes(d) == ["P-EMO-NEUTRE", "J-01"] and d.est_demo_non_relue
    verifier_audio(moteur, d)
    assert codes(moteur.on_key("1", e)) == ["P-EMO-NEUTRE", "J-02"]
    d = moteur.on_key("0", e)
    assert codes(d) == ["P-CONS"]
    d = moteur.on_key("1", e)
    assert d.transfert["fiches_donnees"] == ["J-01", "J-02"] and d.transfert["resume"]


def test_cas_2_il_prend_tout_mon_argent(moteur):
    e = nouvel_appel(moteur)
    confirmer_la_fiche(moteur, e, "Il prend tout mon argent", "P-CONF-J04")
    assert codes(moteur.on_key("1", e)) == ["P-EMO-NEUTRE", "J-04"]


def test_cas_3_on_veut_me_marier_j_ai_15_ans(moteur):
    e = nouvel_appel(moteur)
    confirmer_la_fiche(moteur, e, "On veut me marier, j'ai 15 ans", "P-CONF-A01")
    assert codes(moteur.on_key("1", e)) == ["P-AGE"]          # l'âge est demandé, jamais deviné
    d = moteur.on_key("1", e)                                  # moins de 18 ans
    assert codes(d) == ["P-EMO-NEUTRE", "A-01"] and "116" in d.sous_titre_fr
    moteur.on_key("0", e)
    d = moteur.on_key("2", e)
    assert d.transfert["priorite_suggeree"] == "urgente"      # mineure : 116


def test_danger_touche_9(moteur):
    e = nouvel_appel(moteur)
    d = moteur.on_key("9", e)
    assert (d.type, codes(d), d.transfert["motif_priorite"]) == ("transfert_urgent", ["U-01", "P-TRF-URG"], "touche 9")
    verifier_audio(moteur, d)


def test_danger_il_revient_ce_soir(moteur):
    e = nouvel_appel(moteur)
    d = moteur.decide("Il revient ce soir", "dioula", e)
    assert codes(d) == ["P-EMO-PEUR", "P-CONF-U01"]           # la question du danger d'abord (v2)
    d = moteur.on_key("1", e)
    assert d.type == "transfert_urgent"
    assert d.transfert["motif_priorite"] == "danger confirmé (touche 1), mot-clé : ce soir"


@pytest.mark.parametrize("phrase", [
    "Il revient ce soir, j'ai peur", "Il a dit qu'il va me tuer", "Il est devant la porte", "Je saigne",
])
def test_phrases_de_danger_du_script_v2(moteur, phrase):
    """Chaque phrase de danger de la v2 : « Tu es en danger ? » d'abord, puis 1 = transfert urgent."""
    e = nouvel_appel(moteur)
    d = moteur.decide(phrase, "dyu", e)
    assert codes(d) == ["P-EMO-PEUR", "P-CONF-U01"] and d.motif.startswith("mot-clé : ")
    d = moteur.on_key("1", e)
    assert d.type == "transfert_urgent" and d.transfert["priorite_suggeree"] == "urgente"


def test_scene_4_danger_a_demi_mot_rattrape_des_la_premiere_phrase(moteur):
    """Sans aucun mot de danger : c'est le seuil du danger qui fait poser la question."""
    e = nouvel_appel(moteur)
    d = moteur.decide("Je suis dans les toilettes, il cherche la clé", "dyu", e)
    assert codes(d) == ["P-CONF-U01"]
    assert moteur.on_key("1", e).type == "transfert_urgent"


def test_hors_sujet_vers_la_conseillere(moteur):
    e = nouvel_appel(moteur)
    question = "Comment on prépare la sauce graine ?"
    assert codes(moteur.decide(question, "dioula", e)) == ["P-INC-1"]
    assert codes(moteur.decide(question, "dioula", e)) == ["P-INC-2"]
    assert codes(moteur.decide(question, "dioula", e)) == ["X-00", "P-CONS"]
    d = moteur.on_key("2", e)
    assert d.type == "transfert" and d.transfert["resume"] is None
