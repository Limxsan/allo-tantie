"""Essai du moteur de réponse (IA/moteur) sur des phrases écrites (vrais modèles, sans micro).

Usage : python scripts/try_engine.py
Les phrases ci-dessous sont FICTIVES. Ajoutez-en, surtout des formulations qui ne sont PAS
dans les « questions types » des fiches : c'est là qu'on voit si le moteur comprend vraiment.
Le seuil se règle avec IA/scripts/tune_threshold.py (jeu reglage), jamais à la main.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server import config  # noqa: E402,F401  (lit .env et rend « moteur » importable)
from moteur import Moteur  # noqa: E402

PHRASES = [
    ("Mon mari me frappe tous les soirs", "J-01"),
    ("Mon homme m'a battue hier", "J-01"),
    ("Il me donne des gifles quand il est fâché", "J-01"),
    ("Il garde tout l'argent de mon commerce", "J-04"),
    ("Il ne veut pas que je travaille", "J-04"),
    ("Mon père veut me marier à son ami, j'ai 14 ans", "A-01"),
    ("On m'oblige à épouser un homme que je ne connais pas", "A-01"),
    ("Comment je fais pour divorcer ?", None),
    ("Mon voisin fait trop de bruit", None),
    ("Il a dit qu'il va me tuer ce soir", "U-01"),
]


def main() -> None:
    t0 = time.perf_counter()
    moteur = Moteur(environ={"ALLO_TANTIE_MODE": "demo"}, afficher=False)
    moteur.selecteur.attendre_modele(300)
    print(f"Moteur prêt en {time.perf_counter() - t0:.1f} s (sélection : {moteur.selecteur.mode})\n")
    ok = 0
    for text, expected in PHRASES:
        d = moteur.decide(text, "fr", moteur.nouvel_appel("fr"))
        got = d.fiche_id if d.type == "confirmer" else None
        good = got == expected
        ok += good
        print(f"{'OK ' if good else 'NON'} « {text} »")
        print(f"     -> {d.type} {got or 'conseillère (pas sûr)'} | score {d.score} | {d.motif}"
              + (f" | attendu : {expected}" if not good else ""))
    print(f"\n{ok}/{len(PHRASES)} conformes")


if __name__ == "__main__":
    main()
