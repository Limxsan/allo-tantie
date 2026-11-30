"""Règle le seuil et la marge (et le bonus des mots-clés) sur le jeu REGLAGE, jamais sur le jeu mesure.

Trois versions, chacune avec son meilleur réglage :
  modele_seul            embeddings, sans bonus
  modele_plus_mots_cles  embeddings + petit bonus si un mot-clé fort de la fiche est présent
  mots_cles_seuls        le repli sans modèle (toujours réglé : il sert si le modèle manque)
On garde la meilleure des deux premières, chiffres à l'appui, et on l'écrit dans data/config_moteur.yaml.

Note d'un réglage, sur le jeu reglage :
  +1 par bonne décision, 0 par réponse prudente (doute ou question du danger),
  -1 par danger manqué, -2 par mauvaise fiche proposée (pire qu'un doute, qui mène à une conseillère).
À note égale, le réglage le plus prudent gagne : seuil le plus haut, puis marge la plus grande,
puis bonus le plus petit. À note égale entre deux versions : modele_seul (plus simple).

Usage :
    .venv\\Scripts\\python scripts/tune_threshold.py               # règle et écrit la config
    .venv\\Scripts\\python scripts/tune_threshold.py --sans-ecrire # montre seulement la comparaison
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import Counter
from dataclasses import dataclass, replace

import numpy as np
import yaml

from outils_mesure import POIDS, RACINE, juger, obtenu
from moteur.config import FICHIER_CONFIG, ParametresSelection, lire_dossier_modele
from moteur.donnees import charger_base, charger_scenarios
from moteur.garde_fous import detecter_danger
from moteur.selection import Mesure, Selecteur

SEUILS = [round(float(x), 3) for x in np.arange(0.70, 0.96, 0.005)]
MARGES = [0.0, 0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10]
# Un PETIT bonus (consigne de l'équipe) : 0,05 au plus. Les scores du modèle vont surtout de 0,78
# à 0,90 ; un bonus plus gros pèserait autant que le modèle lui-même.
BONUS = [0.01, 0.02, 0.03, 0.04, 0.05]
SEUILS_MOTS_CLES = [1, 2, 3]
MARGES_MOTS_CLES = [0, 1]
BASE_PARAMS = ParametresSelection("", 1.0, 0.0, 0.0, 1, 1)


@dataclass
class Bilan:
    version: str
    parametres: ParametresSelection
    note: int
    compte: Counter
    echecs: list   # (scénario, obtenu, suivante, verdict)

    def en_dict(self) -> dict:
        p = self.parametres
        return {
            "note": self.note,
            "bons": self.compte["bon"], "prudents": self.compte["prudent"],
            "dangers_manques": self.compte["danger_manque"], "mauvaises_fiches": self.compte["mauvaise_fiche"],
            "seuil": p.seuil if self.version != "mots_cles_seuls" else p.seuil_mots_cles,
            "marge": p.marge if self.version != "mots_cles_seuls" else p.marge_mots_cles,
            "bonus_mot_cle": p.bonus_mot_cle,
        }


def noter(prepares, selecteur: Selecteur, version: str, parametres: ParametresSelection) -> Bilan:
    compte: Counter = Counter()
    echecs = []
    for scenario, danger, mesures in prepares:
        resultat = selecteur.decider(mesures, parametres)   # même avec un mot de danger : la fiche en réserve
        premier, suivante = obtenu(danger, resultat)
        verdict = juger(scenario, premier, suivante)
        compte[verdict] += 1
        if verdict != "bon":
            echecs.append((scenario, premier, suivante, verdict))
    note = sum(POIDS[v] * n for v, n in compte.items())
    return Bilan(version, parametres, note, compte, echecs)


def meilleur(bilans: list[Bilan]) -> Bilan:
    def cle(b: Bilan):
        p = b.parametres
        return (b.note, p.seuil, p.marge, -p.bonus_mot_cle, p.seuil_mots_cles, p.marge_mots_cles)
    return max(bilans, key=cle)


def regler(prepares, selecteur: Selecteur) -> dict[str, Bilan]:
    sans_modele = [(s, d, {i: Mesure(None, m.mots_forts) for i, m in ms.items()}) for s, d, ms in prepares]
    resultats = {
        "mots_cles_seuls": meilleur([
            noter(sans_modele, selecteur, "mots_cles_seuls",
                  replace(BASE_PARAMS, version="mots_cles_seuls", seuil_mots_cles=sm, marge_mots_cles=mm))
            for sm in SEUILS_MOTS_CLES for mm in MARGES_MOTS_CLES
        ])
    }
    if selecteur.pret:
        for version, bonus_possibles in (("modele_seul", [0.0]), ("modele_plus_mots_cles", BONUS)):
            resultats[version] = meilleur([
                noter(prepares, selecteur, version,
                      replace(BASE_PARAMS, version=version, seuil=s, marge=m, bonus_mot_cle=b))
                for s in SEUILS for m in MARGES for b in bonus_possibles
            ])
    return resultats


def stabilite(prepares, selecteur: Selecteur, bilan: Bilan) -> str:
    """La note autour du seuil choisi : un seuil sur une crête étroite est fragile."""
    p = bilan.parametres
    notes = []
    for ecart in (-0.02, -0.01, 0.0, 0.01, 0.02):
        b = noter(prepares, selecteur, bilan.version, replace(p, seuil=round(p.seuil + ecart, 3)))
        notes.append(f"{p.seuil + ecart:.3f} -> {b.note}")
    return " | ".join(notes)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sans-ecrire", action="store_true", help="ne pas écrire data/config_moteur.yaml")
    args = parser.parse_args()

    base = charger_base()
    scenarios = [s for s in charger_scenarios(fiches=base.fiches) if s.jeu == "reglage"]
    print(f"Jeu reglage : {len(scenarios)} scénarios (le jeu mesure n'est pas lu).")
    print("Chargement du modèle...")
    selecteur = Selecteur(base, BASE_PARAMS, dossier_modele=lire_dossier_modele(),
                          charger_modele=True, en_arriere_plan=False)
    if not selecteur.pret:
        print(f"ATTENTION : modèle indisponible ({selecteur.echec_chargement}) : seul le repli par mots-clés est réglé.")

    mots_danger = (*base.danger_fr, *base.danger_dioula)
    prepares = [(s, detecter_danger(s.question, mots_danger), selecteur.mesurer(s.question)) for s in scenarios]
    resultats = regler(prepares, selecteur)

    print("\nVersion                 note  bons  prudents  dangers manqués  mauvaises fiches  seuil   marge  bonus")
    for version, b in resultats.items():
        d = b.en_dict()
        print(f"{version:22}  {d['note']:4}  {d['bons']:4}  {d['prudents']:8}  {d['dangers_manques']:15}"
              f"  {d['mauvaises_fiches']:16}  {d['seuil']:<6}  {d['marge']:<5}  {d['bonus_mot_cle']}")

    versions_modele = [resultats[v] for v in ("modele_seul", "modele_plus_mots_cles") if v in resultats]
    if versions_modele:
        choisi = versions_modele[0]
        if len(versions_modele) == 2 and versions_modele[1].note > versions_modele[0].note:
            choisi = versions_modele[1]
        print(f"\nVersion gardée : {choisi.version} (note {choisi.note} sur {len(scenarios)}).")
        print(f"Stabilité autour du seuil : {stabilite(prepares, selecteur, choisi)}")
    else:
        choisi = resultats["mots_cles_seuls"]

    print("\nScénarios du jeu reglage pas « bons » avec la version gardée :")
    for scenario, premier, suivante, verdict in choisi.echecs:
        print(f"  {scenario.id} [{verdict}] attendu {scenario.attendu}, obtenu {premier}"
              f"{' puis ' + suivante if suivante else ''} : {scenario.question}")

    if args.sans_ecrire:
        print("\n--sans-ecrire : data/config_moteur.yaml n'est pas modifié.")
        return

    mc = resultats["mots_cles_seuls"].parametres
    p = choisi.parametres
    maintenant = dt.datetime.now().astimezone()
    contenu = {
        "selection": {
            "version": choisi.version,
            "seuil": float(p.seuil) if versions_modele else float("inf"),
            "marge": float(p.marge),
            "bonus_mot_cle": float(p.bonus_mot_cle),
            "seuil_mots_cles": int(mc.seuil_mots_cles),
            "marge_mots_cles": int(mc.marge_mots_cles),
        },
        "reglage": {
            "date": maintenant.strftime("%Y-%m-%d %H:%M"),
            "jeu": "reglage",
            "scenarios": len(scenarios),
            "modele": (RACINE.parent / "models" / "multilingual-e5-small" / "REVISION.txt").read_text(encoding="utf-8").split()
            if selecteur.pret else None,
            "comparaison": {v: b.en_dict() for v, b in resultats.items()},
        },
    }
    entete = (
        f"# Écrit par scripts/tune_threshold.py le {maintenant:%d/%m/%Y à %H:%M}, sur le jeu REGLAGE "
        f"({len(scenarios)} scénarios).\n"
        "# Le jeu mesure n'a jamais servi au réglage. Ne pas modifier à la main : relancer le script.\n"
    )
    FICHIER_CONFIG.write_text(entete + yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"\nÉcrit : {FICHIER_CONFIG.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
