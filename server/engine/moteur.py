"""Le moteur d'Allô Tantie : à chaque tour, il choisit ce que Tantie fait. Il ne génère jamais de texte.

Le serveur (rôle 1) l'utilise ainsi :

    moteur = Moteur()                       # au démarrage : affiche le mode en grand
    etat = moteur.nouvel_appel("dioula")
    d = moteur.accueil(etat)                # P-ACC-1
    d = moteur.decide(texte, "dioula", etat)   # la question (transcrite ou tapée)
    d = moteur.on_key("1", etat)            # une touche du clavier
    d = moteur.on_timeout(etat)             # d.delai_s secondes sans réponse
    # jouer d.a_jouer dans l'ordre ; si d.transfert : l'envoyer à la console ;
    # si d.statistique : la garder (thème, langue, heure) ; si d.fin_appel : raccrocher.

Ordre de décision à chaque tour :
1. Danger d'abord : touche 9 ou mot-clé de danger -> transfert urgent. Sans le modèle.
2. Touches : 0 = conseillère, # = sortie rapide, puis le menu en cours.
3. Sélection d'une fiche, toujours confirmée (« Tape 1 pour oui ») avant d'être lue.
4. Pas compris : P-INC-1, puis le menu P-INC-2, puis X-00 et la conseillère.
Le texte de la question n'est gardé nulle part après la décision.

Phrases que le moteur n'utilise pas lui-même, laissées au serveur pour l'attente :
P-ECO-2 (« attends un peu, je regarde ») et P-EMO-PEUR.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping
from pathlib import Path

from . import config
from .audio import trouver_audio
from .donnees import RACINE, Base, charger_base
from .garde_fous import TOUCHE_CONSEILLERE, TOUCHE_DANGER, TOUCHE_SORTIE, detecter_danger, detecter_mineure
from .modeles import TEXTE_AUDIO_MANQUANT, TEXTE_FICHE_DEMO, Decision, Element, EtatAppel
from .selection import ID_DANGER, ResultatSelection, Selecteur
from .transfert import construire_transfert

log = logging.getLogger("allo_tantie.moteur")

ID_SECOURS = "X-00"
OUI, NON = "1", "2"


class Moteur:
    def __init__(
        self,
        racine: Path = RACINE,
        environ: Mapping[str, str] | None = None,
        selecteur: Selecteur | None = None,
        afficher: bool = True,
    ):
        """environ : pour les tests (sinon les variables d'environnement et le fichier .env)."""
        if environ is None:
            config.charger_env(racine)
        self.racine = racine
        self.mode = config.lire_mode(environ)
        self.delai_s = config.lire_delai(environ)
        self.base: Base = charger_base(racine / "data")
        # Le modèle se charge en arrière-plan : en attendant, mots-clés et touches.
        self.selecteur = selecteur or Selecteur(
            self.base, config.lire_parametres_selection(), dossier_modele=config.lire_dossier_modele(environ),
            charger_modele=True, annoncer=afficher,
        )
        if afficher:
            config.afficher_banniere(environ)
            print(self.etat_au_demarrage(), flush=True)

    def etat_au_demarrage(self) -> str:
        """Quelques lignes pour l'écran du serveur : ce qui est chargé, et ce qui manque."""
        fiches = self.base.fiches.values()
        non_relues = sum(1 for f in fiches if not f.relue)
        lignes = [
            f"Fiches : {len(self.base.fiches)}, dont {non_relues} non relues · phrases : {len(self.base.phrases)}"
            f" · mots de danger : {len(self.base.danger_fr)} en français, {len(self.base.danger_dioula)} en dioula",
        ]
        if getattr(self.selecteur, "pret", False):
            lignes.append("Sélection : modèle d'embeddings prêt.")
        else:
            lignes.append("Sélection : modèle en cours de chargement ; en attendant, mots-clés et touches.")
        parametres = getattr(self.selecteur, "parametres", None)
        if parametres is not None and parametres.regle:
            lignes.append(f"Seuil : réglé le {parametres.regle_le or '?'} sur le jeu reglage (version {parametres.version}).")
        else:
            lignes.append("SEUIL NON RÉGLÉ : aucune fiche proposée par le texte (lancer scripts/tune_threshold.py).")
        return "\n".join(lignes)

    # ------------------------------------------------------------ ce que le serveur appelle

    def nouvel_appel(self, langue: str = "dioula") -> EtatAppel:
        return EtatAppel(langue=langue)

    def accueil(self, etat: EtatAppel) -> Decision:
        etat.etape = "accueil"
        etat.derniere_invite = None
        return self._decision("accueil", etat, [self._phrase("P-ACC-1", etat)], attend="parole")

    def decide(self, texte: str | None, langue: str, etat: EtatAppel) -> Decision:
        """Un tour à partir de la question (transcrite ou tapée). Le texte est oublié après."""
        etat.langue = langue
        etat.relances = 0
        texte = texte or ""

        # 1. Danger d'abord, avant toute recherche de fiche, sans le modèle.
        mot = detecter_danger(texte, (*self.base.danger_fr, *self.base.danger_dioula))
        if mot:
            return self._transfert_urgent(etat, f"mot-clé : {mot}")
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)
        if detecter_mineure(texte):
            etat.mineure = True

        # 2. Sélection d'une fiche. Le texte n'est ni gardé ni renvoyé.
        resultat = self.selecteur.selectionner(texte)
        del texte
        if resultat.issue == "proposer":
            return self._confirmer(etat, resultat.fiche_id, resultat.fiche_suivante, resultat)
        return self._incertain(etat, resultat)

    def on_key(self, touche: str, etat: EtatAppel) -> Decision:
        """Un tour à partir d'une touche du clavier (0-9, #)."""
        etat.relances = 0
        touche = (touche or "").strip()

        if touche == TOUCHE_DANGER:                       # à tout moment
            return self._transfert_urgent(etat, "touche 9")
        if touche == TOUCHE_SORTIE:                       # à tout moment, sans trace
            return self._sortie(etat)
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)

        if etat.etape == "consentement":
            if touche == OUI:
                return self._transferer(etat, consentement=True)
            if touche in (NON, TOUCHE_CONSEILLERE):
                return self._transferer(etat, consentement=False)
            return self._relance(etat, "touche non prévue")

        if touche == TOUCHE_CONSEILLERE:                  # à tout moment
            etat.motif_transfert = "demande de la femme (touche 0)"
            return self._demander_consentement(etat)

        if etat.etape == "confirmation":
            if touche == OUI:
                if etat.fiche_proposee == ID_DANGER:
                    return self._transfert_urgent(etat, "danger confirmé (touche 1)")
                return self._lire_fiche(etat, etat.fiche_proposee, "confirmée (touche 1)")
            if touche == NON:
                if etat.fiche_suivante:
                    return self._confirmer(etat, etat.fiche_suivante, None, None, "non au danger : autre fiche")
                return self._incertain(etat, None, "non (touche 2)")
            return self._relance(etat, "touche non prévue")

        if etat.etape == "menu_secours":
            cible = self.base.phrases["P-INC-2"].menu.get(touche)
            if cible in self.base.fiches:
                return self._lire_fiche(etat, cible, f"menu à touches (touche {touche})")

        if etat.etape == "apres_fiche" and etat.fiche_courante:
            cible = self.base.fiches[etat.fiche_courante].menu.get(touche)
            if cible in self.base.fiches:
                return self._lire_fiche(etat, cible, f"suite de {etat.fiche_courante} (touche {touche})")

        return self._relance(etat, "touche non prévue")

    def on_timeout(self, etat: EtatAppel) -> Decision:
        """Pas de réponse pendant delai_s secondes. On repose la question une fois, puis conseillère.

        Jamais de raccrochage automatique.
        """
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)
        if etat.relances == 0:
            etat.relances = 1
            code = etat.derniere_invite or "P-ECO-1"
            attend = "touche" if code != "P-ECO-1" and code != "P-INC-1" else "parole"
            return self._decision(
                "relance", etat, [self._phrase(code, etat)], phrase_code=code,
                motif="pas de réponse : on repose la question", attend=attend,
                touches=self._touches_de(code),
            )
        etat.relances = 0
        if etat.etape == "consentement":
            return self._transferer(etat, consentement=False)   # pas de réponse = pas de résumé
        if etat.etape == "confirmation" and etat.fiche_proposee == ID_DANGER:
            # Question du danger restée sans réponse : elle ne peut peut-être pas parler.
            return self._transfert_urgent(etat, "question du danger sans réponse", lire_u01=False)
        etat.motif_transfert = "pas de réponse après deux silences"
        return self._transferer(etat, consentement=False)

    def terminer(self, etat: EtatAppel) -> Decision:
        """Fin normale d'appel (P-FIN-1). Seule la statistique anonyme reste."""
        etat.etape = "termine"
        return self._decision("fin", etat, [self._phrase("P-FIN-1", etat)], phrase_code="P-FIN-1",
                              statistique=self._statistique(etat), fin_appel=True)

    def build_transfer(self, etat: EtatAppel, consentement: bool) -> dict:
        """Le JSON de transfert pour la console (format fixé de la fiche projet)."""
        return construire_transfert(etat, self.base, consentement)

    # ------------------------------------------------------------ les étapes du parcours

    def _confirmer(
        self, etat: EtatAppel, fiche_id: str, suivante: str | None,
        resultat: ResultatSelection | None, motif: str | None = None,
    ) -> Decision:
        fiche = self.base.fiches[fiche_id]
        if fiche_id != ID_DANGER and not self._lisible(fiche_id):
            return self._refus_non_relue(etat, fiche_id)
        if suivante and not self._lisible(suivante):
            suivante = None
        etat.etape = "confirmation"
        etat.fiche_proposee = fiche_id
        etat.fiche_suivante = suivante
        etat.derniere_invite = fiche.phrase_confirmation
        return self._decision(
            "confirmer", etat, [self._phrase(fiche.phrase_confirmation, etat)],
            fiche_id=fiche_id, phrase_code=fiche.phrase_confirmation,
            score=resultat.score if resultat else None,
            motif=motif or (resultat.raison if resultat else ""),
            mode_selection=resultat.mode if resultat else None,
            attend="touche", touches=[OUI, NON],
        )

    def _incertain(self, etat: EtatAppel, resultat: ResultatSelection | None, motif: str | None = None) -> Decision:
        etat.echecs += 1
        etat.fiche_proposee = etat.fiche_suivante = None
        commun = dict(
            score=resultat.score if resultat else None,
            motif=motif or (resultat.raison if resultat else ""),
            mode_selection=resultat.mode if resultat else None,
        )
        if etat.echecs == 1:
            etat.etape = "question"
            etat.derniere_invite = "P-INC-1"
            return self._decision("incertain", etat, [self._phrase("P-INC-1", etat)],
                                  phrase_code="P-INC-1", attend="parole", **commun)
        if etat.echecs == 2:
            etat.etape = "menu_secours"
            etat.derniere_invite = "P-INC-2"
            return self._decision("incertain", etat, [self._phrase("P-INC-2", etat)], phrase_code="P-INC-2",
                                  attend="touche", touches=self._touches_de("P-INC-2"), **commun)
        # 3e échec : X-00 (pas de réponse sûre), puis la conseillère.
        etat.motif_transfert = "pas de réponse sûre après 3 essais"
        return self._demander_consentement(etat, avec_secours=True, **commun)

    def _lire_fiche(self, etat: EtatAppel, fiche_id: str, motif: str) -> Decision:
        fiche = self.base.fiches[fiche_id]
        if not self._lisible(fiche_id):
            return self._refus_non_relue(etat, fiche_id)
        etat.etape = "apres_fiche"
        etat.fiche_courante = fiche_id
        etat.fiche_proposee = etat.fiche_suivante = None
        etat.derniere_invite = None
        etat.echecs = 0
        etat.theme = fiche.theme
        if fiche_id not in etat.fiches_donnees:
            etat.fiches_donnees.append(fiche_id)
        elements = [self._phrase("P-EMO-NEUTRE", etat), self._fiche(fiche_id, etat)]
        return self._decision("fiche", etat, elements, fiche_id=fiche_id, phrase_code="P-EMO-NEUTRE",
                              motif=motif, attend="touche", touches=sorted(fiche.menu))

    def _demander_consentement(self, etat: EtatAppel, avec_secours: bool = False, **commun) -> Decision:
        etat.etape = "consentement"
        etat.derniere_invite = "P-CONS"
        etat.fiche_proposee = etat.fiche_suivante = None
        elements = []
        fiche_id = None
        if avec_secours and self._lisible(ID_SECOURS):
            elements.append(self._fiche(ID_SECOURS, etat))
            fiche_id = ID_SECOURS
            if ID_SECOURS not in etat.fiches_donnees:
                etat.fiches_donnees.append(ID_SECOURS)
        elements.append(self._phrase("P-CONS", etat))
        commun.setdefault("motif", etat.motif_transfert or "")
        return self._decision("consentement", etat, elements, fiche_id=fiche_id, phrase_code="P-CONS",
                              attend="touche", touches=[OUI, NON], **commun)

    def _transferer(self, etat: EtatAppel, consentement: bool) -> Decision:
        transfert = self.build_transfer(etat, consentement)
        etat.etape = "transfere"
        return self._decision("transfert", etat, [self._phrase("P-TRF-1", etat)], phrase_code="P-TRF-1",
                              motif=transfert["motif_priorite"], transfert=transfert,
                              statistique=self._statistique(etat))

    def _transfert_urgent(self, etat: EtatAppel, motif: str, lire_u01: bool = True) -> Decision:
        """Danger : U-01 (conseils de sécurité) puis P-TRF-URG, et le transfert part tout de suite.

        Pas de question P-CONS pour ne pas retarder : le résumé reste vide.
        En mode production, U-01 non relue n'est pas lue, mais le transfert urgent part quand même.
        """
        etat.priorite = "urgente"
        etat.motif_priorite = motif
        etat.theme = self.base.fiches[ID_DANGER].theme
        elements = []
        if lire_u01 and self._lisible(ID_DANGER):
            elements.append(self._fiche(ID_DANGER, etat))
            if ID_DANGER not in etat.fiches_donnees:
                etat.fiches_donnees.append(ID_DANGER)
        elements.append(self._phrase("P-TRF-URG", etat))
        transfert = self.build_transfer(etat, consentement=False)
        etat.etape = "transfere"
        return self._decision("transfert_urgent", etat, elements, fiche_id=ID_DANGER if lire_u01 else None,
                              phrase_code="P-TRF-URG", motif=motif, transfert=transfert,
                              statistique=self._statistique(etat))

    def _refus_non_relue(self, etat: EtatAppel, fiche_id: str) -> Decision:
        """Mode production : une fiche non relue n'est jamais lue. On passe à la conseillère."""
        etat.motif_transfert = f"fiche {fiche_id} non relue : refusée en mode production"
        return self._demander_consentement(etat)

    def _sortie(self, etat: EtatAppel) -> Decision:
        """Touche # : phrase neutre « comme une pub », puis fin. Rien n'est gardé, pas même la statistique."""
        etat.effacer()
        etat.etape = "termine"
        return self._decision("fin_neutre", etat, [self._phrase("P-SORTIE", etat)], phrase_code="P-SORTIE",
                              motif="sortie rapide (touche #)", fin_appel=True)

    def _relance(self, etat: EtatAppel, motif: str) -> Decision:
        code = etat.derniere_invite or "P-ECO-1"
        attend = "parole" if code in ("P-ECO-1", "P-INC-1") else "touche"
        return self._decision("relance", etat, [self._phrase(code, etat)], phrase_code=code, motif=motif,
                              attend=attend, touches=self._touches_de(code))

    def _attente(self, etat: EtatAppel) -> Decision:
        """Après le transfert : rien à jouer, la conseillère a la main (sauf 9 et #)."""
        return Decision(type="attente", a_jouer=[], motif="déjà transférée")

    # ------------------------------------------------------------ outils

    def _lisible(self, fiche_id: str) -> bool:
        """En production, seule une fiche relue peut être lue. En démo, toutes (avec la mention)."""
        return self.base.fiches[fiche_id].relue or self.mode == "demo"

    def _fiche(self, fiche_id: str, etat: EtatAppel) -> Element:
        f = self.base.fiches[fiche_id]
        audio = trouver_audio(f.id, etat.langue, self.racine)
        non_relue = not f.relue
        bandeaux = ([TEXTE_AUDIO_MANQUANT] if audio is None else []) + ([TEXTE_FICHE_DEMO] if non_relue else [])
        return Element(
            code=f.id, genre="fiche", audio=audio, audio_manquant=audio is None, sous_titre_fr=f.texte_fr,
            sous_titre_dioula_fr=f.sous_titre_dioula_fr if etat.langue == "dioula" else None,
            source=f.source, est_demo_non_relue=non_relue, bandeaux=bandeaux,
        )

    def _phrase(self, code: str, etat: EtatAppel) -> Element:
        p = self.base.phrases[code]
        audio = trouver_audio(p.code, etat.langue, self.racine)
        return Element(
            code=p.code, genre="phrase", audio=audio, audio_manquant=audio is None, sous_titre_fr=p.texte_fr,
            sous_titre_dioula_fr=p.sous_titre_dioula_fr if etat.langue == "dioula" else None,
            source=None, est_demo_non_relue=False, bandeaux=[TEXTE_AUDIO_MANQUANT] if audio is None else [],
        )

    def _touches_de(self, code: str) -> list[str]:
        phrase = self.base.phrases.get(code)
        return sorted(phrase.menu) if phrase else []

    def _statistique(self, etat: EtatAppel) -> dict:
        """La seule trace gardée : thème, langue, heure (arrondie à l'heure)."""
        return {"theme": etat.theme or "inconnu", "langue": etat.langue, "heure": f"{dt.datetime.now().hour:02d}h"}

    def _decision(self, type_: str, etat: EtatAppel, elements: list[Element], *, touches: list[str] | None = None,
                  attend: str | None = None, **champs) -> Decision:
        return Decision(
            type=type_, a_jouer=elements, attend=attend, touches_attendues=touches or [],
            delai_s=self.delai_s if attend else None, **champs,
        )
