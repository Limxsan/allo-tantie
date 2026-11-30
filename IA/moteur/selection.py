"""Sélection de la fiche la plus proche de la question.

Pour chaque fiche candidate (J-01, J-04, A-01, U-01), on mesure :
- avec le modèle d'embeddings : le MEILLEUR score parmi les exemples de la fiche
  (pas une moyenne), plus un petit bonus si un mot-clé FORT de la fiche est dans la question ;
- sans le modèle (absent, ou pendant son chargement) : le nombre de mots-clés forts présents.
Puis UNE seule règle de décision, choisir_fiche(), dans les deux cas.

Un mot-clé est « fort » s'il n'est ni vague (data/mots_vagues.txt) ni partagé entre
plusieurs fiches candidates.

Le modèle se charge en arrière-plan (environ 30 s) : en attendant, mots-clés et touches.
S'il ne se charge pas (fichier absent, pas de réseau...), on reste en mots-clés et on
l'écrit dans les journaux. La démo ne plante jamais pour ça.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import ParametresSelection
from .donnees import RACINE, Base, Fiche
from .texte import contient, normaliser, texte_pour_modele

log = logging.getLogger("allo_tantie.moteur")

ID_DANGER = "U-01"
MODE_MOTS_CLES = "mots_cles"
MODE_EMBEDDINGS = "embeddings"
PREFIXE = "query: "   # e5 : même préfixe des deux côtés, car on compare une question à des questions
DOSSIER_CACHE = RACINE / "data" / "cache"

Encodeur = Callable[[list[str]], np.ndarray]   # textes -> vecteurs de longueur 1


@dataclass(frozen=True)
class Mesure:
    """Ce qu'on sait d'une fiche pour une question. Ne contient pas la question."""

    similarite: float | None   # meilleur cosinus avec un exemple de la fiche ; None sans modèle
    mots_forts: int            # nombre de mots-clés forts de la fiche présents dans la question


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
    scores: dict[str, float], seuil: float, marge: float, gravite: dict[str, int],
    seuil_danger: float = math.inf,
) -> tuple[str, str | None, str | None, str]:
    """La règle de décision, la même avec ou sans modèle.

    Renvoie (issue, fiche à proposer, fiche suivante, raison) :
    0. Score de U-01 au-dessus de son propre seuil (seuil_danger, plus bas) : on pose d'abord la
       question du danger, même si une autre fiche est devant. Mieux vaut demander à tort.
    1. Meilleur score sous le seuil : incertain.
    2. U-01 en tête ou presque (écart < marge) : on pose d'abord la question du danger ;
       si elle répond non, on propose la fiche que la même règle choisit parmi les autres
       (donc la plus grave si la question mélange deux cas).
    3. Une fiche nettement devant (écart avec la 2e ≥ marge) : on la propose.
    4. Plusieurs fiches proches, toutes au-dessus du seuil : la question parle de plusieurs cas,
       on propose la plus grave.
    5. Plusieurs fiches proches, dont une sous le seuil : on ne sait pas, incertain.
    """
    if not scores:
        return "incertain", None, None, "aucune fiche candidate"
    if scores.get(ID_DANGER, -math.inf) >= seuil_danger:
        autres = {i: s for i, s in scores.items() if i != ID_DANGER}
        issue, suivante, _, _ = choisir_fiche(autres, seuil, marge, gravite)
        suivante = suivante if issue == "proposer" else None
        return "proposer", ID_DANGER, suivante, "danger possible (seuil du danger)"
    # À score égal, la fiche la plus grave passe devant.
    classement = sorted(scores, key=lambda i: (scores[i], gravite.get(i, 0)), reverse=True)
    premier = classement[0]
    meilleur = scores[premier]
    if meilleur < seuil:
        return "incertain", None, None, "sous le seuil"

    if ID_DANGER in scores and (premier == ID_DANGER or meilleur - scores[ID_DANGER] < marge):
        autres = {i: s for i, s in scores.items() if i != ID_DANGER}
        issue, suivante, _, _ = choisir_fiche(autres, seuil, marge, gravite)
        suivante = suivante if issue == "proposer" else None
        raison = "question du danger d'abord" if suivante else "danger possible"
        return "proposer", ID_DANGER, suivante, raison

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
    par_fiche: dict[str, dict[str, str]] = {}
    for f in fiches:
        mots: dict[str, str] = {}
        for mot in (*f.mots_cles, *f.mots_cles_dioula):
            mots.setdefault(normaliser(mot), mot)   # « frappe » et « frappé » : un seul mot, première orthographe
        par_fiche[f.id] = mots
    nombre_de_fiches = Counter(cle for mots in par_fiche.values() for cle in mots)
    return {
        id_fiche: tuple(mot for cle, mot in mots.items() if cle not in vagues and nombre_de_fiches[cle] == 1)
        for id_fiche, mots in par_fiche.items()
    }


def compter_mots_forts(texte_normalise: str, forts: tuple[str, ...]) -> int:
    return sum(1 for mot in forts if contient(texte_normalise, mot))


def charger_encodeur(dossier_modele: Path) -> tuple[Encodeur, str]:
    """Charge le modèle depuis le dossier local, SANS internet. Renvoie (encodeur, révision)."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    if not (dossier_modele / "config.json").is_file():
        raise FileNotFoundError("modèle absent")
    from sentence_transformers import SentenceTransformer   # importé ici : le repli marche sans lui

    modele = SentenceTransformer(str(dossier_modele), device="cpu")
    fichier_revision = dossier_modele / "REVISION.txt"
    revision = fichier_revision.read_text(encoding="utf-8").strip() if fichier_revision.is_file() else dossier_modele.name

    def encoder(textes: list[str]) -> np.ndarray:
        return modele.encode(textes, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)

    return encoder, revision


class Selecteur:
    """Choisit la fiche à proposer. Ne garde jamais la question en mémoire."""

    def __init__(
        self,
        base: Base,
        parametres: ParametresSelection,
        *,
        mots_vagues: Iterable[str] | None = None,
        dossier_modele: Path | None = None,
        charger_modele: bool = False,
        en_arriere_plan: bool = True,
        encodeur: Encodeur | None = None,
        dossier_cache: Path = DOSSIER_CACHE,
        annoncer: bool = False,
    ):
        """
        charger_modele : charger le modèle depuis dossier_modele (en arrière-plan par défaut).
        encodeur       : un encodeur déjà prêt (pour les tests) ; remplace le modèle.
        annoncer       : écrire à l'écran quand le modèle est prêt (pour le serveur).
        """
        self.parametres = parametres
        self.candidates = [f for f in base.fiches.values() if f.selection_par_texte]
        self.gravite = {f.id: f.gravite for f in self.candidates}
        self.forts = mots_forts(self.candidates, base.mots_vagues if mots_vagues is None else mots_vagues)
        # Une ligne par exemple : (fiche, exemple). Les exemples ne servent qu'ici, jamais à mesurer.
        self._lignes = [(f.id, exemple) for f in self.candidates for exemple in f.exemples]
        self._dossier_cache = dossier_cache
        self._annoncer = annoncer
        self._pret: tuple[Encodeur, np.ndarray, dict[str, np.ndarray]] | None = None
        self._fil: threading.Thread | None = None
        self.echec_chargement: str | None = None
        self.duree_chargement_s: float | None = None

        if encodeur is not None:
            self._installer(encodeur, "encodeur-fourni")
        elif charger_modele:
            dossier = dossier_modele or RACINE.parent / "models" / "multilingual-e5-small"
            if en_arriere_plan:
                self._fil = threading.Thread(target=self._charger, args=(dossier,), daemon=True,
                                             name="chargement-modele")
                self._fil.start()
            else:
                self._charger(dossier)

    # ------------------------------------------------------------ chargement du modèle

    def _charger(self, dossier: Path) -> None:
        debut = time.perf_counter()
        try:
            encodeur, revision = charger_encodeur(dossier)
            self._installer(encodeur, revision)
        except Exception as erreur:   # la démo ne doit jamais planter pour le modèle
            self.echec_chargement = type(erreur).__name__
            log.warning("modèle d'embeddings indisponible (%s) : sélection par %s seulement",
                        type(erreur).__name__, MODE_MOTS_CLES)
            return
        self.duree_chargement_s = time.perf_counter() - debut
        if self._annoncer:
            print(f"Modèle d'embeddings prêt en {self.duree_chargement_s:.0f} s : sélection par embeddings.",
                  flush=True)

    def _installer(self, encodeur: Encodeur, revision: str) -> None:
        matrice = self._embeddings_des_exemples(encodeur, revision)
        rangs = {f.id: np.array([i for i, (id_f, _) in enumerate(self._lignes) if id_f == f.id])
                 for f in self.candidates}
        self._pret = (encodeur, matrice, rangs)   # une seule affectation : prêt d'un coup

    def _embeddings_des_exemples(self, encodeur: Encodeur, revision: str) -> np.ndarray:
        """Calculés une fois, puis gardés sur disque (data/cache/). Recalculés si les exemples changent."""
        textes = [PREFIXE + texte_pour_modele(exemple) for _, exemple in self._lignes]
        cle = hashlib.sha256("\n".join([revision, *textes]).encode("utf-8")).hexdigest()[:16]
        fichier = self._dossier_cache / f"exemples_{cle}.npy"
        if fichier.is_file():
            try:
                matrice = np.load(fichier)
                if matrice.shape[0] == len(textes):
                    return matrice
            except (OSError, ValueError):
                pass   # cache abîmé : on recalcule
        matrice = np.asarray(encodeur(textes), dtype=np.float32)
        try:
            self._dossier_cache.mkdir(parents=True, exist_ok=True)
            np.save(fichier, matrice)
        except OSError:
            log.warning("cache des embeddings impossible à écrire : recalcul au prochain démarrage")
        return matrice

    @property
    def pret(self) -> bool:
        return self._pret is not None

    @property
    def mode(self) -> str:
        return MODE_EMBEDDINGS if self.pret else MODE_MOTS_CLES

    def attendre_modele(self, delai_max_s: float | None = None) -> bool:
        """Pour les scripts : attendre la fin du chargement. Renvoie True si le modèle est prêt."""
        if self._fil is not None:
            self._fil.join(delai_max_s)
        return self.pret

    # ------------------------------------------------------------ sélection

    def mesurer(self, texte: str) -> dict[str, Mesure]:
        """Similarité et mots-clés forts de chaque fiche candidate. La question n'est pas gardée."""
        texte_normalise = normaliser(texte)
        similarites: dict[str, float] = {}
        pret = self._pret
        if pret is not None:
            encodeur, matrice, rangs = pret
            question = np.asarray(encodeur([PREFIXE + texte_pour_modele(texte)]), dtype=np.float32)[0]
            cosinus = matrice @ question
            similarites = {i: float(cosinus[r].max()) for i, r in rangs.items() if len(r)}
        return {
            f.id: Mesure(similarites.get(f.id), compter_mots_forts(texte_normalise, self.forts[f.id]))
            for f in self.candidates
        }

    def decider(self, mesures: dict[str, Mesure], parametres: ParametresSelection | None = None) -> ResultatSelection:
        """La décision à partir des mesures. Sert aussi au réglage du seuil (tune_threshold.py)."""
        p = parametres or self.parametres
        avec_modele = bool(mesures) and all(m.similarite is not None for m in mesures.values())
        if avec_modele:
            scores = {i: m.similarite + (p.bonus_mot_cle if m.mots_forts > 0 else 0.0) for i, m in mesures.items()}
            seuil, marge, seuil_danger, mode = p.seuil, p.marge, p.seuil_danger, MODE_EMBEDDINGS
        else:
            scores = {i: float(m.mots_forts) for i, m in mesures.items()}
            seuil, marge, seuil_danger, mode = p.seuil_mots_cles, p.marge_mots_cles, math.inf, MODE_MOTS_CLES
        issue, fiche, suivante, raison = choisir_fiche(scores, seuil, marge, self.gravite, seuil_danger)
        score = scores[fiche] if fiche else max(scores.values(), default=0.0)
        return ResultatSelection(issue, fiche, suivante, round(score, 4), raison, mode,
                                 {i: round(s, 4) for i, s in scores.items()})

    def selectionner(self, texte: str) -> ResultatSelection:
        if not texte or not normaliser(texte):
            return ResultatSelection("incertain", None, None, None, "pas de texte", self.mode)
        return self.decider(self.mesurer(texte))
