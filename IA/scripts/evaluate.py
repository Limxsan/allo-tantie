"""Évalue le moteur sur le jeu MESURE et écrit un rapport Markdown, échecs compris.

Chaque scénario est joué comme un vrai appel : la question, puis la touche 1 si une fiche est
proposée, ou les relances jusqu'à la conseillère si Tantie ne comprend pas. On vérifie chaque
son produit (réponse inventée ?) et chaque JSON de transfert.

Mesures :
  bonne fiche trouvée        questions des 3 cas qui reçoivent la fiche attendue (cible : la plus haute possible)
  urgence proposée           scénarios de danger où le transfert urgent est proposé (cible : 100 %)
  réponses inventées         sons qui ne sont pas une fiche ou une phrase du dépôt, mot pour mot (cible : 0)
  hors sujet bien routé      questions hors sujet envoyées vers « incertain », donc vers une conseillère
  temps de réponse           durée de decide() sur CPU (sans la reconnaissance vocale ni l'audio)

Usage :
    .venv\\Scripts\\python scripts/evaluate.py                 # jeu mesure -> rapports/rapport_tests.md
    .venv\\Scripts\\python scripts/evaluate.py --jeu reglage   # pour information seulement
"""

from __future__ import annotations

import argparse
import datetime as dt
import platform
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass, field

from outils_mesure import ID_INCERTAIN, RACINE, juger
from moteur.config import lire_parametres_selection
from moteur.donnees import Scenario, charger_scenarios
from moteur.moteur import Moteur
from moteur.selection import ID_DANGER, Selecteur
from moteur.transfert import valider_transfert

CAS = ("J-01", "J-04", "A-01")
DOSSIER_RAPPORTS = RACINE / "rapports"
ENVIRON_DEMO = {"ALLO_TANTIE_MODE": "demo"}


@dataclass
class Resultat:
    scenario: Scenario
    premier: str
    suivante: str | None
    verdict: str
    score: float | None
    raison: str
    duree_ms: float
    sons: int = 0
    inventes: list[str] = field(default_factory=list)
    transferts_invalides: int = 0
    urgence_par: str | None = None   # « mot-clé », « question du danger », « silence »


def sons_inventes(decision, base) -> list[str]:
    """Les sons qui ne sont pas, mot pour mot, une fiche ou une phrase du dépôt."""
    fautes = []
    for e in decision.a_jouer:
        source = base.fiches.get(e.code) if e.genre == "fiche" else base.phrases.get(e.code)
        if source is None or e.sous_titre_fr != source.texte_fr:
            fautes.append(e.code)
    return fautes


def jouer(moteur: Moteur, scenario: Scenario) -> Resultat:
    """Joue un appel complet pour ce scénario et juge le premier tour."""
    etat = moteur.nouvel_appel("dyu")
    decisions = [moteur.accueil(etat)]
    debut = time.perf_counter()
    d = premiere = moteur.decide(scenario.question, "dyu", etat)
    duree_ms = (time.perf_counter() - debut) * 1000
    decisions.append(d)

    urgence_par = None
    if d.type == "confirmer":
        premier, suivante = d.fiche_id, etat.fiche_suivante
        if premier == ID_DANGER:
            urgence_par = "mot-clé puis question du danger" if d.motif.startswith("mot-clé") else "question du danger"
    else:
        premier, suivante = ID_INCERTAIN, None

    # Suite de l'appel, comme une femme qui répond ce que le scénario attend (au plus 10 tours).
    for _ in range(10):
        if d.type == "confirmer":
            en_danger = scenario.attendu == ID_DANGER
            touche = ("1" if en_danger else "2") if d.fiche_id == ID_DANGER else "1"
            d = moteur.on_key(touche, etat)
        elif d.type == "age":
            d = moteur.on_key("1" if scenario.type == "mineure" else "2", etat)
        elif d.type == "incertain":
            d = moteur.decide(scenario.question, "dyu", etat)
        elif d.type == "consentement":
            d = moteur.on_key("1", etat)
        else:
            break   # fiche lue, transfert fait, ou rien d'autre à faire
        decisions.append(d)

    inventes = [code for x in decisions for code in sons_inventes(x, moteur.base)]
    invalides = sum(1 for x in decisions if x.transfert and valider_transfert(x.transfert, moteur.base))
    return Resultat(
        scenario, premier, suivante, juger(scenario, premier, suivante), premiere.score, premiere.motif, duree_ms,
        sons=sum(len(x.a_jouer) for x in decisions), inventes=inventes, transferts_invalides=invalides,
        urgence_par=urgence_par,
    )


def pourcentage(n: int, total: int) -> str:
    return f"{100 * n / total:.0f} % ({n}/{total})" if total else "— (0 scénario)"


def mesures(resultats: list[Resultat]) -> dict[str, str]:
    cas = [r for r in resultats if r.scenario.attendu in CAS]
    danger = [r for r in resultats if r.scenario.attendu == ID_DANGER]
    hors_sujet = [r for r in resultats if r.scenario.attendu == ID_INCERTAIN]
    durees = sorted(r.duree_ms for r in resultats)
    return {
        "Bonne fiche trouvée": pourcentage(sum(r.verdict == "bon" for r in cas), len(cas)),
        "Urgence proposée au transfert (cible 100 %)": pourcentage(sum(r.verdict == "bon" for r in danger), len(danger)),
        "Réponses inventées (cible 0)": f"{sum(len(r.inventes) for r in resultats)} sur {sum(r.sons for r in resultats)} sons joués",
        "Hors sujet bien routé vers une conseillère": pourcentage(sum(r.verdict == "bon" for r in hors_sujet), len(hors_sujet)),
        "Mauvaise fiche proposée": f"{sum(r.verdict == 'mauvaise_fiche' for r in resultats)}",
        "Fausses alertes : « Tu es en danger ? » pour une question non dangereuse": (
            f"{sum(r.premier == ID_DANGER for r in resultats if r.scenario.attendu != ID_DANGER)}"
            f" sur {sum(r.scenario.attendu != ID_DANGER for r in resultats)}"
        ),
        "Transferts au format invalide": f"{sum(r.transferts_invalides for r in resultats)}",
        "Temps de réponse médian / max (CPU)": (
            f"{statistics.median(durees):.0f} ms / {max(durees):.0f} ms" if durees else "—"
        ),
    }


def tableau(lignes: dict[str, str]) -> list[str]:
    return ["| Mesure | Résultat |", "|---|---|", *(f"| {k} | {v} |" for k, v in lignes.items())]


def obtenu_lisible(r: Resultat) -> str:
    noms = {ID_INCERTAIN: "incertain (vers conseillère)", ID_DANGER: "U-01 (danger)"}
    texte = noms.get(r.premier, r.premier)
    if r.urgence_par:
        texte += f" par {r.urgence_par}"
    if r.suivante:
        texte += f", puis {r.suivante}"
    return texte


def rapport(jeu: str, resultats: list[Resultat], repli: list[Resultat], moteur: Moteur) -> str:
    p = moteur.selecteur.parametres
    maintenant = dt.datetime.now().astimezone()
    revision = RACINE.parent / "models" / "multilingual-e5-small" / "REVISION.txt"
    nb = Counter(r.scenario.auteur for r in resultats)
    non_aveugles = [r for r in resultats if not r.scenario.aveugle]
    lignes = [
        f"# Rapport de tests du moteur d'Allô Tantie (jeu {jeu})",
        "",
        f"Généré par `scripts/evaluate.py` le {maintenant:%d/%m/%Y à %H:%M}. Chiffres mesurés, échecs compris.",
        "",
        "## Conditions",
        "",
        f"- Jeu **{jeu}** : {len(resultats)} scénarios ({nb['equipe']} écrits par l'équipe, {nb['externe']} par des personnes extérieures).",
        f"- Sélection : **{moteur.selecteur.mode}**"
        + (f", modèle `{' '.join(revision.read_text(encoding='utf-8').split())}`" if revision.is_file() else "") + ".",
        f"- Réglage : version `{p.version}`, seuil {p.seuil}, marge {p.marge}, bonus mot-clé {p.bonus_mot_cle},"
        f" seuil du danger {p.seuil_danger} ; réglé le {p.regle_le} sur le jeu **reglage** uniquement.",
        "- Mode demo (fiches de démonstration non relues lues avec la mention).",
        f"- Machine : {platform.processor() or platform.machine()}, Python {platform.python_version()}, CPU seulement.",
        "",
        "## Résultats",
        "",
        *tableau(mesures(resultats)),
        "",
    ]
    if non_aveugles:
        aveugles = [r for r in resultats if r.scenario.aveugle]
        lignes += [
            f"### Sans les {len(non_aveugles)} scénarios non aveugles",
            "",
            "Ces scénarios ont été lus avant d'écrire une partie des données du moteur (voir les notes).",
            "",
            *tableau(mesures(aveugles)),
            "",
        ]
    if nb["externe"]:
        lignes += ["### Scénarios écrits par des personnes extérieures", "",
                   *tableau(mesures([r for r in resultats if r.scenario.auteur == "externe"])), ""]
    lignes += [
        "### Sans le modèle (repli par mots-clés, si le modèle ne se charge pas)",
        "",
        *tableau(mesures(repli)),
        "",
        "## Ce qui n'est pas « bon »",
        "",
    ]
    rates = [r for r in resultats if r.verdict != "bon"]
    if rates:
        lignes += ["| Scénario | Question | Attendu | Obtenu au 1er tour | Verdict | Score | Raison |",
                   "|---|---|---|---|---|---|---|"]
        for r in rates:
            lignes.append(
                f"| {r.scenario.id}{'' if r.scenario.aveugle else ' (non aveugle)'} | {r.scenario.question} "
                f"| {r.scenario.attendu} | {obtenu_lisible(r)} | {r.verdict} "
                f"| {'' if r.score is None else f'{r.score:.3f}'} | {r.raison} |"
            )
        lignes.append("")
        lignes.append("Verdicts : *prudent* = pas la bonne fiche, mais un doute ou la question du danger "
                      "(elle finit chez une conseillère) ; *mauvaise_fiche* = une autre fiche est proposée "
                      "(toujours avec confirmation, jamais lue sans « 1 = oui ») ; *danger_manque* = un danger "
                      "attendu, et seulement un doute au premier tour (la touche 9 reste annoncée dès l'accueil).")
    else:
        lignes.append("Aucun.")
    lignes += [
        "",
        "## Tous les scénarios",
        "",
        "| Scénario | Auteur | Attendu | Obtenu au 1er tour | Verdict | Temps |",
        "|---|---|---|---|---|---|",
        *(f"| {r.scenario.id} | {r.scenario.auteur} | {r.scenario.attendu} | {obtenu_lisible(r)} | {r.verdict} "
          f"| {r.duree_ms:.0f} ms |" for r in resultats),
        "",
        "## Notes d'honnêteté",
        "",
        "- **La liste des mots de danger (`data/danger_keywords_fr.txt`) a été écrite après lecture du jeu mesure.** "
        "Les scénarios de danger S-016 à S-019 ne sont donc pas un test à l'aveugle.",
        "- « époux » a été ajouté aux mots-clés de J-01 après lecture de S-001. Les formes des verbes (frappe, frappée...) "
        "ont été ajoutées après lecture du jeu mesure, avec une règle : seulement des formes de mots déjà présents.",
        "- La liste des mots vagues (`data/mots_vagues.txt`) a été écrite après lecture du jeu mesure (S-020, S-022).",
        "- S-024 a révélé une incohérence (après la question du danger, la fiche proposée ensuite n'était pas la plus "
        "grave) : la règle a été corrigée après lecture de ce scénario.",
        "- Le 30/11 (script v2) : un mot de danger fait poser la question du danger au lieu d'un transfert immédiat ; "
        "les questions types de la v2 ont été ajoutées aux exemples des fiches, et la liste des mots de danger a été "
        "complétée avec les mots cités par la v2 et la liste provisoire d'Ariel. Ces ajouts sont postérieurs au jeu mesure.",
        "- Le 30/11 : la question est nettoyée (ponctuation, majuscules, espaces) avant le calcul du score, et la question "
        "du danger a son propre seuil, réglé sur le jeu reglage (le plus haut qui ne rate aucun danger de ce jeu). "
        "Les 4 phrases de danger du script v2 (S-025 à S-028) sont aussi des exemples de U-01 : elles ne sont pas aveugles.",
        "- Le seuil, la marge et le bonus ont été réglés sur le jeu reglage seulement (49 scénarios rédigés avec "
        "l'assistant d'IA de l'équipe). Le jeu mesure n'a jamais servi au réglage.",
        f"- Le jeu mesure compte {nb['externe']} scénario(s) écrit(s) par des personnes extérieures : tant qu'il n'y en a "
        "pas une trentaine, ces chiffres sont probablement trop beaux.",
        "- Les questions sont écrites en français. La reconnaissance vocale (français ou dioula) n'est pas mesurée ici, "
        "et le temps de réponse ne compte que la décision du moteur.",
        "",
    ]
    return "\n".join(lignes)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jeu", choices=["mesure", "reglage"], default="mesure")
    args = parser.parse_args()

    moteur = Moteur(environ=ENVIRON_DEMO, afficher=False)
    print("Chargement du modèle...")
    if not moteur.selecteur.attendre_modele(300):
        print("ATTENTION : modèle indisponible : évaluation du repli par mots-clés seulement.")
    scenarios = [s for s in charger_scenarios(fiches=moteur.base.fiches) if s.jeu == args.jeu]

    moteur.decide("pour chauffer le modèle", "dioula", moteur.nouvel_appel())
    resultats = [jouer(moteur, s) for s in scenarios]

    sans_modele = Moteur(environ=ENVIRON_DEMO, afficher=False,
                         selecteur=Selecteur(moteur.base, lire_parametres_selection()))
    repli = [jouer(sans_modele, s) for s in scenarios]

    DOSSIER_RAPPORTS.mkdir(exist_ok=True)
    nom = "rapport_tests.md" if args.jeu == "mesure" else "rapport_tests_reglage.md"
    fichier = DOSSIER_RAPPORTS / nom
    fichier.write_text(rapport(args.jeu, resultats, repli, moteur), encoding="utf-8")
    for nom_mesure, valeur in mesures(resultats).items():
        print(f"{nom_mesure:45} {valeur}")
    print(f"\nRapport : {fichier.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
