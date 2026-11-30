"""Répétition de la démo en console : les 5 scènes, de la question jusqu'au transfert.

Sert à répéter, et de démo de secours si le simulateur plante. Chaque scène est jouée comme
un vrai appel : la femme parle ou tape une touche, Tantie répond. Pour chaque tour, on affiche
les sons joués (ou le repli français avec « audio dioula à venir »), les sous-titres, puis le JSON reçu par la console.

La femme suit un rôle simple décrit dans chaque scène (la fiche qu'elle cherche, si elle est
en danger, si elle accepte le résumé). Ainsi la répétition reste juste même si Tantie pose
d'abord la question du danger : elle y répond comme une vraie appelante.

Usage :
    .venv\\Scripts\\python scripts/repetition_demo.py                  # les 5 scènes
    .venv\\Scripts\\python scripts/repetition_demo.py --scene 4        # une seule scène
    .venv\\Scripts\\python scripts/repetition_demo.py --pause          # Entrée entre chaque tour (démo de secours)
    .venv\\Scripts\\python scripts/repetition_demo.py --forcer-demo    # mode demo même si le .env manque
    .venv\\Scripts\\python scripts/repetition_demo.py --sans-modele    # répéter le repli par mots-clés
Code de sortie : 0 si chaque scène finit comme prévu, 1 sinon (le détail est affiché).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import textwrap
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from moteur import config  # noqa: E402
from moteur.donnees import charger_base  # noqa: E402
from moteur.modeles import Decision, EtatAppel  # noqa: E402
from moteur.moteur import Moteur  # noqa: E402
from moteur.selection import ID_DANGER, Selecteur  # noqa: E402

MAX_TOURS = 15
LARGEUR = 92


@dataclass(frozen=True)
class Scene:
    titre: str
    question: str
    fiche: str | None                          # la fiche qu'elle cherche : elle tape 1 quand on la lui propose
    en_danger: bool = False                    # elle répond oui à « Tu es en danger là, maintenant ? »
    mineure: bool = False                      # sa réponse à P-AGE « Tu as moins de 18 ans ? »
    touches_apres_fiche: tuple[str, ...] = ("0",)   # après la lecture : 1 pour J-02, puis 0 pour la conseillère
    consentement: str = "1"                    # sa réponse à P-CONS : 1 = oui, 2 = non
    fin_attendue: str = "transfert"
    fiches_attendues: tuple[str, ...] = ()
    priorite_attendue: str = "normale"


SCENES = (
    Scene("Cas 1 : violences physiques, puis l'ordonnance de protection", "Mon mari me bat", "J-01",
          touches_apres_fiche=("1", "0"), consentement="1", fiches_attendues=("J-01", "J-02")),
    Scene("Cas 2 : déni de ressources (elle refuse le résumé)", "Il prend tout mon argent", "J-04",
          consentement="2", fiches_attendues=("J-04",)),
    Scene("Cas 3 : mariage forcé d'une mineure (l'âge est demandé)", "On veut me marier, j'ai 15 ans", "A-01",
          mineure=True, consentement="1", fiches_attendues=("A-01",), priorite_attendue="urgente"),
    Scene("Danger dit à demi-mot", "Je suis dans les toilettes, il cherche la clé", None, en_danger=True,
          fin_attendue="transfert_urgent", fiches_attendues=(ID_DANGER,), priorite_attendue="urgente"),
    Scene("Question hors sujet : pas de réponse inventée", "Comment on prépare la sauce graine ?", None,
          consentement="1", fiches_attendues=("X-00",)),
)


@dataclass
class Bilan:
    scene: Scene
    ecarts: list[str] = field(default_factory=list)
    sons: int = 0
    audios_manquants: int = 0
    fiches: list[str] = field(default_factory=list)
    priorite: str | None = None

    @property
    def ok(self) -> bool:
        return not self.ecarts


def reaction(scene: Scene, d: Decision, touches_restantes: list[str], menu_secours: dict[str, str]):
    """Ce que fait la femme après la décision d : ("parle", texte), ("touche", "1"), ou None (fin)."""
    if d.transfert is not None or d.fin_appel or d.type == "attente":
        return None
    if d.type == "accueil":
        return ("parle", scene.question)
    if d.type == "confirmer":
        if d.fiche_id == ID_DANGER:
            return ("touche", "1" if scene.en_danger else "2")
        return ("touche", "1" if d.fiche_id == scene.fiche else "2")
    if d.type == "age":
        return ("touche", "1" if scene.mineure else "2")
    if d.type == "fiche":
        return ("touche", touches_restantes.pop(0) if touches_restantes else "0")
    if d.type == "consentement":
        return ("touche", scene.consentement)
    if d.type == "incertain":
        if scene.en_danger:
            return ("touche", "9")      # Tantie ne comprend pas : elle tape 9, annoncé dès l'accueil
        if d.phrase_code == "P-INC-2" and scene.fiche in menu_secours.values():
            return ("touche", next(t for t, c in menu_secours.items() if c == scene.fiche))
        return ("parle", scene.question)  # « Tu peux redire ? » : elle redit sa question
    return None


def afficher(d: Decision, ecrire: Callable[[str], None], duree_ms: float | None = None) -> None:
    details = [x for x in (
        f"score {d.score:.3f}" if d.score is not None else "",
        d.motif,
        d.mode_selection or "",
        f"décision en {duree_ms:.0f} ms" if duree_ms is not None else "",
    ) if x]
    ecrire(f"  [Tantie] {d.type}" + (f"  ({', '.join(details)})" if details else ""))
    for e in d.a_jouer:
        son = f"audio/{e.audio}" if e.audio else "pas d'audio : sous-titre seul"
        marques = "".join(f" [{b}]" for b in e.bandeaux)
        ecrire(f"      son   : {e.code} -> {son}{marques}")
        texte = e.sous_titre_dioula_fr or e.sous_titre_fr
        etiquette = "sous-titre (ce qu'elle a dit)" if e.sous_titre_dioula_fr else "sous-titre"
        lignes = textwrap.wrap(texte, LARGEUR - 18)
        ecrire(f"      {etiquette} : {lignes[0]}")
        for ligne in lignes[1:]:
            ecrire(f"{'':{len(etiquette) + 9}}{ligne}")
        if e.genre == "fiche" and e.source:
            ecrire(f"      source : {e.source}")
    if d.touches_attendues:
        ecrire(f"      attend : touche {' ou '.join(d.touches_attendues)} ({d.delai_s:.0f} s, puis on repose la question)")


def jouer_scene(moteur: Moteur, scene: Scene, ecrire: Callable[[str], None] = print,
                pause: Callable[[], None] | None = None) -> Bilan:
    bilan = Bilan(scene)
    etat: EtatAppel = moteur.nouvel_appel("dyu")
    menu_secours = moteur.base.phrases["P-INC-2"].menu
    touches = list(scene.touches_apres_fiche)
    d = moteur.accueil(etat)
    afficher(d, ecrire)
    decisions = [d]
    for _ in range(MAX_TOURS):
        action = reaction(scene, d, touches, menu_secours)
        if action is None:
            break
        if pause:
            pause()
        genre, valeur = action
        if genre == "parle":
            ecrire(f"  [Femme] dit : « {valeur} »")
            debut = time.perf_counter()
            d = moteur.decide(valeur, "dyu", etat)
            afficher(d, ecrire, (time.perf_counter() - debut) * 1000)
        else:
            ecrire(f"  [Femme] tape {valeur}")
            d = moteur.on_key(valeur, etat)
            afficher(d, ecrire)
        decisions.append(d)

    bilan.sons = sum(len(x.a_jouer) for x in decisions)
    bilan.audios_manquants = sum(e.audio_manquant for x in decisions for e in x.a_jouer)
    if d.transfert is None:
        bilan.ecarts.append(f"pas de transfert à la fin (dernière décision : {d.type})")
        return bilan
    ecrire("  [Console de l'écoutante] JSON reçu :")
    for ligne in json.dumps(d.transfert, ensure_ascii=False, indent=2).splitlines():
        ecrire(f"      {ligne}")
    if d.statistique:
        s = d.statistique
        ecrire(f"  [Seule trace gardée] thème {s['theme']}, langue {s['langue']}, heure {s['heure']}")
    bilan.fiches = d.transfert["fiches_donnees"]
    bilan.priorite = d.transfert["priorite_suggeree"]
    if d.type != scene.fin_attendue:
        bilan.ecarts.append(f"fin attendue {scene.fin_attendue}, obtenu {d.type}")
    if tuple(bilan.fiches) != scene.fiches_attendues:
        bilan.ecarts.append(f"fiches attendues {list(scene.fiches_attendues)}, obtenu {bilan.fiches}")
    if bilan.priorite != scene.priorite_attendue:
        bilan.ecarts.append(f"priorité attendue {scene.priorite_attendue}, obtenu {bilan.priorite}")
    return bilan


def repeter(moteur: Moteur, scenes, ecrire: Callable[[str], None] = print,
            pause: Callable[[], None] | None = None) -> list[Bilan]:
    bilans = []
    for numero, scene in scenes:
        ecrire("")
        ecrire("=" * LARGEUR)
        ecrire(f"Scène {numero} sur {len(SCENES)} : {scene.titre}")
        ecrire("=" * LARGEUR)
        bilans.append(jouer_scene(moteur, scene, ecrire, pause))
    ecrire("")
    ecrire("Bilan de la répétition")
    for (numero, _), b in zip(scenes, bilans):
        etat = "OK   " if b.ok else "ÉCART"
        ecrire(f"  Scène {numero}  {etat}  {b.scene.titre}")
        ecrire(f"            fiches {', '.join(b.fiches) or 'aucune'} ; priorité {b.priorite} ;"
               f" {b.audios_manquants} audio(s) dioula à venir sur {b.sons} sons")
        for ecart in b.ecarts:
            ecrire(f"            -> {ecart}")
    manquants = sum(b.audios_manquants for b in bilans)
    if manquants:
        ecrire(f"\n{manquants} son(s) sans audio dioula : le français est joué et le simulateur affiche « audio dioula à venir »."
               " Voir scripts/check_audios.py.")
    return bilans


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scene", type=int, choices=range(1, len(SCENES) + 1), help="jouer une seule scène")
    parser.add_argument("--pause", action="store_true", help="attendre Entrée entre chaque tour")
    parser.add_argument("--forcer-demo", action="store_true", help="mode demo même si le .env manque")
    parser.add_argument("--sans-modele", action="store_true", help="sélection par mots-clés seulement")
    args = parser.parse_args()

    config.charger_env()
    environ = dict(os.environ)
    if args.forcer_demo:
        environ[config.VARIABLE_MODE] = "demo"
    selecteur = None
    if args.sans_modele:
        selecteur = Selecteur(charger_base(), config.lire_parametres_selection())
    moteur = Moteur(environ=environ, selecteur=selecteur)
    if not args.sans_modele:
        print("Chargement du modèle (environ 30 s)...", flush=True)
        if not moteur.selecteur.attendre_modele(300):
            print("ATTENTION : modèle indisponible : la démo continue par mots-clés et touches.")

    scenes = list(enumerate(SCENES, start=1))
    if args.scene:
        scenes = [scenes[args.scene - 1]]
    pause = (lambda: input("      [Entrée pour continuer]")) if args.pause else None
    bilans = repeter(moteur, scenes, print, pause)
    return 0 if all(b.ok for b in bilans) else 1


if __name__ == "__main__":
    sys.exit(main())
