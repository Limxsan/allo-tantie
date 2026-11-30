"""Aucune génération libre : tout ce que Tantie dit est une fiche ou une phrase du dépôt, mot pour mot.

On fait jouer des centaines d'appels au hasard (questions, touches, silences) et on vérifie
chaque son produit. Puis on vérifie qu'aucune bibliothèque de génération n'est utilisée.
"""

import random
import re

from server.engine.donnees import RACINE, charger_scenarios

from .aides import DEMO, PRODUCTION, SelecteurFactice, moteur_demo, proposer

TOUCHES = list("0123456789#") + ["*", "", "12"]


def verifier_decision(decision, base):
    for e in decision.a_jouer:
        if e.genre == "fiche":
            assert e.code in base.fiches, e.code
            assert e.sous_titre_fr == base.fiches[e.code].texte_fr
        else:
            assert e.genre == "phrase" and e.code in base.phrases, e.code
            assert e.sous_titre_fr == base.phrases[e.code].texte_fr


def jouer_au_hasard(moteur, graine: int, nombre_d_appels: int = 150):
    hasard = random.Random(graine)
    questions = [s.question for s in charger_scenarios(fiches=moteur.base.fiches)] + ["", "???"]
    decisions = 0
    for _ in range(nombre_d_appels):
        etat = moteur.nouvel_appel(hasard.choice(["dioula", "fr"]))
        verifier_decision(moteur.accueil(etat), moteur.base)
        for _ in range(hasard.randint(1, 12)):
            action = hasard.random()
            if action < 0.4:
                d = moteur.decide(hasard.choice(questions), etat.langue, etat)
            elif action < 0.85:
                d = moteur.on_key(hasard.choice(TOUCHES), etat)
            else:
                d = moteur.on_timeout(etat)
            verifier_decision(d, moteur.base)
            decisions += 1
            if d.fin_appel:
                break
    return decisions


def test_aucune_generation_en_mode_demo():
    reponses = {s: proposer(f) for s, f in [("Mon mari me frappe", "J-01"), ("Il prend tout mon argent", "J-04")]}
    moteur = moteur_demo(reponses, environ=DEMO)
    assert jouer_au_hasard(moteur, graine=2026) > 500


def test_aucune_generation_en_mode_production():
    moteur = moteur_demo(environ=PRODUCTION)
    assert jouer_au_hasard(moteur, graine=1308) > 500


def test_avec_le_vrai_selecteur_par_mots_cles():
    from server.engine.config import ParametresSelection
    from server.engine.moteur import Moteur
    from server.engine.selection import Selecteur

    base = moteur_demo().base
    moteur = Moteur(environ=DEMO, afficher=False,
                    selecteur=Selecteur(base, ParametresSelection("mots_cles", 1, 0, 0, 1, 1)))
    assert jouer_au_hasard(moteur, graine=116) > 500


def test_le_moteur_n_utilise_aucune_bibliotheque_de_generation():
    interdits = re.compile(r"\b(openai|anthropic|langchain|llama|ollama|generate\(|pipeline\(|text-generation)\b")
    for fichier in (RACINE / "server" / "engine").glob("*.py"):
        assert not interdits.search(fichier.read_text(encoding="utf-8")), fichier.name


def test_le_moteur_ne_fabrique_aucune_phrase():
    """Le sous-titre vient toujours des données : aucune concaténation de texte pour l'appelante."""
    source = (RACINE / "server" / "engine" / "moteur.py").read_text(encoding="utf-8")
    assert "sous_titre_fr=f.texte_fr" in source and "sous_titre_fr=p.texte_fr" in source
    assert source.count("sous_titre_fr=") == 2
