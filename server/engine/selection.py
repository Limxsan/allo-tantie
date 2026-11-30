"""Sélection de la fiche la plus proche de la question.

Deux façons de noter les fiches candidates (J-01, J-04, A-01, U-01) :
- sans le modèle (repli, ou pendant son chargement) : nombre de mots-clés FORTS de la fiche
  présents dans la question ;
- avec le modèle d'embeddings : voir l'étape 4.

Puis UNE seule règle de décision, choisir_fiche(), dans les deux cas.
Un mot-clé est « fort » s'il n'est ni vague (data/mots_vagues.txt) ni partagé entre
plusieurs fiches candidates.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from .config import ParametresSelection
from .donnees import Base, Fiche
from .texte import contient, normaliser

ID_DANGER = "U-01"
MODE_MOTS_CLES = "mots_cles"
MODE_EMBEDDINGS = "embeddings"


@dataclass(frozen=True)
class ResultatSelection:
    """Ce que la sélection propose. Ne contient jamais le texte de la question."""

    issue: str                    # « proposer » ou « incertain »
    fiche_id: str | None          # fiche à proposer (avec confirmation)
    fiche_suivante: str | None    # à proposer si elle répond « non » à la question du danger
    score: float | None
    raison: str
    mode: str                     # « embeddings » ou « mots_cles »
    scores: dict[str, float] = field(default_factory=dict)


def choisir_fiche(
    scores: dict[str, float], seuil: float, marge: float, gravite: dict[str, int]
) -> tuple[str, str | None, str | None, str]:
    """La règle de décision, la même avec ou sans modèle.

    Renvoie (issue, fiche à proposer, fiche suivante, raison) :
    1. Meilleur score sous le seuil : incertain.
    2. U-01 en tête ou presque (écart < marge) : on pose d'abord la question du danger ;
       si elle répond non, on propose la meilleure autre fiche au-dessus du seuil.
    3. Une fiche nettement devant (écart avec la 2e ≥ marge) : on la propose.
    4. Plusieurs fiches proches, toutes au-dessus du seuil : la question parle de plusieurs cas,
       on propose la plus grave.
    5. Plusieurs fiches proches, dont une sous le seuil : on ne sait pas, incertain.
    """
    if not scores:
        return "incertain", None, None, "aucune fiche candidate"
    # À score égal, la fiche la plus grave passe devant.
    classement = sorted(scores, key=lambda i: (scores[i], gravite.get(i, 0)), reverse=True)
    premier = classement[0]
    meilleur = scores[premier]
    if meilleur < seuil:
        return "incertain", None, None, "sous le seuil"

    if ID_DANGER in scores and scores[ID_DANGER] >= meilleur - marge and (
        premier == ID_DANGER or meilleur - scores[ID_DANGER] < marge
    ):
        autres = [i for i in classement if i != ID_DANGER and scores[i] >= seuil]
        raison = "question du danger d'abord" if autres else "danger possible"
        return "proposer", ID_DANGER, (autres[0] if autres else None), raison

    proches = [premier] + [i for i in classement[1:] if meilleur - scores[i] < marge]
    if len(proches) == 1:
        return "proposer", premier, None, "une fiche nettement devant"
    if all(scores[i] >= seuil for i in proches):
        plus_grave = max(proches, key=lambda i: gravite.get(i, 0))
        return "proposer", plus_grave, None, "plusieurs cas : la plus grave"
    return "incertain", None, None, "deux fiches trop proches"


def mots_forts(fiches: Iterable[Fiche], mots_vagues: Iterable[str]) -> dict[str, tuple[str, ...]]:
    """Pour chaque fiche : ses mots-clés qui comptent (ni vagues, ni partagés avec une autre fiche)."""
    fiches = list(fiches)
    vagues = {normaliser(m) for m in mots_vagues}
    par_fiche = {f.id: {normaliser(m): m for m in (*f.mots_cles, *f.mots_cles_dioula)} for f in fiches}
    nombre_de_fiches = Counter(cle for mots in par_fiche.values() for cle in mots)
    return {
        id_fiche: tuple(mot for cle, mot in mots.items() if cle not in vagues and nombre_de_fiches[cle] == 1)
        for id_fiche, mots in par_fiche.items()
    }


def compter_mots_forts(texte_normalise: str, forts: tuple[str, ...]) -> int:
    return sum(1 for mot in forts if contient(texte_normalise, mot))


class Selecteur:
    """Choisit la fiche à proposer. Ne garde jamais la question en mémoire."""

    def __init__(self, base: Base, parametres: ParametresSelection, mots_vagues: Iterable[str] = ()):
        self.parametres = parametres
        self.candidates = [f for f in base.fiches.values() if f.selection_par_texte]
        self.gravite = {f.id: f.gravite for f in self.candidates}
        self.forts = mots_forts(self.candidates, mots_vagues)

    @property
    def mode(self) -> str:
        return MODE_MOTS_CLES

    def scores_mots_cles(self, texte: str) -> dict[str, float]:
        texte_normalise = normaliser(texte)
        return {f.id: float(compter_mots_forts(texte_normalise, self.forts[f.id])) for f in self.candidates}

    def selectionner(self, texte: str) -> ResultatSelection:
        if not texte or not normaliser(texte):
            return ResultatSelection("incertain", None, None, None, "pas de texte", self.mode)
        p = self.parametres
        scores = self.scores_mots_cles(texte)
        issue, fiche, suivante, raison = choisir_fiche(scores, p.seuil_mots_cles, p.marge_mots_cles, self.gravite)
        score = scores.get(fiche) if fiche else max(scores.values(), default=None)
        return ResultatSelection(issue, fiche, suivante, score, raison, MODE_MOTS_CLES, scores)
