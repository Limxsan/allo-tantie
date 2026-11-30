"""Étape 4 : sélection de la fiche (règle de décision, mots-clés forts, embeddings, chargement, cache).

Ces tests utilisent un encodeur factice (sac de mots) : rapides, sans le vrai modèle.
Le vrai modèle est testé dans test_modele.py.
"""

import logging
import threading
import zlib

import numpy as np
import pytest

from moteur import selection
from moteur.config import ParametresSelection
from moteur.moteur import Moteur
from moteur.selection import MODE_EMBEDDINGS, MODE_MOTS_CLES, Mesure, Selecteur, choisir_fiche, mots_forts
from moteur.texte import normaliser

GRAVITE = {"U-01": 4, "J-01": 3, "A-01": 2, "J-04": 1}
P = ParametresSelection("modele_plus_mots_cles", seuil=0.8, marge=0.05, bonus_mot_cle=0.03,
                        seuil_mots_cles=1, marge_mots_cles=1)


def encodeur_factice(textes: list[str]) -> np.ndarray:
    """Sac de mots : deux phrases avec exactement les mêmes mots ont un cosinus de 1."""
    vecteurs = np.zeros((len(textes), 512), dtype=np.float32)
    for i, texte in enumerate(textes):
        for mot in normaliser(texte.removeprefix("query: ")).split():
            vecteurs[i, zlib.crc32(mot.encode()) % 512] += 1
    normes = np.linalg.norm(vecteurs, axis=1, keepdims=True)
    normes[normes == 0] = 1
    return vecteurs / normes


# ---------------------------------------------------------------- la règle de décision

@pytest.mark.parametrize(
    "scores, attendu",
    [
        ({"J-01": .70, "J-04": .60, "A-01": .5, "U-01": .4}, ("incertain", None, None, "sous le seuil")),
        ({"J-01": .90, "J-04": .80, "A-01": .7, "U-01": .6}, ("proposer", "J-01", None, "une fiche nettement devant")),
        # deux fiches au-dessus du seuil et proches : la plus grave, dans un sens comme dans l'autre
        ({"J-01": .90, "J-04": .88, "A-01": .5, "U-01": .4}, ("proposer", "J-01", None, "plusieurs cas : la plus grave")),
        ({"J-04": .90, "J-01": .88, "A-01": .5, "U-01": .4}, ("proposer", "J-01", None, "plusieurs cas : la plus grave")),
        # la 2e est proche mais sous le seuil : on ne sait pas
        ({"J-04": .82, "A-01": .79, "J-01": .5, "U-01": .4}, ("incertain", None, None, "deux fiches trop proches")),
        # danger
        ({"U-01": .90, "J-01": .70, "J-04": .5, "A-01": .4}, ("proposer", "U-01", None, "danger possible")),
        ({"J-01": .90, "U-01": .87, "J-04": .5, "A-01": .4}, ("proposer", "U-01", "J-01", "question du danger d'abord")),
        ({"J-01": .90, "U-01": .70, "J-04": .5, "A-01": .4}, ("proposer", "J-01", None, "une fiche nettement devant")),
        # danger d'abord, puis la même règle pour la suite : cas mixte -> la plus grave (J-01), pas la mieux notée
        ({"J-04": .93, "U-01": .92, "J-01": .91, "A-01": .4}, ("proposer", "U-01", "J-01", "question du danger d'abord")),
        # danger d'abord, et les autres trop proches dont une sous le seuil : pas de fiche suivante
        ({"U-01": .90, "J-04": .82, "A-01": .79, "J-01": .5}, ("proposer", "U-01", None, "danger possible")),
    ],
)
def test_choisir_fiche(scores, attendu):
    assert choisir_fiche(scores, seuil=0.8, marge=0.05, gravite=GRAVITE) == attendu


def test_seuil_du_danger_la_question_du_danger_meme_si_une_autre_fiche_est_devant():
    scores = {"J-01": .95, "U-01": .88, "J-04": .5, "A-01": .4}
    # Sans seuil propre : J-01 nettement devant.
    assert choisir_fiche(scores, 0.8, 0.05, GRAVITE)[:2] == ("proposer", "J-01")
    # Avec un seuil du danger à 0,87 : la question du danger d'abord, puis J-01 si elle répond non.
    assert choisir_fiche(scores, 0.8, 0.05, GRAVITE, seuil_danger=0.87) == (
        "proposer", "U-01", "J-01", "danger possible (seuil du danger)")


def test_seuil_du_danger_meme_quand_tout_est_sous_le_seuil_des_fiches():
    scores = {"J-01": .70, "U-01": .88, "J-04": .5, "A-01": .4}
    assert choisir_fiche(scores, 0.95, 0.05, GRAVITE, seuil_danger=0.85) == (
        "proposer", "U-01", None, "danger possible (seuil du danger)")


def test_sous_le_seuil_du_danger_rien_ne_change():
    scores = {"J-01": .95, "U-01": .80, "J-04": .5, "A-01": .4}
    assert choisir_fiche(scores, 0.8, 0.05, GRAVITE, seuil_danger=0.85)[:2] == ("proposer", "J-01")


def test_le_repli_par_mots_cles_n_utilise_pas_le_seuil_du_danger(base):
    p = ParametresSelection("modele_plus_mots_cles", 0.8, 0.05, 0.03, 1, 1, seuil_danger=0.0)
    r = Selecteur(base, p).selectionner("Il prend tout mon argent")
    assert (r.mode, r.fiche_id) == (MODE_MOTS_CLES, "J-04")


def test_a_score_egal_la_plus_grave_passe_devant():
    assert choisir_fiche({"J-04": .9, "J-01": .9}, seuil=0.8, marge=0.0, gravite=GRAVITE)[1] == "J-01"


# ---------------------------------------------------------------- mots-clés forts

def test_mots_partages_et_vagues_ne_comptent_pas(base):
    forts = mots_forts([f for f in base.fiches.values() if f.selection_par_texte], base.mots_vagues)
    assert "mari" not in forts["J-01"] and "mari" not in forts["A-01"]      # partagé
    assert "frapper" not in forts["J-01"] and "frapper" not in forts["U-01"]  # partagé avec U-01
    assert "maison" not in forts["J-01"]                                     # vague
    assert "travail" not in forts["J-04"] and "carte" not in forts["J-04"]  # vagues
    assert {"frappe", "bat", "époux"} <= set(forts["J-01"])
    assert "argent" in forts["J-04"] and "dot" in forts["A-01"] and "couteau" in forts["U-01"]


@pytest.fixture
def selecteur_mots_cles(base):
    return Selecteur(base, P)


@pytest.mark.parametrize(
    "question, fiche",
    [
        ("Il prend tout mon argent", "J-04"),
        ("Il me frappe et prend mon argent", "J-01"),   # deux cas : le plus grave
        ("Le mariage de ma sœur", "A-01"),              # « mariage » ne donne jamais J-01
        ("J'ai acheté un tapis", None),                 # « tapis » ne donne jamais J-01
        ("Je veux un travail", None),                   # mot vague seul
    ],
)
def test_selection_par_mots_cles_sans_modele(selecteur_mots_cles, question, fiche):
    r = selecteur_mots_cles.selectionner(question)
    assert r.mode == MODE_MOTS_CLES
    assert r.fiche_id == fiche


# ---------------------------------------------------------------- avec le modèle (encodeur factice)

@pytest.fixture
def selecteur_embeddings(base, tmp_path):
    return Selecteur(base, P, encodeur=encodeur_factice, dossier_cache=tmp_path)


def test_meilleur_score_par_exemple_et_non_moyenne(selecteur_embeddings):
    # Une phrase identique à UN des 13 exemples de J-04 : sa similarité vaut 1, même si les 12 autres sont loin.
    mesures = selecteur_embeddings.mesurer("Il a vendu mon champ sans me demander")
    assert mesures["J-04"].similarite == pytest.approx(1.0, abs=1e-5)
    assert all(m.similarite < 1.0 for i, m in mesures.items() if i != "J-04")


def test_bonus_seulement_si_un_mot_fort_est_present(selecteur_embeddings):
    mesures = {"J-01": Mesure(0.80, 1), "J-04": Mesure(0.81, 0), "A-01": Mesure(0.5, 0), "U-01": Mesure(0.4, 0)}
    r = selecteur_embeddings.decider(mesures)
    assert r.scores["J-01"] == pytest.approx(0.83) and r.scores["J-04"] == pytest.approx(0.81)
    seul = selecteur_embeddings.decider(mesures, ParametresSelection("modele_seul", 0.8, 0.05, 0.0, 1, 1))
    assert seul.scores["J-01"] == pytest.approx(0.80)


def test_selection_avec_modele(selecteur_embeddings):
    r = selecteur_embeddings.selectionner("Il a vendu mon champ sans me demander")
    assert (r.mode, r.issue, r.fiche_id) == (MODE_EMBEDDINGS, "proposer", "J-04")


def test_le_moteur_utilise_le_modele_quand_il_est_pret(base, tmp_path):
    moteur = Moteur(environ={"ALLO_TANTIE_MODE": "demo"}, afficher=False,
                    selecteur=Selecteur(base, P, encodeur=encodeur_factice, dossier_cache=tmp_path))
    e = moteur.nouvel_appel("dioula")
    d = moteur.decide("Il a vendu mon champ sans me demander", "dioula", e)
    assert (d.type, d.fiche_id, d.mode_selection) == ("confirmer", "J-04", MODE_EMBEDDINGS)


# ---------------------------------------------------------------- chargement : jamais de plantage

def test_modele_absent_repli_sur_les_mots_cles_et_journal(base, tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="allo_tantie.moteur"):
        s = Selecteur(base, P, dossier_modele=tmp_path / "pas_de_modele", charger_modele=True, en_arriere_plan=False)
    assert s.mode == MODE_MOTS_CLES and s.echec_chargement == "FileNotFoundError"
    assert "indisponible" in caplog.text and "mots_cles" in caplog.text
    assert s.selectionner("Il prend tout mon argent").fiche_id == "J-04"


def test_reponse_par_mots_cles_pendant_le_chargement(base, tmp_path, monkeypatch):
    feu_vert = threading.Event()

    def chargement_lent(dossier):
        feu_vert.wait(10)
        return encodeur_factice, "test-lent"

    monkeypatch.setattr(selection, "charger_encodeur", chargement_lent)
    s = Selecteur(base, P, charger_modele=True, dossier_cache=tmp_path)
    assert s.mode == MODE_MOTS_CLES                                   # pendant le chargement
    assert s.selectionner("Il prend tout mon argent").fiche_id == "J-04"
    feu_vert.set()
    assert s.attendre_modele(10) is True
    assert s.selectionner("Il a vendu mon champ sans me demander").mode == MODE_EMBEDDINGS


def test_les_embeddings_des_exemples_sont_gardes_en_cache(base, tmp_path):
    appels = []

    def encodeur_compte(textes):
        appels.append(len(textes))
        return encodeur_factice(textes)

    Selecteur(base, P, encodeur=encodeur_compte, dossier_cache=tmp_path)
    nombre_d_exemples = appels[0]
    assert nombre_d_exemples > 40 and len(list(tmp_path.glob("exemples_*.npy"))) == 1
    appels.clear()
    s = Selecteur(base, P, encodeur=encodeur_compte, dossier_cache=tmp_path)
    assert appels == []                                    # relu depuis le disque
    s.selectionner("Il prend tout mon argent")
    assert appels == [1]                                   # seule la question est encodée
