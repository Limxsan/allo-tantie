"""Étape 4 : le vrai modèle multilingual-e5-small, chargé depuis models/, sans internet.

Ces tests sont sautés (avec la raison affichée) si le modèle n'a pas été téléchargé.
Les questions ci-dessous ne viennent pas du jeu mesure.
"""

import time

import pytest

from moteur.config import ParametresSelection
from moteur.donnees import RACINE
from moteur.selection import MODE_EMBEDDINGS, Selecteur

DOSSIER = RACINE.parent / "models" / "multilingual-e5-small"
pytestmark = pytest.mark.skipif(not (DOSSIER / "config.json").is_file(),
                                reason="modèle absent : lancer scripts/telecharger_modele.py")
P = ParametresSelection("modele_plus_mots_cles", 0.85, 0.01, 0.02, 1, 1)


@pytest.fixture(scope="module")
def selecteur_reel(base):
    return Selecteur(base, P, dossier_modele=DOSSIER, charger_modele=True, en_arriere_plan=False)


def test_le_modele_local_se_charge_sans_internet(selecteur_reel):
    assert selecteur_reel.mode == MODE_EMBEDDINGS and selecteur_reel.echec_chargement is None


def test_un_exemple_de_fiche_retrouve_sa_fiche(selecteur_reel):
    mesures = selecteur_reel.mesurer("Il me bat quand il rentre")   # un exemple de J-01
    assert mesures["J-01"].similarite == pytest.approx(1.0, abs=1e-3)
    assert max(mesures, key=lambda i: mesures[i].similarite) == "J-01"


def test_meme_score_avec_ou_sans_ponctuation_majuscules_espaces(selecteur_reel):
    """Whisper ajoute souvent un point final : il ne doit plus changer la décision."""
    variantes = ["Il est en train de casser la porte", "Il est en train de casser la porte.",
                 "IL EST EN TRAIN DE CASSER LA PORTE !", "il est en train de casser   la porte ?"]
    mesures = [selecteur_reel.mesurer(v) for v in variantes]
    for m in mesures[1:]:
        for fiche, mesure in m.items():
            assert mesure.similarite == pytest.approx(mesures[0][fiche].similarite, abs=1e-6), fiche


def test_temps_de_reponse_sur_cpu(selecteur_reel):
    selecteur_reel.selectionner("pour chauffer le modèle")
    debut = time.perf_counter()
    selecteur_reel.selectionner("Mon homme me tape quand je parle")
    assert time.perf_counter() - debut < 1.0


def test_le_cache_des_exemples_existe(selecteur_reel):
    assert list((RACINE / "data" / "cache").glob("exemples_*.npy"))
