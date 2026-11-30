"""La répétition de la démo (scripts/repetition_demo.py) : les 5 scènes finissent comme prévu.

Avec le vrai modèle, sans le modèle (repli par mots-clés), et en mode production (écart signalé).
"""

import pytest

from scripts.repetition_demo import SCENES, Scene, jouer_scene, repeter
from server.engine.config import ParametresSelection, lire_parametres_selection
from server.engine.donnees import RACINE
from server.engine.moteur import Moteur
from server.engine.selection import Selecteur

from .aides import DEMO, PRODUCTION, moteur_demo, proposer

TOUTES = list(enumerate(SCENES, start=1))


def lignes_de(moteur, scenes=TOUTES, pause=None):
    lignes = []
    return repeter(moteur, scenes, lignes.append, pause), lignes


def test_les_5_scenes_sont_celles_de_la_demo():
    assert [s.question for s in SCENES] == [
        "Mon mari me bat", "Il prend tout mon argent", "On veut me marier, j'ai 15 ans",
        "Je suis dans les toilettes, il cherche la clé", "Comment on prépare la sauce graine ?",
    ]


def test_sans_le_modele_les_5_scenes_aboutissent(base):
    moteur = Moteur(environ=DEMO, afficher=False, selecteur=Selecteur(base, lire_parametres_selection()))
    bilans, lignes = lignes_de(moteur)
    assert [b.ecarts for b in bilans] == [[]] * 5
    texte = "\n".join(lignes)
    assert "[Femme] tape 9" in texte            # danger à demi-mot sans modèle : elle tape 9
    assert texte.count("[Console de l'écoutante] JSON reçu") == 5
    assert "Ton mari te frappe, c'est ça ?" in texte and "audio à venir" in texte


def test_en_production_l_ecart_est_signale():
    moteur = moteur_demo({"Mon mari me bat": proposer("J-01")}, environ=PRODUCTION)
    bilan = jouer_scene(moteur, SCENES[0], lambda ligne: None)
    assert not bilan.ok and any("fiches attendues" in e for e in bilan.ecarts)


def test_elle_repond_non_a_une_question_du_danger_inattendue():
    moteur = moteur_demo({"Mon mari me bat": proposer("U-01", suivante="J-01")})
    lignes = []
    bilan = jouer_scene(moteur, SCENES[0], lignes.append)
    texte = "\n".join(lignes)
    assert bilan.ok
    assert texte.index("Tu es en danger là, maintenant ?") < texte.index("[Femme] tape 2")
    assert texte.index("[Femme] tape 2") < texte.index("Ton mari te frappe, c'est ça ?")


def test_pause_entre_chaque_tour():
    moteur = moteur_demo({"Il prend tout mon argent": proposer("J-04")})
    pauses = []
    jouer_scene(moteur, SCENES[1], lambda ligne: None, pause=lambda: pauses.append(1))
    assert len(pauses) == 4   # un arrêt avant chaque geste : question, 1 (oui), 0, 2 (pas de résumé)


def test_si_tantie_ne_comprend_pas_elle_prend_le_menu_a_touches():
    moteur = moteur_demo()   # le sélecteur factice ne comprend rien
    scene = Scene("essai", "question fictive", "J-01", fiches_attendues=("J-01",))
    lignes = []
    bilan = jouer_scene(moteur, scene, lignes.append)
    texte = "\n".join(lignes)
    assert bilan.ok
    assert texte.index("Tape 1 si ton mari te frappe") < texte.index("[Femme] tape 1")


DOSSIER_MODELE = RACINE / "models" / "multilingual-e5-small"


@pytest.mark.skipif(not (DOSSIER_MODELE / "config.json").is_file(),
                    reason="modèle absent : lancer scripts/telecharger_modele.py")
def test_avec_le_vrai_modele_les_5_scenes_aboutissent():
    moteur = Moteur(environ=DEMO, afficher=False)
    assert moteur.selecteur.attendre_modele(180)
    bilans, lignes = lignes_de(moteur)
    assert [b.ecarts for b in bilans] == [[]] * 5
    assert "embeddings" in "\n".join(lignes)
