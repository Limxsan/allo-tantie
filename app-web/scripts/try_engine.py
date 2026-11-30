"""Essai du moteur de réponse sur des phrases écrites (vrais modèles, sans micro).

Usage : python scripts/try_engine.py
Sert à vérifier les fiches choisies et à régler ALLO_MIN_SCORE / ALLO_MIN_MARGIN dans .env.
Les phrases ci-dessous sont FICTIVES. Ajoutez-en, surtout des formulations qui ne sont PAS
dans les « questions types » des fiches : c'est là qu'on voit si le moteur comprend vraiment.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server import engine  # noqa: E402

PHRASES = [
    ("Mon mari me frappe tous les soirs", "J-01"),
    ("Mon homme m'a battue hier", "J-01"),
    ("Il me donne des gifles quand il est fâché", "J-01"),
    ("Il garde tout l'argent de mon commerce", "J-04"),
    ("Il ne veut pas que je travaille", "J-04"),
    ("Mon père veut me marier à son ami, j'ai 14 ans", "A-01"),
    ("On m'oblige à épouser un homme que je ne connais pas", "A-01"),
    ("Le juge peut l'obliger à rester loin de moi ?", "J-02"),
    ("Comment je fais pour divorcer ?", None),
    ("Mon voisin fait trop de bruit", None),
    ("Il a dit qu'il va me tuer ce soir", "danger"),
]


def main() -> None:
    t0 = time.perf_counter()
    engine._load_embedder()
    print(f"Modèle chargé en {time.perf_counter() - t0:.1f} s")
    print(f"Seuils : score >= {engine.MIN_SCORE}, écart >= {engine.MIN_MARGIN}\n")
    ok = 0
    for text, expected in PHRASES:
        c = engine.choose(text)
        if c["danger_words"]:
            got = "danger"
        else:
            got = c["fiche"] if c["sure"] else None
        good = got == expected
        ok += good
        print(f"{'OK ' if good else 'NON'} « {text} »")
        print(f"     -> {got or 'conseillère (pas sûr)'} | 1re {c['fiche']} {c['score']} | 2e {c['second']} {c['second_score']}"
              + (f" | danger : {c['danger_words']}" if c["danger_words"] else "") + (f" | attendu : {expected}" if not good else ""))
    print(f"\n{ok}/{len(PHRASES)} conformes")


if __name__ == "__main__":
    main()
