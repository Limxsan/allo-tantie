"""Joue les 5 scènes de la démo contre le serveur EN MARCHE, comme le simulateur du navigateur.

Pour chaque scène : décrocher, choisir la langue au menu P-LANG (1 dioula, 2 français), écrire la
question dans le champ texte, puis répondre aux questions de Tantie selon le rôle de la scène. En
même temps, le script écoute la console de l'écoutante (flux /console/stream) et vérifie que chaque
JSON de transfert y arrive bien, avec la bonne langue. Sert à répéter, et à vérifier le conteneur Docker.

Usage :
    python scripts/jouer_scenes.py                      # serveur sur http://localhost:8000, en dioula
    python scripts/jouer_scenes.py http://localhost:8000 --langue fr
    python scripts/jouer_scenes.py http://localhost:8001 --langue dyu --scene 1
Le jeton de la console est lu dans le .env (ALLO_CONSOLE_TOKEN). Code de sortie : 0 si tout va bien.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

DEPOT = Path(__file__).resolve().parents[2]
MENU = {"J-01": "1", "J-04": "2", "A-01": "3"}

SCENES = [
    {"titre": "Cas 1 : « Mon mari me bat », puis J-02", "question": "Mon mari me bat", "fiche": "J-01",
     "touches_apres_fiche": ["1", "0"], "consentement": "1", "fin": "transfert",
     "fiches": ["J-01", "J-02"], "priorite": "normale"},
    {"titre": "Cas 2 : « Il prend tout mon argent »", "question": "Il prend tout mon argent", "fiche": "J-04",
     "consentement": "2", "fin": "transfert", "fiches": ["J-04"], "priorite": "normale"},
    {"titre": "Cas 3 : « On veut me marier, j'ai 15 ans »", "question": "On veut me marier, j'ai 15 ans",
     "fiche": "A-01", "mineure": True, "consentement": "1", "fin": "transfert", "fiches": ["A-01"],
     "priorite": "urgente"},
    {"titre": "Danger à demi-mot", "question": "Je suis dans les toilettes, il cherche la clé", "fiche": None,
     "danger": True, "fin": "transfert_urgent", "fiches": ["U-01"], "priorite": "urgente"},
    {"titre": "Question hors sujet", "question": "Comment on prépare la sauce graine ?", "fiche": None,
     "consentement": "1", "fin": "transfert", "fiches": ["X-00"], "priorite": "normale"},
]


def lire_jeton() -> str:
    jeton = os.environ.get("ALLO_CONSOLE_TOKEN", "")
    env = DEPOT / ".env"
    if not jeton and env.exists():
        for ligne in env.read_text(encoding="utf-8").splitlines():
            if ligne.startswith("ALLO_CONSOLE_TOKEN="):
                jeton = ligne.split("=", 1)[1].strip()
    return jeton


def appeler(base: str, chemin: str, corps: dict | None = None, methode: str = "POST") -> dict:
    donnees = json.dumps(corps).encode() if corps is not None else None
    requete = urllib.request.Request(base + chemin, data=donnees, method=methode,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=60) as reponse:
        return json.loads(reponse.read())


def ecouter_console(base: str, jeton: str, recus: list, pret: threading.Event) -> None:
    """Comme la console de l'écoutante : reçoit les transferts (Server-Sent Events)."""
    url = f"{base}/console/stream?token={urllib.parse.quote(jeton)}"
    with urllib.request.urlopen(url, timeout=3600) as flux:
        pret.set()
        for ligne in flux:
            ligne = ligne.decode("utf-8").strip()
            if ligne.startswith("data: "):
                recus.append(json.loads(ligne[6:]))


def reaction(scene: dict, r: dict, touches: list[str]):
    """Ce que fait la femme après la réponse r : ("touche", "1"), ("texte", "...") ou None."""
    if r["ended"]:
        return None
    etat, joues = r["state"], [p["code"] for p in r["play"]]
    if etat == "confirmation":
        if "P-CONF-U01" in joues:
            return ("touche", "1" if scene.get("danger") else "2")
        attendue = "P-CONF-" + scene["fiche"].replace("-", "") if scene["fiche"] else None
        return ("touche", "1" if attendue in joues else "2")
    if etat == "age":
        return ("touche", "1" if scene.get("mineure") else "2")
    if etat == "apres_fiche":
        return ("touche", touches.pop(0) if touches else "0")
    if etat == "consentement":
        return ("touche", scene.get("consentement", "2"))
    if etat in ("accueil", "question", "menu_secours"):
        if scene.get("danger"):
            return ("touche", "9")      # Tantie ne comprend pas : elle tape 9, annoncé dès l'accueil
        if etat == "menu_secours" and scene["fiche"]:
            return ("touche", MENU[scene["fiche"]])
        return ("texte", scene["question"])
    return None


def montrer(r: dict) -> None:
    for p in r["play"]:
        bandeaux = "".join(f" [{b}]" for b in p.get("bandeaux", []))
        son = p["url"] or "pas d'audio"
        print(f"    Tantie {p['code']:12} {son}{bandeaux}")
        print(f"           « {p['text'][:110]}{'…' if len(p['text']) > 110 else ''} »")


TOUCHE_LANGUE = {"dyu": "1", "fr": "2"}       # menu P-LANG
LANGUE_CONSOLE = {"fr": "fr", "dyu": "dioula"}  # champ « langue » du JSON de transfert


def jouer(base: str, scene: dict, langue: str) -> tuple[list[str], dict | None]:
    r = appeler(base, "/call/start")
    cid = r["call_id"]
    montrer(r)
    print(f"  Femme tape {TOUCHE_LANGUE[langue]} ({langue})")
    r = appeler(base, f"/call/{cid}/key", {"key": TOUCHE_LANGUE[langue]})
    montrer(r)
    touches = list(scene.get("touches_apres_fiche", ["0"]))
    action = ("texte", scene["question"])
    for _ in range(15):
        if action is None:
            break
        genre, valeur = action
        if genre == "texte":
            print(f"  Femme écrit « {valeur} »")
            r = appeler(base, f"/call/{cid}/text", {"text": valeur})
        else:
            print(f"  Femme tape {valeur}")
            r = appeler(base, f"/call/{cid}/key", {"key": valeur})
        montrer(r)
        action = reaction(scene, r, touches)
    ecarts = []
    t = r.get("transfer")
    if not t:
        return [f"pas de transfert (état {r['state']})"], None
    if t["fiches_donnees"] != scene["fiches"]:
        ecarts.append(f"fiches {t['fiches_donnees']} au lieu de {scene['fiches']}")
    if t["priorite_suggeree"] != scene["priorite"]:
        ecarts.append(f"priorité {t['priorite_suggeree']} au lieu de {scene['priorite']}")
    if t["langue"] != LANGUE_CONSOLE[langue]:
        ecarts.append(f"langue {t['langue']} au lieu de {LANGUE_CONSOLE[langue]}")
    urgent = "P-TRF-URG" in [p["code"] for p in r["play"]]
    if (scene["fin"] == "transfert_urgent") != urgent:
        ecarts.append(f"fin attendue {scene['fin']}")
    return ecarts, t


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?", default="http://localhost:8000")
    parser.add_argument("--langue", choices=sorted(TOUCHE_LANGUE), default="dyu")
    parser.add_argument("--scene", type=int, choices=range(1, len(SCENES) + 1), help="une seule scène (1 à 5)")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    debut = time.time()
    while True:   # le serveur répond, et le modèle e5 est chargé (sinon : mots-clés seulement)
        try:
            sante = appeler(base, "/health", methode="GET")
            if sante["selection"] == "embeddings" or time.time() - debut > 180:
                break
        except OSError:
            pass
        time.sleep(2)
    print(f"Serveur {base} : {json.dumps(sante, ensure_ascii=False)}\n")

    recus: list[dict] = []
    pret = threading.Event()
    threading.Thread(target=ecouter_console, args=(base, lire_jeton(), recus, pret), daemon=True).start()
    if not pret.wait(10):
        print("Console injoignable (jeton ALLO_CONSOLE_TOKEN ?)")
        return 1

    bilans = []
    for i, scene in enumerate(SCENES, start=1):
        if args.scene and i != args.scene:
            continue
        print(f"=== Scène {i} ({args.langue}) : {scene['titre']}")
        ecarts, transfert = jouer(base, scene, args.langue)
        time.sleep(2.5)   # la console bat toutes les secondes (voir BATTEMENT_S dans server/main.py)
        if transfert is not None and transfert not in recus:
            ecarts.append("JSON pas reçu par la console")
        if transfert is not None:
            print(f"  Console : reçu {json.dumps(transfert, ensure_ascii=False)}")
        bilans.append((scene["titre"], ecarts))
        print()
    print("Bilan")
    for titre, ecarts in bilans:
        print(f"  {'OK   ' if not ecarts else 'ÉCART'} {titre}" + (f" : {'; '.join(ecarts)}" if ecarts else ""))
    return 0 if all(not e for _, e in bilans) else 1


if __name__ == "__main__":
    sys.exit(main())
